#!/usr/bin/env bash
# Run on the Mac with bash oracle/install.sh ubuntu@host /path/to/key
set -euo pipefail
cd "$(dirname "$0")/.."
target=${1:?Specify SSH user@host}
key=${2:?Specify SSH key path}
[[ -r "$key" && -s public/online.js && "$target" != -* ]]
node --check public/online.js
log=$(mktemp)
trap 'rm -f "$log"' EXIT
{
cat <<'REMOTE'
set -euo pipefail
umask 077
for bin in docker tailscale python3 curl openssl ss; do command -v "$bin" >/dev/null; done
sudo -n docker info >/dev/null
ts(){ sudo -n tailscale "$@"; }
name=xot-lampac
base="$HOME/.xot-lampac"
host=$(ts status --json | python3 -c 'import json,sys; d=json.load(sys.stdin); assert d["BackendState"]=="Running"; print(d["Self"]["DNSName"].rstrip("."))')
[[ "$host" =~ ^[a-z0-9.-]+\.ts\.net$ ]]
url="https://$host:8443"
prior=$(ts serve status --json)
if [[ "$prior" == *8443* ]] || [[ -n "$(ss -Hlt '( sport = :8443 or sport = :19118 )')" ]] || sudo -n docker inspect "$name" >/dev/null 2>&1 || [[ -e "$base" ]]; then
 echo 'XOT installation or port already present. No changes.' >&2
 exit 1
fi
[[ $(df -Pk /var/lib/docker 2>/dev/null | awk 'NR==2{print $4}' || true) -gt 4194304 ]] || [[ $(df -Pk / | awk 'NR==2{print $4}') -gt 4194304 ]]
[[ $(awk '/MemAvailable/{print $2}' /proc/meminfo) -gt 2097152 ]] || { echo 'Less than 2 GiB available' >&2; exit 1; }
image=ghcr.io/lampac-nextgen/lampac:latest
sudo -n docker pull "$image"
digest=$(sudo -n docker image inspect "$image" --format '{{index .RepoDigests 0}}')
mkdir -m700 "$base"
cd "$base"
served=0
file=0
cid=''
cleanup(){
 if ((file)); then ts serve --https=8443 --set-path=/xot.js off || true; fi
 if ((served)); then ts serve --https=8443 off || true; fi
 if [[ -n "$cid" ]]; then sudo -n docker rm -f "$cid" >/dev/null || true; fi
 mv "$base" "$base.failed-$(date +%s)" || true
}
trap cleanup EXIT
printf '%s\n' "$prior" > serve-before.json
printf '%s\n' "$digest" > image.txt
openssl rand -hex 32 | tr -d '\n' > passwd
cat > init.conf <<'CONF'
{
  "listen": {
    "version": true,
    "ip": "0.0.0.0",
    "port": 9118,
    "scheme": "https",
    "localhost": "127.0.0.1"
  },
  "BaseModule": {
    "SkipModules": [
      "Catalog",
      "DLNA",
      "JacRed",
      "Sync",
      "TimeCode",
      "TorrServer",
      "Tracks",
      "Transcoding",
      "WebLog",
      "SISI"
    ]
  },
  "chromium": {
    "enable": true,
    "executablePath": "/usr/bin/chromium"
  },
  "openstat": {
    "enable": false
  },
  "online": {
    "name": "XOT Lampac",
    "version": true
  }
}
CONF
printf "(function(){if(!window.Lampa||window.lampac_plugin)return;var s=document.createElement('script');s.src='%s/online.js';s.onerror=function(){Lampa.Noty.show('Lampac недоступний · перевір Tailscale')};document.head.appendChild(s);})();\n" "$url" > xot.js
cat >> xot.js <<'XOTCLIENT'
REMOTE
sed "s|^var API_BASE=.*|var API_BASE='https://xot-online.ai-beta69690.workers.dev';|" public/online.js
cat <<'REMOTE'
XOTCLIENT
cid=$(sudo -n docker run -d --name "$name" --restart unless-stopped --cpus=0.8 --memory=1536m --pids-limit=384 --shm-size=256m --log-opt max-size=8m --log-opt max-file=2 --security-opt no-new-privileges --publish 127.0.0.1:19118:9118 -v "$base/passwd:/lampac/passwd:ro" -v "$base/init.conf:/lampac/init.conf:ro" "$digest")
for i in $(seq 1 60); do
 if curl -fs --max-time 4 -H "Host: $host:8443" -H 'X-Forwarded-Proto: https' http://127.0.0.1:19118/online.js -o check.js && grep -q lampac_plugin check.js; then break; fi
 sleep 2
done
grep -q lampac_plugin check.js
grep -Fq "$url/" check.js || { echo 'Lampac returned unexpected base URL'; exit 1; }
ts serve --bg --https=8443 http://127.0.0.1:19118
served=1
ts serve --bg --https=8443 --set-path=/xot.js "$base/xot.js"
file=1
ts serve status --json > serve-after.json
python3 - <<'PY'
import json
a=json.load(open('serve-before.json')) or {}
b=json.load(open('serve-after.json'))
for key in ('TCP','Web'):
 for k,v in (a.get(key) or {}).items():
  assert b[key][k]==v, 'Existing Serve route changed'
assert '/xot.js' in str(b) and '19118' in str(b)
PY
for query in 'id=603&tmdb_id=603&imdb_id=tt0133093&title=The%20Matrix&original_title=The%20Matrix&year=1999&original_language=en&serial=0' 'id=1396&tmdb_id=1396&imdb_id=tt0903747&title=Breaking%20Bad&original_title=Breaking%20Bad&year=2008&original_language=en&serial=1'; do
 curl -fsS --max-time 90 -H "Host: $host:8443" -H 'X-Forwarded-Proto: https' "http://127.0.0.1:19118/lite/events?$query" | python3 -c 'import json,sys; data=json.load(sys.stdin); names={str(r.get("name") or r.get("balanser")) for r in data if isinstance(r,dict) and r.get("url")}; print("Registered sources:", ", ".join(sorted(names))); print("Positive checks:", [r.get("name") for r in data if isinstance(r,dict) and r.get("show") and not r.get("rch")]); assert len(names)>=2, "Less than two providers"'
done
trap - EXIT
echo "XOT_URL=$url/xot.js"
echo "Lampac: $url/online.js"
echo "Only registration tested. Check audio and playback inside Lampa."
REMOTE
} | ssh -o ServerAliveInterval=30 -o ServerAliveCountMax=5 -o StrictHostKeyChecking=yes -o IdentitiesOnly=yes -i "$key" "$target" 'bash -se' | tee "$log"
plugin=$(sed -n 's/^XOT_URL=//p' "$log" | tail -1)
[[ "$plugin" =~ ^https://[a-z0-9.-]+\.ts\.net:8443/xot\.js$ ]]
for endpoint in "$plugin" "${plugin%/*}/online.js"; do
 if ! curl -fsS --retry 2 --max-time 25 "$endpoint" > "$log" || ! grep -q lampac_plugin "$log" || ! node --check < "$log"; then
   echo "Container started. Mac HTTPS check failed for $endpoint. Check Tailscale." >&2
   exit 2
 fi
done
echo "HTTPS OK. Lampa plugin: $plugin"
