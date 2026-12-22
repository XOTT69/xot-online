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
connect "cd '$remote' && bash -se" <<'REMOTE' | tee update.log
set -euo pipefail
umask 077
d(){ sudo -n docker "$@" </dev/null; }
app=$(d inspect xot-cinema --format '{{range .Mounts}}{{if eq .Destination "/app"}}{{.Source}}{{end}}{{end}}')
[[ "$app" == "$HOME"/xot-cinema.*/app && -f "$app/server.py" ]]
image=$(d inspect xot-cinema --format '{{.Image}}')
chmod 755 .
chmod 644 server.py index.html
cat > verify.py <<'PY'
import server as s,concurrent.futures as cf
def inspect_source(x):
    try:
        variants=s.resolve(x['key'])
        print('Options',x['label'],len(variants),'direct',sum('src' in v for v in variants),flush=True)
        if not variants:
            response=s.fetch(s.links[x['key']])
            print('Format',len(response),'data-json',response.count('data-json'),'proxy',response.count('/proxy/'),'rch','"rch"' in response,flush=True)
        return len(variants)
    except Exception as e:
        print('Provider',x['label'],s.report(e),flush=True)
        return 0
for kind,name,imdb,year in [('movie','The Matrix','tt0133093',1999),('series','Breaking Bad','tt0903747',2008)]:
    print('Checking',kind,flush=True)
    items=s.catalog(kind,'',1)
    assert items
    try:
        second=s.catalog(kind,'',1,50)
        print('Catalog',kind,len(items),'next page unique',len({x['id'] for x in second}-{x['id'] for x in items}),flush=True)
    except Exception as e:print('Page error',s.report(e),flush=True)
    sources=s.sources(dict(type=kind,title=name,id=imdb,year=year))
    print('Providers',len(sources),flush=True)
    with cf.ThreadPoolExecutor(4) as pool:
        counts=list(pool.map(inspect_source,sources[:6]))
        if not any(counts):counts+=list(pool.map(inspect_source,sources[6:12]))
    if not any(counts):raise SystemExit('No options. Live version preserved.')
PY
chmod 644 verify.py
echo 'XOT Cinema 1.1 • testing on Oracle'
d run --rm --network host --read-only --user 65534:65534 --cap-drop ALL --memory=256m --cpus=.5 -v "$PWD:/verify:ro" -e CINEMA_PIN=00000000 -e PUBLIC_URL=https://example.org "$image" python -B /verify/verify.py
backup=$(mktemp -d "$(dirname "$app")/backup.XXXXXXXX")
cp "$app/server.py" "$app/index.html" "$backup/"
echo "Backup $backup"
restore(){
 set +e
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
 if curl -fsS --max-time 3 http://127.0.0.1:9099/cinema/ -o checked.html 2>/dev/null && cmp -s index.html checked.html; then
  trap - EXIT HUP INT TERM
  echo 'XOT Cinema 1.1 OK'
  exit 0
 fi
 sleep 1
done
exit 1
REMOTE