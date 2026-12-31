"""ZhiYing private host. Inherited stdio owns lifetime. No daemon or fixed Web endpoint."""
from pathlib import Path
import hashlib,json,sys,time,signal,re,os,tempfile,subprocess,fcntl,uuid,shutil,select,threading,socket,socketserver
os.umask(0o077)
host=Path(__file__).resolve().parent
sys.path.insert(0,str(host))
import gateway
import film_archive
import storage
pkg=host.parent/'build'
home=Path.home()
base=home/'.local/share/zhiying-film'
test='--test' in sys.argv
state=base/('qa-library017' if test else 'user')
if test and '--fresh-docs' in sys.argv:
    if '--library' in sys.argv:raise ValueError('Documentation requires the isolated library')
    docs_state=tempfile.TemporaryDirectory(prefix='film-docs-')
    state=Path(docs_state.name)
library=state/'projects'
root='/home/film/mon5'
sand='/home/film'
def send(**data):print(json.dumps(data,separators=(',',':')),flush=True)
def detail(phase):send(phase=phase)
def prepare():
    index=json.loads((host/'archives.json').read_text())
    bundle={}
    for name in ['runtime','engine','plugins','montage']:
        expected=index[name]
        assert re.fullmatch('[a-f0-9]{64}',expected)
        src=pkg/(name+'.tgz')
        target=base/'runtime'/(name+'-'+expected[:16])
        target.parent.mkdir(parents=True,exist_ok=True)
        if not target.is_dir():
            detail(name)
            with tempfile.TemporaryDirectory(dir=target.parent,prefix='.setup-') as tmp:
                stage=Path(tmp)/'content';stage.mkdir()
                with src.open('rb') as stream, tempfile.TemporaryFile(dir=tmp) as f:
                    h=hashlib.sha256()
                    for block in iter(lambda:stream.read(2**20),b''):
                        h.update(block);f.write(block)
                    if h.hexdigest()!=expected:raise ValueError('package verification')
                    f.seek(0)
                    subprocess.run(['tar','--no-same-owner','-xzf','-','-C',str(stage)],stdin=f,check=True)
                if name=='engine':
                    # Use the virtual home inside bwrap, not the packager's absolute path.
                    py=stage/'.venv/bin/python'
                    if py.is_symlink():
                        py.unlink()
                        py.symlink_to(sand+'/.local/share/uv/python/cpython-3.11-linux-x86_64-gnu/bin/python3.11')
                stage.rename(target)
        bundle[name]=target
    return bundle
def setup(b):
    (b['engine']/'remotion-composer/node_modules/.cache').mkdir(exist_ok=True)
    d=state/'home/.dsh'
    for folder in [d/'storages',d/'profiles',d/'local-plugins',state/'projects',state/'cache/fontconfig',state/'cache/npm/_logs',state/'cache/npm/_npx',state/'gate',state/'bridge']:
        folder.mkdir(parents=True,exist_ok=True)
    web=d/'profiles/web'
    if not web.exists():
        with tempfile.TemporaryDirectory(dir=d/'profiles') as t:
            shutil.copytree(b['plugins']/'profiles/web',Path(t)/'web')
            (Path(t)/'web').rename(web)
    data=d/'storages/workspace.json'
    if not data.exists():
        w,e=str(uuid.uuid4()),str(uuid.uuid4())
        now=time.strftime('%Y-%m-%dT%H:%M:%S.000Z',time.gmtime())
        times=dict(createdAt=now,updatedAt=now)
        seed={'unit':{'name':'workspace','version':3},'global':dict(initialized=True,workspaceIds=[w],archivedSessionIds=[],pinnedSessionIds=[]),
         'tables':dict(workspaces={w:dict(title='Film',defaultEnvironmentId=e,sessionIds=[],**times)},
                       environments={e:dict(resources=[dict(kind='dir',path=root)],**times)})}
        tmp=data.with_suffix('.seed');tmp.write_text(json.dumps(seed));tmp.replace(data)
    (state/'film-library').mkdir(exist_ok=True)
    work=state/'studio'
    if not work.exists():
        with tempfile.TemporaryDirectory(dir=state) as t:
            fresh=Path(t)/'work'
            shutil.copytree(b['montage'],fresh,symlinks=True)
            for name in ['.venv','.local-setup','projects','remotion-composer/node_modules']: (fresh/name).mkdir(parents=True,exist_ok=True)
            (fresh/'.env').write_text('OPENAI_BASE_URL=http://127.0.0.1:18783/v1\nOPENAI_API_KEY=local-gateway\nTEXT_MODEL=ecnu-plus\nIMAGE_MODEL=ecnu-image\nTTS_MODEL=ecnu-tts\n')
            fresh.rename(work)
    film_archive.checked(work/'film-library').mkdir(exist_ok=True)

def command(b):
    eng=b['engine']
    args=['bwrap','--unshare-all','--die-with-parent','--new-session','--clearenv','--cap-drop','ALL','--ro-bind','/usr','/usr']
    if '--without-theme' in sys.argv:args+=['--setenv','FILM_DESIGN','0']
    if '--without-intro' in sys.argv:args+=['--setenv','FILM_INTRO','0']
    for x in ['bin','sbin','lib','lib64']:args+=['--symlink','usr/'+x,'/'+x]
    args+=['--proc','/proc','--dev','/dev','--tmpfs','/tmp','--tmpfs','/dev/shm','--tmpfs','/run','--dir','/etc']
    def mount(src,dst,write=False):
        args.extend(['--bind' if write else '--ro-bind',str(src),dst])
    for x in ['passwd','group','hosts','nsswitch.conf','fonts','ld.so.cache','localtime','os-release','ssl/certs']:mount('/etc/'+x,'/etc/'+x)
    for name,value in dict(PATH='/usr/local/bin:/usr/bin:/bin',HOME=sand,LANG='C.UTF-8',USER='film',SHELL='/bin/bash').items():args+=['--setenv',name,value]
    mount(state/'home',sand,True)
    mount(eng/'uv/python/cpython-3.11.18-linux-x86_64-gnu',sand+'/.local/share/uv/python/cpython-3.11-linux-x86_64-gnu')
    mount(eng/'mon5-tools',sand+'/.local/share/mon5-tools')
    mount(state/'studio',root,True)
    mount(eng/'.venv',root+'/.venv')
    mount(library,root+'/projects',True)
    mount(state/'film-library',root+'/film-library')
    mount(eng/'remotion-composer/node_modules',root+'/remotion-composer/node_modules')
    args+=['--tmpfs',root+'/remotion-composer/node_modules/.cache']
    for item in ['bin','lib','npm']:mount(eng/'.local-setup'/item,root+'/.local-setup/'+item)
    for item in ['env.sh','fonts.conf']:mount(host/item,root+'/.local-setup/'+item)
    mount(b['runtime']/'node',root+'/.local-setup/node')
    mount(state/'cache',root+'/.local-setup/cache',True)
    mount(eng/'.local-setup/cache/npm/_npx',root+'/.local-setup/cache/npm/_npx')
    mount(b['runtime'],'/opt/run')
    mount(b['plugins']/'local-plugins',sand+'/.dsh/local-plugins')
    mount(host,'/opt/zhiying')
    mount(host/'client.py','/opt/client.py')
    mount(state/'bridge','/run/bridge',True)
    mount(state/'gate','/run/mon5')
    return args+['--chdir',root,'--','/usr/bin/python3','-I','-B','/opt/zhiying/inside.py']
class Pipe(socketserver.BaseRequestHandler):
    def handle(self):
        with socket.socket(socket.AF_UNIX) as dest:
            dest.connect(str(state/'bridge/desktop.sock'))
            a,b=self.request,dest
            while True:
                for s in select.select([a,b],[],[],1800)[0]:
                    data=s.recv(65536)
                    if not data:return
                    (b if s is a else a).sendall(data)
class Front(socketserver.ThreadingTCPServer):
    daemon_threads=True
    request_queue_size=64
    def handle_error(self,*a):pass
def main():
    global library
    state.mkdir(parents=True,exist_ok=True)
    lock=(state/'lock').open('a')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    with (base/'cache.lock').open('a') as guard:
        fcntl.flock(guard,fcntl.LOCK_EX)
        b=prepare()
    if '--prepare' in sys.argv:detail('prepared');return
    setup(b)
    if '--library' in sys.argv:
        detail('library')
        library=storage.activate(state,sys.argv[sys.argv.index('--library')+1])
    for p in [state/'gate/ecnu.sock',state/'bridge/desktop.sock']:
        if p.is_socket():p.unlink()
    archive=film_archive.serve(state)
    api=gateway.serve(state/'gate/ecnu.sock',test)
    detail('host')
    with Front(('127.0.0.1',0),Pipe) as front:
        threading.Thread(target=front.serve_forever,daemon=True).start()
        child=subprocess.Popen(command(b),stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,start_new_session=True)
        def stop(*_):raise SystemExit(0)
        signal.signal(signal.SIGTERM,stop)
        try:
            buf=b'';ready=False
            while child.poll() is None:
                rd=select.select([child.stdout,sys.stdin],[],[],1)[0]
                if sys.stdin in rd:break
                if child.stdout in rd:
                    buf+=os.read(child.stdout.fileno(),32768)
                    while b'\n' in buf:
                        row,buf=buf.split(b'\n',1)
                        line=row.decode('utf-8','replace')
                        found=re.search(r'http://127\.0\.0\.1:30791/\?token=([a-zA-Z0-9_.~-]+)',line)
                        if found and not ready:
                            ready=True
                            send(port=front.server_address[1],engineRoot=root,launch=found.group(1),user=home.name)
                        elif re.match(r'^\[(?:film-[\w-]+|openmontage|zhiying)\]',line) and not re.search(r'token|secret|cookie|key|http',line,re.I):
                            send(module=line[:120])
                        elif not ready and not re.search('token|secret|cookie|key|http|authorization',line,re.I):
                            print(line[:220],file=sys.stderr,flush=True)
            if child.poll() is not None:raise RuntimeError('Host closed')
        finally:
            if child.poll() is None:
                child.terminate()
                try:child.wait(timeout=5)
                except subprocess.TimeoutExpired:child.kill();child.wait()
            front.shutdown();api.shutdown();archive.shutdown();archive.server_close()
if __name__=='__main__':
    try:main()
    except Exception as e:
        print('desktop-host:',type(e).__name__,str(e)[:128],file=sys.stderr,flush=True)
        sys.exit(1)
