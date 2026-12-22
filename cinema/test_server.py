import os, unittest, json, io
from unittest.mock import patch
os.environ.update(PUBLIC_URL='https://example.org',CINEMA_PIN='12345678')
import server as s
class Test(unittest.TestCase):
 def test_catalog(self):
    with patch.object(s,'fetch',return_value=json.dumps({'metas':[{'imdb_id':'tt123','name':'Drama','genre':['Comedy'],'year':2024},{'id':'tt234','name':'Series'}]})) as get:
        items=s.catalog('series','',1)
        self.assertEqual(items[0]['year'],'2024')
        self.assertEqual(items[1]['id'],'tt234')
        self.assertEqual(get.call_args.args[0],s.CATALOG+'series/top.json')
 def test_retry(self):
    with patch.object(s,'fetch',side_effect=[TimeoutError(),json.dumps({'metas':[{'name':'Film','imdb_id':'tt345'}]})]) as get:
        self.assertEqual(s.catalog('movie','',2)[0]['title'],'Film')
        self.assertEqual(get.call_count,2)
 def test_redirect(self):
    obj=s.CatalogRedirect()
    r=s.Request(s.LEGACY+'movie/top.json')
    self.assertTrue(obj.redirect_request(r,None,302,'',{},s.CATALOG+'movie/top.json'))
    for url in ('http://127.0.0.1/catalog/','https://example.net/catalog/','https://v3-cinemeta.strem.io.evil.com/catalog/'):
        self.assertIsNone(obj.redirect_request(r,None,302,'',{},url))
    self.assertIsNone(s.NoRedirect().redirect_request(r,None,302,'',{},s.CATALOG+'movie/top.json'))
 def test_msx(self):
    self.assertEqual(s.msx('/msx/start.json')['parameter'],'menu:https://example.org/msx/menu.json')
    self.assertEqual(s.msx('/msx/menu.json')['action'],'link:https://example.org/cinema/')
 def test_flow(self):
    with patch.object(s,'fetch',side_effect=[
     '[{"name":"One","url":"http://127.0.0.1:19118/lite/one"},{"name":"bad","url":"http://example.com/lite/bad"}]',
     """<div s="2" e="3" data-json='{"method":"call","url":"/lite/one/video"}'>Voice</div>""",
     '{"method":"play","quality":{"720p":"https://example.org/test.mp4"}}']):
        a=s.sources(dict(title="Test",type="series",id="tt123"))
        self.assertEqual(len(a),1)
        b=s.resolve(a[0]['key'])[0]
        self.assertIn('S2 E3',b['label'])
        self.assertIn('720p',s.resolve(b['key'])[0]['label'])
 def test_guard(self):
    for u in ['file:///etc/hosts','/lite/../admin','//example.org/lite/b','/admin','http://127.0.0.1:9099/lite/test']:
        self.assertIsNone(s.option('x',u))
    self.assertRaises(ValueError,s.resolve,'unknown')
 def test_card_query(self):
    with patch.object(s,'fetch',return_value='[{"name":"Source","url":"/lite/one?mode=2&title=Original"}]'):
        a=s.sources(dict(title='Матриця',type='movie',year=1999,id='tt0133093'))
        uri=s.urlsplit(s.links[a[0]['key']])
        params=dict(s.parse_qsl(uri.query))
        self.assertEqual(params['mode'],'2')
        self.assertEqual(params['title'],'Original')
        self.assertEqual(params['original_title'],'Матриця')
        self.assertEqual(params['imdb_id'],'tt0133093')
        self.assertEqual(params['serial'],'0')
        self.assertEqual(params['year'],'1999')
 def test_pages(self):
    with patch.object(s,'fetch',return_value='{"metas":[]}') as get:
        self.assertEqual(s.catalog('series','',11,50,'Action','top'),[])
        self.assertIn('genre=Action&skip=50.json',get.call_args.args[0])
 def test_fallbacks(self):
    items=s.expand({'url':'https://a.test/movie.mp4 or https://b.test/movie.mp4'},'ua')
    self.assertEqual(len(items),2)
 def test_empty(self):
    with patch.object(s,'fetch',return_value='[]'):
        self.assertEqual(s.sources({'title':'Test','type':'movie'}),[])
 def test_public(self):
    def request(path,body):
        a=s.Handler.__new__(s.Handler)
        a.path=path;a.headers={'Content-Type':'application/json','Content-Length':str(len(body))};a.rfile=io.BytesIO(body)
        a.send=lambda data,status=200,**kw:status
        return a.do_POST()
    self.assertEqual(request('/login',b'{}'),404)
    with patch.object(s,'catalog',return_value=[]):
        self.assertEqual(request('/catalog',b'{"type":"movie"}'),200)
 def test_source_filter(self):
    k=s.option('film','/lite/mock')['key']
    with patch.object(s,'menu',return_value=[]) as get:
        self.assertFalse(s.available(k,1))
        self.assertFalse(s.available(k,1))
        self.assertEqual(get.call_count,1)
    with patch.object(s,'menu',return_value=[{'src':'https://example.org/x.mp4'}]):
        self.assertTrue(s.available(k,2))

class Playback(unittest.TestCase):
 def redirect(self,path):
    return s.HTTPError('http://localhost',302,'',{'Location':path},None)
 def test_local(self):
    with patch.object(s,'fetch',side_effect=[self.redirect('/lite/new?a=b'),'{"url":"https://example.org/movie.mp4"}']) as f:
        self.assertIn('src',s.resolve(s.option('a','/lite/old')['key'])[0])
        self.assertEqual(f.call_args.args[0],s.LOCAL+'/lite/new?a=b')
 def test_reject(self):
    for path in ['/admin','https://example.org/lite/m','http://127.0.0.1:9099/lite/x']:
        with patch.object(s,'fetch',side_effect=self.redirect(path)):
            self.assertRaises(s.HTTPError,s.local_page,s.LOCAL+'/lite/start')
 def test_loop(self):
    with patch.object(s,'fetch',side_effect=self.redirect('/lite/start')):
        self.assertRaises(s.MenuLoop,s.local_page,s.LOCAL+'/lite/start')
 def test_gate(self):
    with patch.object(s,'fetch',return_value='{"accsdb":true,"msg":"restricted"}'):
        self.assertRaises(s.AccountRequired,s.resolve,s.option('a','/lite/b')['key'])
class NewFeatures(unittest.TestCase):
 def test_meta(self):
    with patch.object(s,'fetch',return_value='{"meta":{"imdbRating":"9.2","language":"Korean"}}'):
        self.assertEqual(s.metadata('series','tt123456',1),dict(language='ko',rating='9.2'))
    self.assertRaises(ValueError,s.metadata,'series','../',1)
 def test_voice(self):
    p=s.Options()
    p.feed("""<div class="videos__button" data-json='{"method":"link","url":"/lite/a"}'>UATeam</div><div e="3" s="1" data-json='{"url":"https://example.org/test.mp4"}'>3 серия</div>""")
    p.flush()
    self.assertTrue(p.items[0]['button'])
    self.assertEqual(p.items[1]['episode'],'3')
class Locale(unittest.TestCase):
 def test_local(self):
    self.assertEqual(s.names(['tt0944947']),{'tt0944947':'Гра престолів'})
    self.assertRaises(ValueError,s.names,['x" }'])
    self.assertRaises(ValueError,s.names,['tt0133093']*51)
 def test_batch(self):
    with patch.object(s,'external',return_value={'results':{'bindings':[{'id':{'value':'tt1234567'},'title':{'value':'Українська назва'}}]}}) as f:
        for _ in range(2):self.assertEqual(s.names(['tt1234567'])['tt1234567'],'Українська назва')
        self.assertEqual(f.call_count,1)
 def test_more(self):
    with patch.object(s,'external',return_value=[dict(show=dict(name='Dark',externals={'imdb':'tt5753856'}))]):
        self.assertEqual(s.more_titles('Dark','series')[0]['id'],'tt5753856')
 def test_uk(self):
    def claim(x):return [{'mainsnak':{'datavalue':{'value':x}}}]
    with patch.object(s,'external',side_effect=[{'search':[{'id':'Q12'}]},{'entities':{'Q12':dict(labels={'uk':{'value':'Матриця'}},claims=dict(P31=claim({'id':'Q11424'}),P345=claim('tt0133093')))}}]):
        self.assertEqual(s.more_titles('Матриця','movie')[0]['uk'],'Матриця')
if __name__=='__main__':unittest.main()
