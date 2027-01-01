"""Native Film broker. Archive publication and the campus API key stay host-side."""
import argparse
import http.client
import json
import os
from pathlib import Path
import queue
import re
import secrets
import signal
import subprocess
import sys
import tempfile
import threading
import time
import uuid

HOST = Path(__file__).resolve().parent
PRODUCT = HOST.parent
CACHE = PRODUCT/'cache/native'
sys.path[:0] = [str(HOST), str(PRODUCT/'tools')]
import film_archive
import gateway
from native_lock import exclusive
from prepare import sources
from campus import theme_files, intro_files, DESIGN, INTRO

WIN = os.name == 'nt'


def send(**fields):
    print(json.dumps(fields), flush=True)


def publish(path, payload):
    path.parent.mkdir(exist_ok=True, parents=True)
    if path.is_symlink() or path.resolve()!=path:
        raise ValueError('Unsafe runtime path')
    if path.exists() and path.read_bytes()==payload:
        return
    tmp = path.with_name('.'+uuid.uuid4().hex)
    with tmp.open('xb') as out:
        out.write(payload)
    tmp.replace(path)


def prepare(state, base, opt):
    studio = state/'studio'
    home = state/'home'
    dsh = home/'.dsh'
    plugins = state/'local-plugins'
    for p in (home,studio/'projects',state/'workspace',state/'tmp'):
        film_archive.checked(p)
        if not p.exists():
            p.mkdir(parents=True)
            if WIN:
                # Label only the four new, app-owned scratch/work directories.
                subprocess.run([str(Path(os.environ['SystemRoot'])/'System32/icacls.exe'),
                                str(p),'/setintegritylevel','(OI)(CI)L'],check=True,stdout=subprocess.DEVNULL)
    for p in (dsh,dsh/'storages',studio,studio/'film-library',plugins):
        film_archive.checked(p).mkdir(exist_ok=True,parents=True)
    # Stage our plugins only. The npm installation and the upstream checkout stay untouched.
    prefix = (base/'dsh/node_modules').as_uri()+'/'
    for src, name in sources():
        if name.startswith('profiles/'):
            continue
        data=src.read_bytes()
        if name.endswith('.js'):
            data=data.replace(b'/opt/run/node_modules/',prefix.encode())
        publish(state/name,data)
    for name,data in (theme_files() | intro_files()).items():
        publish(state/name,data)
    profile=dsh/'profiles/web'
    if not profile.exists():
        profile.parent.mkdir(exist_ok=True)
        with tempfile.TemporaryDirectory(dir=profile.parent) as scratch:
            seed=Path(scratch)/'web'
            for src,name in sources():
                if not name.startswith('profiles/'):
                    continue
                data=src.read_bytes()
                if src.name=='cordis.patch.yml':
                    def entry(match):
                        return 'name: '+json.dumps((plugins/match[1]).as_posix())
                    s=re.sub(r'name: /home/film/\.dsh/local-plugins/([^\r\n]+)',entry,data.decode())
                    data=s.encode()
                publish(seed/src.name,data)
            seed.rename(profile)
    # Preserve all profile edits on restart. The optional appearance list is per-launch.
    rows=[{'id':'zhiying-desktop','name':(HOST/'desktop.mjs').as_posix()}]
    if not opt.without_theme:
        rows.append({'id':'ecnu-design','name':(state/DESIGN/'host.js').as_posix()})
    if not opt.without_intro:
        rows.append({'id':'ecnu-intro','name':(state/INTRO/'lib/index.js').as_posix()})
    patch=[{'id':'session-title-llm','disabled':True},{'insert':rows}]
    publish(state/'desktop.yml',json.dumps(patch).encode())
    data=dsh/'storages/workspace.json'
    if not data.exists():
        w,e=str(uuid.uuid4()),str(uuid.uuid4())
        now=time.strftime('%Y-%m-%dT%H:%M:%S.000Z',time.gmtime())
        times=dict(createdAt=now,updatedAt=now)
        seed={'unit':{'name':'workspace','version':3},'global':dict(initialized=True,workspaceIds=[w],
              archivedSessionIds=[],pinnedSessionIds=[]),'tables':dict(
              workspaces={w:dict(title='Film',defaultEnvironmentId=e,sessionIds=[],**times)},
              environments={e:dict(resources=[dict(kind='dir',path=str(state/'workspace'))],**times)})}
        publish(data,json.dumps(seed).encode())
    for name in ('skills','pipeline_defs','AGENT_GUIDE.md'):
        original=base/'montage'/name
        for f in original.rglob('*') if original.is_dir() else [original]:
            if f.is_file():
                publish(studio/f.relative_to(base/'montage'),f.read_bytes())
    return profile/'cordis.patch.yml'


def launch(state, base, files, opt, secret, archive, port):
    home,studio=state/'home',state/'studio'
    tmp=state/'tmp'
    writable=[studio/'projects',home,state/'workspace']
    env={k:v for k,v in os.environ.items() if k.upper() in {
        'SYSTEMROOT','SYSTEMDRIVE','WINDIR','COMSPEC','PATHEXT','NUMBER_OF_PROCESSORS',
        'PROCESSOR_ARCHITECTURE','USERNAME','USER','LANG','LC_ALL','__CF_USER_TEXT_ENCODING'}}
    system=[str(Path(os.environ['SystemRoot'])/'System32')] if WIN else ['/usr/bin','/bin']
    env.update(HOME=home,USERPROFILE=home,APPDATA=home,LOCALAPPDATA=home,TEMP=tmp,TMP=tmp,TMPDIR=tmp,
        PATH=os.pathsep.join([str(files['node'].parent),str(files['python'].parent),
                             str(base/'hyper/node_modules/.bin'),*system]),
        DSH_HOME=home/'.dsh', DSH_TELEMETRY_MODE='DISABLED', FILM_NATIVE='1',
        FILM_HOST_DIR=HOST,FILM_DSH=base/'dsh',FILM_ENGINE_ROOT=studio,FILM_MONTAGE=base/'montage',
        FILM_PLUGINS=state/'local-plugins',FILM_TOOLS=base/'bin',FILM_PYTHON=files['python'],
        FILM_NODE=files['node'],FILM_HYPERFRAMES=files['hyperframes'],
        FILM_ARCHIVE_PORT=archive.server_address[1],FILM_ARCHIVE_SECRET=archive.token,
        OPENAI_BASE_URL='http://127.0.0.1:18783/v1',CHATECNU_API_KEY=secret,OPENAI_API_KEY=secret,
        HYPERFRAMES_BROWSER_PATH=files['chrome'],HYPERFRAMES_FFMPEG_PATH=files['ffmpeg'],
        HYPERFRAMES_FFPROBE_PATH=files['ffprobe'],HYPERFRAMES_TELEMETRY_DISABLED='1',
        HYPERFRAMES_NO_UPDATE_CHECK='1',HYPERFRAMES_NO_AUTO_INSTALL='1',
        HYPERFRAMES_NO_OPTIONAL_INSTALL='1',HYPERFRAMES_NO_CAPTURE_DOTENV='1',
        HYPERFRAMES_NO_ORPHAN_CLEANUP='1',HYPERFRAMES_NO_WARM_CHECK='1',
        REMOTION_DISABLE_TELEMETRY='1',DO_NOT_TRACK='1',npm_config_offline='true')
    if opt.smoke:
        env['FILM_NATIVE_SMOKE']='1'
        if sys.platform!='linux' or os.getenv('DISPLAY') or os.getenv('WAYLAND_DISPLAY') or os.getenv('FILM_BROWSER_PROBE')=='1':
            env['FILM_BROWSER_PROBE']='1'
    command=[files['node'],HOST/'native-entry.mjs',files['dsh'],'web','--patch',state/'desktop.yml',
             '--no-open','--host','127.0.0.1','--port',str(port)]
    if WIN:
        command=[sys.executable,'-IB','-X','utf8',HOST/'windows_worker.py',*command]
    elif sys.platform=='linux':
        command=[sys.executable,'-IB',HOST/'linux_worker.py',*writable,tmp,'--',*command]
    else:
        # Fail closed on hosts without the macOS seatbelt runner.
        allowed=' '.join('(subpath '+json.dumps(str(p),ensure_ascii=False)+')' for p in [*writable,tmp])
        policy='(version 1)(allow default)(deny file-write*)(allow file-write* (literal "/dev/null") '+allowed+')'
        command=['/usr/bin/sandbox-exec','-p',policy,*command]
    return subprocess.Popen(command, cwd=base/'dsh', env={k:str(v) for k,v in env.items()},
        stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
        start_new_session=not WIN,creationflags=subprocess.CREATE_NO_WINDOW if WIN else 0)


def smoke(port, token):
    client=http.client.HTTPConnection('127.0.0.1',port,timeout=15)
    client.request('GET','/?token='+token)
    response=client.getresponse()
    cookie=response.getheader('Set-Cookie','').split(';')[0]
    response.read()
    client.close()
    if not cookie.startswith('dsh-auth-'):raise RuntimeError('Missing session')
    client.request('GET','/zhiying/desktop-boot',headers={'Cookie':cookie,'X-Zhiying-Boot':'1'})
    response=client.getresponse()
    if response.status!=200 or not json.loads(response.read()):raise RuntimeError('Desktop handshake')
    client.close()
    send(module='[film-native] PASS DesktopBoot HTTP 200')


def supervise(child, state, opt, port):
    lines=queue.Queue()
    cancelled=object()
    def pump():
        for line in child.stdout:
            lines.put(line.decode('utf8','replace').strip())
        lines.put(None)
    def closed():
        sys.stdin.buffer.read(1)
        lines.put(cancelled)
    threading.Thread(target=pump,daemon=True).start()
    if not opt.smoke:threading.Thread(target=closed,daemon=True).start()
    ready=False
    required={'[film-studio] native right tab registered','[film-guard] per-composer controls enabled',
              '[film-command] /film registered','[film-engine] cloud voice',
              '[openmontage] tools registered: 11'}
    end=time.monotonic()+(480 if opt.smoke else 150)
    try:
        while True:
            if not ready and time.monotonic()>end:raise TimeoutError('DSH boot timeout')
            try:line=lines.get(timeout=1)
            except queue.Empty:
                if child.poll() is not None:break
                continue
            # Closing the waiting window is a normal stop; losing the worker
            # before it reports a port is still a startup error.
            if line is cancelled:return
            if line is None:break
            if opt.smoke:
                required={prefix for prefix in required if not line.startswith(prefix)}
            match=re.search(r'http://127\.0\.0\.1:(\d+)/\?token=([a-zA-Z0-9_.~-]+)',line)
            if match and not ready:
                if int(match[1])!=port:raise RuntimeError('DSH bound an unexpected port')
                if opt.smoke:
                    if required:raise RuntimeError('Missing Film registrations: '+', '.join(sorted(required)))
                    smoke(port,match[2])
                    return
                send(port=port,launch=match[2],engineRoot=str(state/'studio'))
                ready=True
            elif not re.search('token|secret|cookie|key|http|authorization',line,re.I):
                if re.match(r'^\[(?:film-[\w-]+|openmontage|zhiying)\]',line):send(module=line[:140])
                elif not ready and opt.test:print(line[:240],file=sys.stderr,flush=True)
        if not ready:raise RuntimeError('Native Host closed before handshake')
    finally:
        if child.poll() is None:
            if WIN:child.terminate()
            else:os.killpg(child.pid,signal.SIGTERM)
            try:child.wait(timeout=4)
            except subprocess.TimeoutExpired:
                if WIN:child.kill()
                else:os.killpg(child.pid,signal.SIGKILL)
                child.wait()


def run(state,opt):
    import socket
    receipt=json.loads((CACHE/(opt.target+'.json')).read_bytes())
    base=CACHE/receipt['base']
    files={key:base/name for key,name in receipt['paths'].items()}
    if base.resolve().parent!=CACHE or Path(sys.executable)!=files['python']:
        raise ValueError('Incorrect portable runtime')
    state.mkdir(parents=True,exist_ok=True,mode=0o700)
    with exclusive(state/'host.lock'):
        send(phase='plugins')
        profile=prepare(state,base,opt)
        secret=secrets.token_urlsafe(40)
        archive=film_archive.serve_native(state/'studio',secrets.token_urlsafe(40))
        try:
            from native_render import Renderer
            archive.renderer=Renderer(files)
            api=gateway.serve_native(profile,secret,opt.test)
            try:
                with socket.socket() as s:
                    s.bind(('127.0.0.1',0))
                    port=s.getsockname()[1]
                send(phase='host')
                supervise(launch(state,base,files,opt,secret,archive,port),state,opt,port)
            finally:
                api.shutdown()
                api.server_close()
        finally:
            archive.shutdown()
            archive.server_close()


if __name__=='__main__':
    os.umask(0o077)
    ap=argparse.ArgumentParser()
    ap.add_argument('--state',type=Path)
    ap.add_argument('--target',choices=['win32-x64','darwin-x64','darwin-arm64','linux-x64'],required=True)
    for x in ('smoke','test','fresh-docs','without-theme','without-intro'):
        ap.add_argument('--'+x,action='store_true')
    args=ap.parse_args()
    if args.smoke:
        if not args.test:ap.error('Smoke tests require a private test session')
        with tempfile.TemporaryDirectory(prefix='film-probe-',ignore_cleanup_errors=True) as tmp:
            run(Path(tmp).resolve(),args)
    elif args.state and args.state.is_absolute():
        if args.test and args.state.name.startswith('film-native-'):
            # Accept canonical temp aliases (8.3 on CI), never redirect the live library.
            canonical=args.state.resolve(strict=True)
            if args.state.is_symlink() or canonical.parent!=Path(tempfile.gettempdir()).resolve():
                raise ValueError('Invalid test directory')
            args.state=canonical
        run(film_archive.checked(args.state),args)
    else:ap.error('Native user data directory missing')
