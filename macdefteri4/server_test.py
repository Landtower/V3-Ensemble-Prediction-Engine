from server import App,ThreadingHTTPServer
import threading,urllib.request as u,urllib.error,os
with ThreadingHTTPServer(('127.0.0.1',0),App) as s:
 s.host='127.0.0.1:'+str(s.server_port)
 url='http://'+s.host
 threading.Thread(target=s.serve_forever,daemon=True).start()
 assert 'Maç Defteri'.encode() in u.urlopen(url).read()
 os.environ.pop('API_FOOTBALL_KEY',None)
 for origin,expected in [('https://example.org',403),(url,400)]:
  try:u.urlopen(u.Request(url+'/match/1',headers={'Origin':origin,'X-Mac':'4'},method='POST'))
  except urllib.error.HTTPError as e:assert e.code==expected
  else:raise AssertionError()
 s.shutdown()
