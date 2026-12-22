"""Small single-household TV gateway. Lampac is loopback-only."""
import os,json,time,secrets,hmac,threading,re,collections,functools
from html.parser import HTMLParser
from urllib.parse import urlsplit, urlencode,quote
from urllib.request import Request,build_opener,HTTPRedirectHandler
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
BASE=os.environ['PUBLIC_URL'].rstrip('/')
PIN=os.environ['CINEMA_PIN']
assert len(PIN)>=8
SESSION=secrets.token_urlsafe(32)
LOCAL='http://127.0.0.1:19118'
def msx(path):
    dest='link:'+BASE+'/cinema/'
    if path=='/msx/start.json':
        return dict(name='XOT Cinema',version='1.0.0',parameter='menu:'+BASE+'/msx/menu.json')
    return dict(headline='XOT Cinema',action=dest,menu=[dict(label='XOT Cinema',action=dest)])
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args):return None
def fetch(url):
    local=url.startswith(LOCAL+'/lite/')
    if not local and not url.startswith('https://v3-cinemeta.strem.io/catalog/'):raise ValueError()
    headers={'User-Agent':'XOTCinema/1.0','Accept-Encoding':'identity'}
    if local:headers.update({'Host':'127.0.0.1:19118','X-Forwarded-Proto':'http'})
    with build_opener(NoRedirect).open(Request(url,headers=headers),timeout=38 if local else 10) as r:
        return r.read(3000000).decode('utf8','replace')
@functools.lru_cache(maxsize=64)
def catalog(kind,q,slot):
    if kind not in ('movie','series'):raise ValueError()
    suffix='/search='+quote(q,safe='') if q else ''
    data=json.loads(fetch('https://v3-cinemeta.strem.io/catalog/'+kind+'/top'+suffix+'.json'))
    return [dict(type=kind,id=m['id'],title=m['name'],year=str(m.get('releaseInfo') or '')[:4],
        poster=m.get('poster') or '',rating=m.get('imdbRating') or '',genre=' · '.join((m.get('genres') or [])[:2]))
        for m in data['metas'][:60] if m.get('name') and re.fullmatch(r'tt\d+',m.get('id',''))]
links=collections.OrderedDict()
lock=threading.Lock()
def option(label,url,play=False):
    if not isinstance(url,str) or not url:return None
    u=urlsplit(url)
    if u.netloc in ('127.0.0.1:19118','localhost:19118','') and re.fullmatch(r'/lite/[\w./-]+',u.path) and '..' not in u.path:
        key=secrets.token_hex(16)
        with lock:
            if len(links)>=5000:links.popitem(last=False)
            links[key]=LOCAL+u.path+('?'+u.query if u.query else '')
        return dict(label=label,key=key)
    if play and u.scheme=='https' and u.hostname and u.hostname not in ('localhost','127.0.0.1','::1'):
        return dict(label=label,src=url)
def sources(d):
    name=str(d['title'])[:150].strip()
    if not name:raise ValueError()
    imdb=d.get('id','')
    params=dict(title=name,original_title=name,serial=int(d.get('type')=='series'),year=int(d.get('year') or 0))
    if re.fullmatch(r'tt\d+',imdb):params.update(imdb_id=imdb,id=imdb)
    data=json.loads(fetch(LOCAL+'/lite/events?'+urlencode(params)))
    result=[]
    for x in sorted(data,key=lambda x:x.get('show') is False):
        if x.get('rch'):continue
        item=option((x.get('name') or x.get('balanser') or 'Джерело')+(' · перевірити' if x.get('show') is False else ''),x.get('url'))
        if item:result.append(item)
    return result
def expand(x,label):
    result=[]
    if not isinstance(x,dict):return result
    play=x.get('method','play')=='play'
    urls=x.get('quality') if isinstance(x.get('quality'),dict) and play else {}
    for quality,url in list(urls.items())+[('',x.get('url'))]:
        if not quality and result:continue
        item=option(' · '.join(filter(None,[label,str(quality)])),url,play)
        if item:result.append(item)
    return result
class Options(HTMLParser):
    def __init__(self):
        super().__init__();self.items=[];self.pending=None
    def flush(self):
        if self.pending:
            a,d,t=self.pending
            label=' '.join(t.split()) or d.get('title') or 'Відкрити'
            if a.get('e'):label='S'+str(a.get('s') or '1')+' E'+a['e']+' · '+label
            self.items.extend(expand(d,label))
        self.pending=None
    def handle_starttag(self,tag,attrs):
        a=dict(attrs)
        if 'data-json' in a:
            self.flush()
            try:d=json.loads(a['data-json'])
            except (TypeError,ValueError):return
            if isinstance(d,dict):self.pending=[a,d,'']
    def handle_data(self,text):
        if self.pending:self.pending[2]+=text+' '
def resolve(key):
    with lock:url=links.get(key)
    if not url:raise ValueError()
    raw=fetch(url).strip()
    if raw.startswith('{'):
        obj=json.loads(raw)
        return expand(obj,obj.get('title') or 'Відтворити')
    p=Options();p.feed(raw);p.close();p.flush()
    return p.items[:500]
attempts=collections.deque()
jobs=threading.BoundedSemaphore(6)
class Handler(BaseHTTPRequestHandler):
    def log_message(self,*args):pass
    def setup(self):
        super().setup();self.connection.settimeout(15)
    def send(self,data,status=200,mime='application/json',cookie=False):
        if not isinstance(data,bytes):data=json.dumps(data,ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header('Content-Type',mime+'; charset=utf-8')
        self.send_header('Content-Length',str(len(data)))
        self.send_header('Cache-Control','no-store')
        self.send_header('Referrer-Policy','no-referrer')
        self.send_header('X-Content-Type-Options','nosniff')
        if self.path.startswith('/msx/'):self.send_header('Access-Control-Allow-Origin','*')
        if cookie:self.send_header('Set-Cookie','xot='+SESSION+'; HttpOnly; Secure; SameSite=Lax; Path=/; Max-Age=7776000')
        self.end_headers();self.wfile.write(data)
    def auth(self):
        return 'xot='+SESSION in self.headers.get('Cookie','').split('; ')
    def do_GET(self):
        path=urlsplit(self.path).path
        if path in ('/msx/start.json','/msx/menu.json'):return self.send(msx(path))
        if path in ('/','/cinema/','/cinema'):return self.send(Path(__file__).with_name('index.html').read_bytes(),200,'text/html')
        if path=='/session':return self.send({'ok':self.auth()})
        self.send({},404)
    def do_POST(self):
        if self.headers.get('Content-Type','').split(';')[0]!='application/json' or self.headers.get('Origin',BASE)!=BASE:return self.send({},403)
        try:
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<5000:raise ValueError()
            d=json.loads(self.rfile.read(n))
            if not isinstance(d,dict):raise ValueError()
        except Exception:return self.send({},400)
        if self.path=='/login':
            with lock:
                while attempts and attempts[0]<time.monotonic()-60:attempts.popleft()
                if len(attempts)>=8:return self.send({},429)
                ok=hmac.compare_digest(str(d.get('pin','')).encode(),PIN.encode())
                if not ok:attempts.append(time.monotonic())
            return self.send({'ok':ok},200 if ok else 401,cookie=ok)
        if not self.auth():return self.send({},401)
        if not jobs.acquire(False):return self.send({},503)
        try:
            if self.path=='/catalog':result=catalog(d['type'],str(d.get('q',''))[:100],int(time.time()/1800))
            elif self.path=='/sources':result=sources(d)
            elif self.path=='/open':result=resolve(d['key'])
            else:return self.send({},404)
        except Exception:return self.send({},502)
        finally:jobs.release()
        self.send(result)
if __name__=='__main__':
    ThreadingHTTPServer(('127.0.0.1',int(os.environ.get('PORT','9099'))),Handler).serve_forever()
