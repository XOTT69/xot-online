#!/bin/bash
set -euo pipefail
cd "$(dirname "$0")"
key=${2:?Specify path to private key}
target=${1:?Specify SSH user@host}
[[ "$target" != -* ]]
[[ -r "$key" ]]
connect(){ ssh -o ServerAliveInterval=30 -o ServerAliveCountMax=5 -o IdentitiesOnly=yes -o StrictHostKeyChecking=yes -i "$key" "$target" "$@"; }
remote=$(connect 'umask 077; mktemp -d /tmp/xot-cinema.XXXXXXXX')
[[ "$remote" =~ ^/tmp/xot-cinema\.[a-zA-Z0-9]+$ ]]
COPYFILE_DISABLE=1 tar --no-xattrs -czf - server.py index.html | connect "tar xzf - -C '$remote'"
connect "cd '$remote' && bash -se" <<'REMOTE' | awk '/^PIN:/{print;fflush();next} {print;print > "last-run.txt";fflush();fflush("last-run.txt")}'
set -euo pipefail
umask 077
d(){ sudo -n docker "$@" </dev/null; }
host=$(sudo -n tailscale status --json | python3 -c 'import sys,json;print(json.load(sys.stdin)["Self"]["DNSName"].rstrip("."))')
[[ "$host" =~ ^[a-z0-9.-]+\.ts\.net$ ]]
sudo -n tailscale serve status 2>&1 | grep -F '127.0.0.1:9099' >/dev/null
ai=$(d inspect xott-ai --format '{{.Id}}')
[[ $(d inspect "$ai" --format '{{.Config.Image}}') == ghcr.io/open-webui/open-webui:* ]]
[[ $(d inspect "$ai" --format '{{.State.Running}}') == true ]]
d inspect "$ai" --format '{{range .Mounts}}{{.Name}}:{{.Destination}}{{end}}' | grep -F 'xott-ai-data-0143:/app/backend/data'
for c in xot-cinema xot-cinema-stage xot-cinema-engine; do
 if d inspect "$c" >/dev/null 2>&1; then echo "$c already exists"; exit 1; fi
done
[[ -z "$(ss -Hlt '( sport = :19118 or sport = :19119 )')" ]] || { echo 'Port 19118 or 19119 in use'; exit 1; }
[[ $(awk '/MemAvailable/{print $2}' /proc/meminfo) -gt 2097152 ]]
[[ $(df -Pk / | awk 'NR==2{print $4}') -gt 4194304 ]]
lamp=ghcr.io/lampac-nextgen/lampac:latest
py=python:3.12-alpine
d image inspect "$lamp" >/dev/null 2>&1 || d pull "$lamp" | tail -2
d image inspect "$py" >/dev/null 2>&1 || d pull "$py" | tail -2
lamp=$(d image inspect "$lamp" --format '{{.Id}}')
py=$(d image inspect "$py" --format '{{.Id}}')
dir=$(mktemp -d "$HOME/xot-cinema.XXXXXXXX")
mv index.html server.py "$dir/"
cd "$dir"
echo "Cinema directory: $dir"
mkdir app
mv index.html server.py app/
chmod 755 app; chmod 644 app/*
openssl rand -hex 32 | tr -d '\n' >passwd
cat >init.conf <<'JSON'
{"listen":{"ip":"0.0.0.0","port":9118,"scheme":"http","localhost":"127.0.0.1","version":true},
"BaseModule":{"SkipModules":["Catalog","DLNA","JacRed","Sync","TimeCode","TorrServer","Tracks","Transcoding","WebLog","SISI"]},
"chromium":{"enable":true,"executablePath":"/usr/bin/chromium"},"openstat":{"enable":false},"online":{"name":"XOT Cinema","version":true}}
JSON
pin=$(python3 -c 'import secrets; print(10000000+secrets.randbelow(90000000))')
printf 'CINEMA_PIN=%s\nPUBLIC_URL=https://%s\n' "$pin" "$host" >cinema.env
uid=$(d run --rm --network none --entrypoint /usr/bin/id "$lamp" -u)
[[ "$uid" =~ ^[0-9]+$ ]]
sudo -n chown "$uid" passwd init.conf
echo "Lampac UID $uid"
stopped=0
engine=''
stage=''
live=''
rollback(){
 set +e
 for id in "$engine" "$stage" "$live"; do
  [[ -n "$id" ]] || continue
  d inspect "$id" --format '{{.Name}} status={{.State.Status}} exit={{.State.ExitCode}} restarts={{.RestartCount}} oom={{.State.OOMKilled}}'
  d logs --tail 100 "$id" >"$dir/$id.log" 2>&1
  python3 - "$dir/$id.log" <<'LOG'
import sys,re
for l in open(sys.argv[1],errors="replace"):
 if re.search(r"exception|denied|fail|error|listen|fatal|read-only|permission",l,re.I) and not re.search(r"token|secret|password|cookie|authorization|https?://|api.key|pin|bearer",l,re.I):
  print(re.sub(r"[^a-zA-Z0-9 /:._()=-]","",l)[:190])
LOG
 done
 echo "Private logs saved in $dir"
 for id in "$live" "$stage" "$engine"; do if [[ -n "$id" ]]; then d rm -f "$id" >/dev/null; fi; done
 if ((stopped)); then d start "$ai"; fi
 echo 'Installation failed. Check docker ps before retrying.'
}
trap rollback EXIT
trap 'exit 1' HUP INT TERM
opts=(--log-opt max-size=6m --log-opt max-file=2 --security-opt no-new-privileges)
engine=$(d run -d --name xot-cinema-engine --restart unless-stopped "${opts[@]}" --memory=1800m --cpus=1 --pids-limit=384 --shm-size=256m -p 127.0.0.1:19118:9118 -v "$dir/init.conf:/lampac/init.conf" -v "$dir/passwd:/lampac/passwd" "$lamp")
start(){
 d run -d --name "$1" --restart unless-stopped "${opts[@]}" --network host --read-only --user 65534:65534 --cap-drop ALL --pids-limit 100 --memory=256m --cpus=.5 --env-file cinema.env -e PORT="$2" -v "$dir/app:/app:ro" "$py" python -B /app/server.py
}
ready(){
 for i in $(seq 1 65); do if curl -fs --max-time 3 "$1" | grep "$2" >/dev/null; then return 0; fi; sleep 2; done
 echo "Not ready: $1"
 return 1
}
echo "Checking Lampac..."
ok=0
for i in $(seq 1 48); do
 status=$(curl -s --max-time 4 -o check.json -w '%{http_code}' http://127.0.0.1:19118/lite/withsearch || true)
 if [[ "$status" == 200 ]] && python3 -c 'import json; assert isinstance(json.load(open("check.json")),list)' 2>/dev/null; then ok=1; break; fi
 if (( i % 4 == 1 )); then
  echo "Lampac API $status, attempt $i"
  d inspect "$engine" --format 'state={{.State.Status}} restarts={{.RestartCount}}'
 fi
 if [[ $(d inspect "$engine" --format '{{.RestartCount}}') -gt 4 ]]; then break; fi
 sleep 2
done
((ok)) || { echo 'Lampac API unavailable'; exit 1; }
echo 'Lampac API OK. Checking catalog...'
stage=$(start xot-cinema-stage 19119)
ready http://127.0.0.1:19119/msx/start.json 'XOT Cinema'
python3 - <<'PY'
from urllib.request import Request,urlopen
from urllib.error import HTTPError
import json
base='http://127.0.0.1:19119'
def post(path,data,cookie=''):
    print('Checking',path,data.get('type',''),flush=True)
    try:return urlopen(Request(base+path,json.dumps(data).encode(),{'Content-Type':'application/json','Cookie':cookie}),timeout=55)
    except HTTPError as e:
        print('Failed',path,e.code,flush=True)
        raise SystemExit(1)
pin=open('cinema.env').readline().strip().split('=')[1]
cookie=post('/login',{'pin':pin}).headers['Set-Cookie'].split(';')[0]
for kind,imdb,name,year in [('movie','tt0133093','The Matrix',1999),('series','tt0903747','Breaking Bad',2008)]:
    items=json.load(post('/catalog',dict(type=kind),cookie))
    assert items, 'Empty catalog'
    print('Catalog OK',kind,len(items),flush=True)
    sources=json.load(post('/sources',dict(type=kind,id=imdb,title=name,year=year),cookie))
    print(kind, len(items), 'titles, providers:',[x['label'] for x in sources],flush=True)
    if not sources:
        sources=json.load(post('/sources',dict(type=kind,title=name,year=year),cookie))
        if not sources:raise SystemExit('No compatible providers. Keeping AI.')
        print('Providers found by title:',len(sources),flush=True)
PY
d rm -f "$stage" >/dev/null
stage=''
echo 'Switching 9099...'
stopped=1
d stop -t 40 "$ai" >/dev/null
live=$(start xot-cinema 9099)
ready http://127.0.0.1:9099/msx/start.json 'XOT Cinema'
ready http://127.0.0.1:9099/cinema/ 'XOT Cinema'
d rm "$ai" >/dev/null
trap - EXIT HUP INT TERM
echo "MSX HTTPS: $host"
echo "https://$host/cinema/"
echo "PIN: $pin  (keep private)"
REMOTE
