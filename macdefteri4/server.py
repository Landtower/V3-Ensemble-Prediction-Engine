from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from pathlib import Path
from provider import export,fetch
import webbrowser,os,json,datetime,threading,getpass
ROOT=Path(__file__).resolve().parent
class App(BaseHTTPRequestHandler):
 def reply(self,body,mime='application/json',status=200):
  self.send_response(status)
  self.send_header('Content-Type',mime+'; charset=utf-8')
  self.send_header('Cache-Control','no-store')
  self.send_header('X-Frame-Options','DENY')
  self.end_headers()
  self.wfile.write(body if isinstance(body,bytes) else json.dumps(body).encode())
 def do_GET(self):
  if self.headers.get('Host')!=self.server.host or self.path!='/':return self.send_error(404)
  self.reply((ROOT/'MacDefteri4.html').read_bytes(),'text/html')
 def do_POST(self):
  if self.headers.get('Host')!=self.server.host or self.headers.get('Origin')!='http://'+self.server.host or self.headers.get('X-Mac')!='4':return self.send_error(403)
  if not os.getenv('API_FOOTBALL_KEY'):return self.reply('API anahtarı eksik.',status=400)
  try:
   if self.path.startswith('/date/'):
    day=datetime.date.fromisoformat(self.path[6:]).isoformat()
    rows=fetch('fixtures?timezone=Europe%2FIstanbul&date=',day)
    return self.reply([[x['fixture']['id'],x['teams']['home']['name'],x['teams']['away']['name']] for x in rows])
   if self.path.startswith('/match/') and self.path[7:].isdigit():return self.reply(export(int(self.path[7:])))
   self.send_error(404)
  except Exception:return self.reply('Sağlayıcı yanıt vermedi. Anahtarı, kota ve kapsamı kontrol edin.',status=502)
if __name__=='__main__':
 if not os.getenv('API_FOOTBALL_KEY'):os.environ['API_FOOTBALL_KEY']=getpass.getpass('API-Football anahtarı (çevrimdışı için Enter) ')
 srv=ThreadingHTTPServer(('127.0.0.1',18764),App)
 srv.host='127.0.0.1:'+str(srv.server_port)
 print('http://'+srv.host)
 threading.Timer(.4,webbrowser.open,args=('http://'+srv.host,)).start()
 srv.serve_forever()
