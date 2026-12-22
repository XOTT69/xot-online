"""Small single-household TV gateway. Lampac is loopback-only."""
import os,json,time,secrets,hmac,threading,re,collections,functools
from html.parser import HTMLParser
from urllib.parse import urlsplit, urlencode,quote,parse_qsl
from urllib.request import Request,build_opener,HTTPRedirectHandler
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
BASE=os.environ['PUBLIC_URL'].rstrip('/')
LOCAL='http://127.0.0.1:19118'
def msx(path):
    dest='link:'+BASE+'/cinema/'
    if path=='/msx/start.json':
        return dict(name='XOT Cinema',version='1.6.0',parameter='menu:'+BASE+'/msx/menu.json')
    return dict(headline='XOT Cinema',action=dest,menu=[dict(label='XOT Cinema',action=dest)])
from urllib.error import HTTPError
import gzip
CATALOG='https://cinemeta-catalogs.strem.io/top/catalog/'
LEGACY='https://v3-cinemeta.strem.io/catalog/'
UK={'tt0944947':'Гра престолів','tt0133093':'Матриця','tt0099785':'Сам удома','tt0903747':'Пуститися берега','tt0468569':'Темний лицар','tt1375666':'Початок','tt0816692':'Інтерстеллар','tt0111161':'Втеча з Шоушенка','tt0068646':'Хрещений батько','tt0120338':'Титанік','tt0110912':'Кримінальне чтиво','tt4574334':'Дивні дива','tt7366338':'Чорнобиль','tt5180504':'Відьмак'}
uk_cache=collections.OrderedDict()
lookup_lock=threading.Lock()
retry_after=0
def external(base,params):
    req=Request(base+'?'+urlencode(params),headers={'User-Agent':'XOTCinema/1.6 (https://github.com/XOTT69/xot-online)','Accept':'application/json, application/sparql-results+json'})
    with build_opener(NoRedirect).open(req,timeout=6) as r:
        return json.loads(r.read(2000000))
def names(ids):
    global retry_after
    if not isinstance(ids,list) or len(ids)>50 or any(not isinstance(i,str) or not re.fullmatch('tt[0-9]{5,12}',i) for i in ids):raise ValueError()
    with lookup_lock:
        missing=[i for i in set(ids) if i not in UK and i not in uk_cache]
        if missing and time.monotonic()>retry_after:
            query='SELECT ?id ?title WHERE { VALUES ?id { '+' '.join('"'+i+'"' for i in missing)+' } ?film wdt:P345 ?id ; rdfs:label ?title . FILTER(LANG(?title)="uk") }'
            try:
                rows=external('https://query.wikidata.org/sparql',dict(query=query,format='json'))['results']['bindings']
                for i in missing:uk_cache[i]=''
                for row in rows:
                    i=row['id']['value']
                    if i in missing:uk_cache[i]=row['title']['value'][:220]
                while len(uk_cache)>5000:uk_cache.popitem(last=False)
            except Exception as e:
                print('Wikidata',report(e),flush=True)
                retry_after=time.monotonic()+60
        return {i:UK.get(i) or uk_cache.get(i) for i in ids if UK.get(i) or uk_cache.get(i)}
@functools.lru_cache(maxsize=96)
def more_titles(q,kind):
    if not q or kind not in ('movie','series'):raise ValueError()
    out=[]
    if re.search('[а-яіїєґ]',q,re.I):
        matches=external('https://www.wikidata.org/w/api.php',dict(action='wbsearchentities',search=q,language='uk',format='json',limit=15))['search']
        ids=[m['id'] for m in matches if re.fullmatch('Q[0-9]+',m['id'])]
        if not ids:return []
        data=external('https://www.wikidata.org/w/api.php',dict(action='wbgetentities',ids='|'.join(ids),props='claims|labels',languages='uk|en',format='json'))['entities']
        for entity in data.values():
            try:
                c=entity['claims']
                types={p['mainsnak']['datavalue']['value']['id'] for p in c['P31']}
                if not types.intersection({'Q5398426','Q1259759','Q581714'} if kind=='series' else {'Q11424','Q24869','Q202866','Q29168811','Q93204'}):continue
                i=c['P345'][0]['mainsnak']['datavalue']['value']
                if not re.fullmatch('tt[0-9]{5,12}',i):continue
                labels=entity['labels']
                uk=labels['uk']['value']
                year=c['P577'][0]['mainsnak']['datavalue']['value']['time'][1:5] if c.get('P577') else ''
                out.append(dict(type=kind,id=i,title=labels.get('en',{}).get('value') or uk,uk=uk,year=year,poster='https://images.metahub.space/poster/small/'+i+'/img'))
            except (KeyError,TypeError,IndexError):continue
    elif kind=='series':
        for entry in external('https://api.tvmaze.com/search/shows',dict(q=q)):
            m=entry['show']
            i=(m.get('externals') or {}).get('imdb')
            if i and re.fullmatch('tt[0-9]{5,12}',i):
                out.append(dict(type=kind,id=i,title=m['name'],year=(m.get('premiered') or '')[:4],poster=(m.get('image') or {}).get('medium',''),genre=' · '.join((m.get('genres') or [])[:2]),credit=m.get('url','')))
    return out

def report(exc):
    cause=getattr(exc,'reason',None)
    return type(exc).__name__+' '+str(getattr(exc,'code',''))+' '+(type(cause).__name__ if cause else '')
def allowed(url):
    u=urlsplit(url)
    return u.scheme=='https' and u.netloc in ('cinemeta-catalogs.strem.io','v3-cinemeta.strem.io','cinemeta-live.strem.io','cinemeta-search.strem.io','cinemeta.strem.io') and ('/catalog/' in u.path or re.fullmatch(r'/meta/(movie|series)/tt[0-9]+[.]json',u.path))
class CatalogRedirect(HTTPRedirectHandler):
    max_redirections=4
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        if not allowed(newurl):return None
        return super().redirect_request(req,fp,code,msg,headers,newurl)
class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self,*args):return None
def fetch(url):
    local=url.startswith(LOCAL+'/lite/')
    if not local and not allowed(url):raise ValueError()
    headers={'User-Agent':'XOTCinema/1.0','Accept-Encoding':'identity'}
    if local:headers.update({'Host':'127.0.0.1:19118','X-Forwarded-Proto':'http'})
    with build_opener(NoRedirect if local else CatalogRedirect).open(Request(url,headers=headers),timeout=42 if local else 9) as r:
        if r.headers.get('Content-Encoding','').lower()=='gzip':
            with gzip.GzipFile(fileobj=r) as f: raw=f.read(5000001)
        else:raw=r.read(5000001)
        if len(raw)>5000000:raise OverflowError()
        return raw.decode('utf-8-sig','replace')
@functools.lru_cache(maxsize=64)
def catalog(kind,q,slot,skip=0,genre='',sort='top'):
    if kind not in ('movie','series'):raise ValueError()
    if sort not in ('top','year','imdbRating') or not 0<=skip<=50000:raise ValueError()
    if genre and not re.fullmatch(r'[A-Za-z0-9 -]{1,24}',genre):raise ValueError()
    extra=[]
    if q:extra.append('search='+quote(q,safe=''))
    elif genre:extra.append('genre='+quote(genre,safe=''))
    if skip:extra.append('skip='+str(skip))
    path=kind+'/'+sort+('/'+'&'.join(extra) if extra else '')+'.json'
    direct=CATALOG.replace('/top/','/'+sort+'/')
    for base in ((LEGACY,direct) if q or sort!='top' else (direct,LEGACY)):
        try:
            metas=json.loads(fetch(base+path))['metas']
            if not isinstance(metas,list):raise TypeError()
            items=[]
            for m in metas:
                if not isinstance(m,dict):continue
                imdb=next((v for v in (m.get('imdb_id'),m.get('id')) if isinstance(v,str) and re.fullmatch(r'tt\d+',v)),None)
                if not imdb or not m.get('name'):continue
                genres=m.get('genres') or m.get('genre') or []
                year=re.search(r'\d{4}',str(m.get('releaseInfo') or m.get('year') or ''))
                items.append(dict(type=kind,id=imdb,title=m['name'],year=year.group() if year else '',
                    language=lang(m),poster=m.get('poster') or '',rating=m.get('imdbRating') or '',
                    genre=' · '.join(map(str,genres[:2])) if isinstance(genres,list) else str(genres)))
                if len(items)==50:break
            if items or ((q or skip or genre) and not metas):return items
            raise ValueError('No usable metadata')
        except Exception as e:
            print('Catalog error',kind,urlsplit(base).hostname,report(e),flush=True)
    raise RuntimeError('Catalog unavailable')
def lang(m):
    v=str(m.get('original_language') or m.get('language') or '').split(',')[0].strip().lower()
    return {'korean':'ko','chinese':'zh','mandarin':'zh','thai':'th','japanese':'ja','english':'en','ukrainian':'uk'}.get(v,v if re.fullmatch('[a-z]{2}',v) else '')
@functools.lru_cache(maxsize=1200)
def metadata(kind,imdb,slot):
    if kind not in ('series','movie') or not re.fullmatch(r'tt[0-9]{5,12}',imdb):raise ValueError()
    data=json.loads(fetch('https://v3-cinemeta.strem.io/meta/'+kind+'/'+imdb+'.json'))['meta']
    return dict(rating=data.get('imdbRating') or '',language=lang(data))
links=collections.OrderedDict()
lock=threading.Lock()
def option(label,url,play=False):
    if not isinstance(url,str) or not url:return None
    u=urlsplit(url)
    if u.netloc in ('127.0.0.1:19118','localhost:19118','127.0.0.1:9118','localhost:9118','') and re.fullmatch(r'/lite/[\w./-]+',u.path) and '..' not in u.path:
        key=secrets.token_hex(16)
        with lock:
            if len(links)>=5000:links.popitem(last=False)
            links[key]=LOCAL+u.path+('?'+u.query if u.query else '')
        return dict(label=label,key=key)
    if play and u.scheme=='https' and u.hostname and u.hostname not in ('localhost','127.0.0.1','::1'):
        return dict(label=label,src=url)
def sources(d):
    return list(source_cache(str(d.get('title',''))[:150],str(d.get('type','')),str(d.get('id',''))[:24],int(d.get('year') or 0),int(time.time()/90),lang(d)))
@functools.lru_cache(maxsize=64)
def source_cache(title,kind,imdb,year,slot,language=''):
    d=dict(title=title,type=kind,id=imdb,year=year)
    name=str(d['title'])[:150].strip()
    if not name:raise ValueError()
    imdb=d.get('id','')
    params=dict(title=name,original_title=name,serial=int(d.get('type')=='series'),year=int(d.get('year') or 0))
    if re.fullmatch(r'tt\d+',imdb):params.update(imdb_id=imdb,id=imdb)
    if language:params['original_language']=language
    params.update(source='imdb' if imdb else 'manual',clarification=int(not imdb),similar='false')
    data=json.loads(fetch(LOCAL+'/lite/events?'+urlencode(params)))
    if not isinstance(data,list):raise TypeError()
    result=[]
    for x in sorted(data,key=lambda x:x.get('show') is False):
        if x.get('rch'):continue
        base=x.get('url')
        if not isinstance(base,str) or not base:continue
        # Lampac events supply a provider endpoint. Append the card on the first hop only.
        existing={k.lower() for k,_ in parse_qsl(urlsplit(base).query,keep_blank_values=True)}
        extra=urlencode({k:v for k,v in params.items() if k not in existing},quote_via=quote)
        target=base+('&' if '?' in base else '?')+extra if extra else base
        label=(x.get('name') or x.get('balanser') or 'Джерело').replace('(Украинский)','· UA')
        item=option(label+(' · перевірити' if x.get('show') is False else ''),target)
        if item:result.append(item)
    if not result:print('Sources error count',len(data),'rch',sum(bool(x.get('rch')) for x in data),flush=True)
    result.sort(key=lambda x:('перевірити' in x['label'],'· UA' not in x['label']))
    if d['type']=='series':
        result.sort(key=lambda x:not x['label'].startswith('Filmix'))
    return result
def expand(x,label):
    result=[]
    if not isinstance(x,dict):return result
    play=x.get('method','play')=='play'
    urls=x.get('quality') if isinstance(x.get('quality'),dict) and play else {}
    for quality,url in list(urls.items())+[('',x.get('url'))]:
        if not quality and result:continue
        if not isinstance(url,str):continue
        for i,address in enumerate(url.split(' or ')[:3]):
            note='резерв '+str(i) if i else ''
            item=option(' · '.join(filter(None,[label,str(quality),note])),address.strip(),play)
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
            for v in expand(d,label):
                if a.get('e'):v['episode']=a['e']
                if 'videos__button' in (a.get('class') or ''):v['button']=True
                if d.get('method')=='call':v['call']=True
                self.items.append(v)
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
class AccountRequired(Exception):pass
class MenuLoop(Exception):pass
def local_page(url):
    seen=set()
    for _ in range(5):
        if url in seen:raise MenuLoop()
        seen.add(url)
        try:return fetch(url).strip(),seen
        except HTTPError as e:
            if e.code not in (301,302,303,307,308):raise
            from urllib.parse import urljoin
            target=urljoin(url,e.headers.get('Location',''))
            u=urlsplit(target)
            if (u.scheme not in ('http','https') or u.netloc not in ('127.0.0.1:19118','localhost:19118','127.0.0.1:9118','localhost:9118')
                or not re.fullmatch(r'/lite/[\w./-]+',u.path) or '..' in u.path):raise
            url=LOCAL+u.path+('?'+u.query if u.query else '')
    raise MenuLoop()
def resolve(key):
    with lock:url=links.get(key)
    if not url:raise ValueError('expired')
    raw,seen=local_page(url)
    if raw.startswith('['):
        return [item for v in json.loads(raw) if isinstance(v,dict) for item in expand(v,v.get('title') or 'Відкрити')][:500]
    if raw.startswith('{'):
        obj=json.loads(raw)
        if 'accsdb' in obj and not obj.get('url'):raise AccountRequired()
        return expand(obj,obj.get('title') or 'Відтворити')
    p=Options();p.feed(raw);p.close();p.flush()
    with lock:
        items=[v for v in p.items if v.get('src') or links.get(v.get('key')) not in seen]
    if not items and p.items:raise MenuLoop()
    import hashlib
    for item in items:
        if item.get('key'):
            with lock:dest=links.get(item['key'],'')
            item['identity']=hashlib.sha256(dest.encode()).hexdigest()[:20]
    return sorted(items,key=lambda v:v.get('button',False))[:500]
@functools.lru_cache(maxsize=192)
def cached_menu(key,slot):
    return resolve(key)
def menu(key):return cached_menu(key,int(time.time()/90))
@functools.lru_cache(maxsize=256)
def available(key,slot):
    seen=set()
    queue=[(key,0)]
    deadline=time.monotonic()+24
    for _ in range(6):
        if not queue or time.monotonic()>deadline:break
        k,depth=queue.pop(0)
        with lock:url=links.get(k)
        if not url or url in seen:continue
        seen.add(url)
        try:items=menu(k)
        except AccountRequired:break
        except Exception:continue
        if any(v.get('src') for v in items):return True
        if depth<4:
            follow=[(v['key'],depth+1) for v in items if v.get('key') and not v.get('button')]
            queue=follow[:2]+queue+follow[2:4]
    return False
attempts=collections.deque()
probes=threading.BoundedSemaphore(4)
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
        self.end_headers();self.wfile.write(data)
    def do_GET(self):
        path=urlsplit(self.path).path
        if path in ('/msx/start.json','/msx/menu.json'):return self.send(msx(path))
        if path in ('/','/cinema/','/cinema'):return self.send(Path(__file__).with_name('index.html').read_bytes(),200,'text/html')
        if path=='/session':return self.send({'ok':True})
        self.send({},404)
    def do_POST(self):
        if self.headers.get('Content-Type','').split(';')[0]!='application/json' or self.headers.get('Origin',BASE)!=BASE:return self.send({},403)
        try:
            n=int(self.headers.get('Content-Length','0'))
            if not 0<n<5000:raise ValueError()
            d=json.loads(self.rfile.read(n))
            if not isinstance(d,dict):raise ValueError()
        except Exception:return self.send({},400)
        if self.path not in ('/catalog','/sources','/check','/open','/meta','/names','/more'):return self.send({},404)
        with lock:
            now=time.monotonic()
            while attempts and attempts[0]<now-60:attempts.popleft()
            if len(attempts)>=180:return self.send({},429)
            attempts.append(now)
        if self.path=='/check':
            key=d.get('key')
            if not isinstance(key,str) or key not in links:return self.send({},410)
            if not probes.acquire(False):return self.send({},503)
            try:return self.send({'ok':available(key,int(time.time()/90))})
            finally:probes.release()
        if not jobs.acquire(False):return self.send({},503)
        try:
            if self.path=='/catalog':result=catalog(d['type'],str(d.get('q',''))[:100],int(time.time()/1800),int(d.get('skip',0)),d.get('genre',''),d.get('sort','top'))
            elif self.path=='/names':result=names(d['ids'])
            elif self.path=='/more':result=more_titles(str(d['q']).strip()[:95],d['type'])
            elif self.path=='/meta':result=metadata(d['type'],d['id'],int(time.time()/86400))
            elif self.path=='/sources':result=sources(d)
            elif self.path=='/open':result=menu(d['key'])
            else:return self.send({},404)
        except AccountRequired:return self.send({},403)
        except MenuLoop:return self.send({},409)
        except HTTPError as e:return self.send({},503 if e.code==503 else 502)
        except Exception as e:
            print('Gateway error',self.path if self.path in ('/sources','/catalog','/open') else 'other',report(e),flush=True)
            return self.send({'error':type(e).__name__},410 if str(e)=='expired' else 502)
        finally:jobs.release()
        return self.send(result)
if __name__=='__main__':
    ThreadingHTTPServer(('127.0.0.1',int(os.environ.get('PORT','9099'))),Handler).serve_forever()
