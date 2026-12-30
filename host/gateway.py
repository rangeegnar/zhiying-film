"""ChatECNU connector. Key stays in the host, never in the archive or the UI."""
import http.server, urllib.request, urllib.error, ssl, json, threading, socketserver, shutil, pathlib, re, os
class NoForward(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*a,**kw):return None
def loadkey():
    # Only consult explicit ZhiYing Film credentials; never read a workspace .env.
    if os.environ.get('CHATECNU_API_KEY'): return os.environ['CHATECNU_API_KEY']
    for path in [pathlib.Path.home()/'.config/zhiying-film/ecnu.env']:
        if not path.is_file():continue
        for line in path.read_text().splitlines():
            m=re.fullmatch(r'\s*(?:export\s+)?OPENAI_API_KEY\s*=\s*([^\s#]+)\s*(?:#.*)?',line)
            if m:return m[1].strip("'\"")
    return ''
class Gate(socketserver.ThreadingMixIn,socketserver.UnixStreamServer):
    daemon_threads=True
    allow_reuse_address=False
    def handle_error(self,*args):pass
class API(http.server.BaseHTTPRequestHandler):
    routes={'/v1/chat/completions':{'ecnu-plus','ecnu-max'},'/v1/audio/speech':{'ecnu-tts'},'/v1/images/generations':{'ecnu-image'}}
    def log_message(self,*args):pass
    def do_GET(self):
        if self.path!='/v1/models':return self.send_error(404)
        self.forward(None)
    def do_POST(self):
        valid=self.routes.get(self.path)
        if not valid:return self.send_error(404)
        try:
            size=int(self.headers['Content-Length'])
            if not 0<size<30000000:raise ValueError
            body=self.rfile.read(size)
            d=json.loads(body)
            if not isinstance(d,dict) or d.get('model') not in valid or d.get('n',1)!=1:raise ValueError
        except Exception:return self.send_error(400)
        with self.server.lock:
            if self.server.remaining[self.path]<=0:return self.send_error(429)
            self.server.remaining[self.path]-=1
        self.forward(body)
    def forward(self,body):
        if self.server.test:return self.send_error(503)
        try:
            key=loadkey()
            if not key:return self.send_error(401,'ChatECNU account unavailable')
            request=urllib.request.Request('https://chat.ecnu.edu.cn/open/api'+self.path,data=body,headers={
              'Content-Type':'application/json','Accept':self.headers.get('Accept','application/json'),'Authorization':'Bearer '+key})
            stream=urllib.request.build_opener(NoForward(),urllib.request.ProxyHandler({})).open(request,timeout=240 if body else 8)
        except urllib.error.HTTPError as e:
            return self.send_error(e.code if e.code>=400 else 502,'Cloud service rejected request')
        except Exception:return self.send_error(502)
        with stream:
            self.send_response(200)
            self.send_header('Content-Type',stream.headers.get('Content-Type','application/json'))
            self.send_header('Connection','close')
            self.end_headers()
            while block:=stream.read1(32768):self.wfile.write(block)
def serve(path,test):
    s=Gate(str(path),API)
    s.test=test
    s.remaining={'/v1/chat/completions':240,'/v1/audio/speech':24,'/v1/images/generations':3}
    s.lock=threading.Lock()
    threading.Thread(target=s.serve_forever,daemon=True).start()
    return s
