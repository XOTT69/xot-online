import os, unittest, json, io
from unittest.mock import patch
os.environ.update(PUBLIC_URL='https://example.org',CINEMA_PIN='12345678')
import server as s
class Test(unittest.TestCase):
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
 def test_empty(self):
    with patch.object(s,'fetch',return_value='[]'):
        self.assertEqual(s.sources({'title':'Test','type':'movie'}),[])
 def test_login(self):
    def request(path,body):
        a=s.Handler.__new__(s.Handler)
        a.path=path;a.headers={'Content-Type':'application/json','Content-Length':str(len(body))};a.rfile=io.BytesIO(body)
        a.send=lambda data,status=200,**kw:status
        return a.do_POST()
    self.assertEqual(request('/login',b'{"pin":"12345678"}'),200)
    self.assertEqual(request('/login',b'{"pin":"999"}'),401)
    self.assertEqual(request('/catalog',b'{}'),401)
if __name__=='__main__':unittest.main()