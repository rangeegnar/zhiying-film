"""ChatECNU connector. Key stays in the host, never in the archive or the UI."""
import http.server, urllib.request, urllib.error, ssl, json, threading, socketserver, shutil, pathlib, re, os
import yaml


def allowed(profile, route, model):
    """Read only ChatECNU rows bound to this gateway. Never take a URL from a request."""
    if not isinstance(model, str) or not model or len(model)>160:
        return False
    if route == '/v1/images/generations':
        return model == 'ecnu-image'
    try:
        if profile.is_symlink() or not profile.is_file() or profile.stat().st_size > 2_000_000:
            return False
        rows = yaml.safe_load(profile.read_text(encoding='utf-8'))
        configs = {r.get('id'):r.get('config',{}) for r in rows if isinstance(r,dict)}
        provider = configs['llm-pi-ai']['providers']['chatecnu']
        if provider['baseURL'].rstrip('/') != 'http://127.0.0.1:18783/v1':
            return False
        saved = configs.get('film-command-v13',{}).get('speechModels',[])
        speech = any(x.get('provider')=='chatecnu' and x.get('model')==model for x in saved)
        row = next((m for m in provider.get('models',[]) if m.get('id')==model),None)
        if row is not None:
            speech = speech or bool(re.search(
                r'(?:^|[-_/.\s:])(?:tts\d*|text[-_. ]?to[-_. ]?speech|speech(?:[-_. ]?synthesis)?|voice[-_. ]?synthesis)(?:$|[-_/.\s:])|语音合成|文字转语音',
                model + ' ' + str(row.get('name','')), re.I))
        if route == '/v1/audio/speech':
            return speech
        return route == '/v1/chat/completions' and row is not None and not speech
    except (OSError,ValueError,AttributeError,KeyError,TypeError,RecursionError,yaml.YAMLError):
        return False

class NoForward(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*a,**kw):return None

def rejection_reason(error):
    """Return only known categories, never service messages or request data."""
    fallback = 'Cloud service rejected request'
    if error.code != 400:
        return fallback
    try:
        data = json.loads(error.read(8193))
        code = data['error']['code']
        if code in ('context_length_exceeded', 'invalid_request_error',
                    'unsupported_parameter', 'unsupported_value',
                    'invalid_image', 'invalid_image_format', 'invalid_tool_calls',
                    'invalid_parameter', 'model_not_found'):
            return fallback + ' (' + code + ')'
    except (ValueError, KeyError, TypeError, OSError, RecursionError, http.client.HTTPException):
        pass
    return fallback

def open_ecnu(request, timeout):
    """Use direct TLS by default. Only opt into the managed Cloud proxy."""
    if request.type != 'https' or request.host != 'chat.ecnu.edu.cn':
        raise ValueError('Unexpected ChatECNU origin')
    mode = os.environ.get('FILM_ECNU_TRANSPORT', 'direct')
    if mode == 'codex-cloud':
        if os.environ.get('HTTPS_PROXY') != 'http://proxy:8080':
            raise ValueError('Managed Cloud proxy unavailable')
        # Explicit CONNECT to the fixed destination, independent of NO_PROXY.
        request.add_unredirected_header('Host', request.host)
        request.set_proxy('proxy:8080', 'http')
    elif mode != 'direct':
        raise ValueError('Unknown ChatECNU transport')
    opener = urllib.request.build_opener(NoForward(), urllib.request.ProxyHandler({}))
    return opener.open(request, timeout=timeout)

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
    def log_message(self,*args):pass
    def do_GET(self):
        if self.path!='/v1/models':return self.send_error(404)
        self.forward(None)
    def do_POST(self):
        if self.path not in self.server.remaining:return self.send_error(404)
        try:
            size=int(self.headers['Content-Length'])
            if not 0<size<30000000:raise ValueError
            body=self.rfile.read(size)
            d=json.loads(body)
            if not isinstance(d,dict) or d.get('n',1)!=1:raise ValueError
            if not allowed(self.server.profile,self.path,d.get('model')):
                return self.send_error(403,'Model not enabled in settings')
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
            stream=open_ecnu(request,timeout=240 if body else 8)
        except urllib.error.HTTPError as e:
            with e:
                return self.send_error(e.code if e.code>=400 else 502,rejection_reason(e))
        except Exception:return self.send_error(502)
        with stream:
            self.send_response(200)
            self.send_header('Content-Type',stream.headers.get('Content-Type','application/json'))
            self.send_header('Connection','close')
            self.end_headers()
            while block:=stream.read1(32768):self.wfile.write(block)
def serve(path,test):
    s=Gate(str(path),API)
    s.profile=pathlib.Path(path).parent.parent/'home/.dsh/profiles/web/cordis.patch.yml'
    s.test=test
    s.remaining={'/v1/chat/completions':240,'/v1/audio/speech':24,'/v1/images/generations':3}
    s.lock=threading.Lock()
    threading.Thread(target=s.serve_forever,daemon=True).start()
    return s
