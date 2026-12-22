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
connect "cd '$remote' && bash -se" <<'REMOTE' | tee update15.log
set -euo pipefail
umask 077
echo 'XOT Cinema 1.5 • inspecting containers'
trap 'echo "Update failed at line $LINENO" >&2' ERR
d(){ sudo -n docker "$@" </dev/null; }
app=$(d inspect xot-cinema --format '{{range .Mounts}}{{if eq .Destination "/app"}}{{.Source}}{{end}}{{end}}')
[[ "$app" == "$HOME"/xot-cinema.*/app && -f "$app/server.py" ]]
image=$(d inspect xot-cinema --format '{{.Image}}')
chmod 755 .
chmod 644 server.py index.html
cfg=$(d inspect xot-cinema-engine --format '{{range .Mounts}}{{if eq .Destination "/lampac/init.conf"}}{{.Source}}{{end}}{{end}}')
restore_cfg(){ :; }
if [[ "$cfg" == "$HOME"/xot-cinema.*/init.conf && -f "$cfg" && ! -L "$cfg" ]]; then
 saved=$(mktemp -d "$(dirname "$app")/config.XXXXXXXX")
 sudo -n cat "$cfg" > "$saved/init.conf"
 if python3 - "$saved/init.conf" >"$saved/new.conf" <<'CONF'
import json,sys
with open(sys.argv[1],encoding="utf-8-sig") as f:cfg=json.load(f)
key=next((k for k in cfg if k.lower()=='kinoukr'),'Kinoukr')
cfg.setdefault(key,{})['enable']=True
json.dump(cfg,sys.stdout,ensure_ascii=False)
CONF
 then
  restore_cfg(){ sudo -n tee "$cfg" < "$saved/init.conf" >/dev/null; }
  trap restore_cfg EXIT
  sudo -n tee "$cfg" < "$saved/new.conf" >/dev/null
  echo "Config backup: $saved"
  sleep 5
 else echo 'Could not parse Lampac configuration. Keeping current modules.'; fi
else echo 'No standard Lampac config mount. Keeping current modules.'; fi
cat > verify.py <<'PY'
import server as s,concurrent.futures as cf
print('UA names:',s.names(['tt0133093','tt0114709']),flush=True)
for q,kind in [('Матриця','movie'),('Dark','series')]:
    try:print('Additional results',q,len(s.more_titles(q,kind)),flush=True)
    except Exception as e:print('Optional metadata unavailable',s.report(e),flush=True)
try:print('IMDb test:',s.metadata('movie','tt0133093',1)['rating'],flush=True)
except Exception as e:print('IMDb fallback:',s.report(e),flush=True)
def inspect_source(x):
    ok=s.available(x['key'],1)
    print('HTTPS URL' if ok else 'Hidden',x['label'],flush=True)
    return ok
for kind,name,imdb,year in [('movie','The Matrix','tt0133093',1999),('series','Breaking Bad','tt0903747',2008)]:
    print('Checking',kind,flush=True)
    sources=s.sources(dict(type=kind,title=name,id=imdb,year=year))
    print('UA modules',[x['label'] for x in sources if '· UA' in x['label']],flush=True)
    sources.sort(key=lambda x:'· UA' not in x['label'])
    with cf.ThreadPoolExecutor(4) as pool:
        hits=list(pool.map(inspect_source,sources[:8]))
        if not any(hits):hits+=list(pool.map(inspect_source,sources[8:14]))
    if not any(hits):raise SystemExit('No HTTPS URL. Live version preserved.')
PY
chmod 644 verify.py
echo 'XOT Cinema 1.5 • testing on Oracle'
d run --rm --network host --read-only --user 65534:65534 --cap-drop ALL --memory=256m --cpus=.5 -v "$PWD:/verify:ro" -e PUBLIC_URL=https://example.org "$image" python -B /verify/verify.py
backup=$(mktemp -d "$(dirname "$app")/backup.XXXXXXXX")
cp "$app/server.py" "$app/index.html" "$backup/"
echo "Backup $backup"
restore(){
 set +e
 restore_cfg
 cp "$backup/server.py" "$backup/index.html" "$app/"
 chmod 644 "$app/"{server.py,index.html}
 d restart xot-cinema >/dev/null
 echo 'Previous version restored'
}
trap restore EXIT
trap 'exit 1' HUP INT TERM
for f in index.html server.py;do install -m644 "$f" "$app/$f.new"; mv "$app/$f.new" "$app/$f";done
d restart xot-cinema
for n in $(seq 1 20); do
 if curl -fsS --max-time 3 http://127.0.0.1:9099/cinema/ -o checked.html 2>/dev/null && cmp -s index.html checked.html && curl -s --max-time 4 -H 'Content-Type: application/json' -d '{"key":"invalid"}' -o /dev/null -w '%{http_code}' http://127.0.0.1:9099/check | grep 410; then
  trap - EXIT HUP INT TERM
  echo 'XOT Cinema 1.5 OK'
  exit 0
 fi
 sleep 1
done
exit 1
REMOTE
