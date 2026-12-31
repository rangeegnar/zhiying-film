"""Docker Desktop adapter: UID-separated gateway; only the library is writable on the Mac."""
from pathlib import Path
import os, sys, subprocess, tempfile, shutil, hashlib, time, fcntl, select, signal, json, socketserver, socket, threading, re
HOST=Path('/opt/zhiying')
HOME=Path('/home/film')
ROOT=HOME/'mon5'
LIB=ROOT/'projects'
DATA=HOME/'.runtime'
TEST='--test' in sys.argv
UID=LIB.stat().st_uid or 1000
GID=LIB.stat().st_gid or 1000
USER=dict(user=UID,group=GID,extra_groups=[])
def send(**data):print(json.dumps(data),flush=True)
def provision():
    if (LIB/'.dsh-film-library').read_text().strip()!='DSH Film projects v1':raise ValueError('Project library unavailable')
    for d in [HOME,ROOT,DATA,HOME/'.dsh',HOME/'.local',Path('/run/mon5')]:
        d.mkdir(exist_ok=True)
        if d.is_symlink():raise ValueError('Unsafe mount')
        os.chown(d,UID,GID)
    # Only bundled input is unpacked; neither DSH nor OpenMontage sources are patched.
    index=json.loads((HOST/'archives.json').read_text())
    parts={}
    for name,h in index.items():
        dest=DATA/(name+'-'+h[:16])
        if not dest.exists():
            send(phase=name)
            archive=Path('/payload')/(name+'.tgz')
            with archive.open('rb') as f:
                if hashlib.file_digest(f,'sha256').hexdigest()!=h:raise ValueError(name)
            with tempfile.TemporaryDirectory(dir=DATA) as tmp:
                os.chown(tmp,UID,GID)
                tmp=Path(tmp)
                subprocess.run(['tar','--no-same-owner','-xzf',str(archive),'-C',str(tmp)],check=True,**USER)
                tmp.rename(dest)
        parts[name]=dest
    def link(src,dst):
        dst.parent.mkdir(parents=True,exist_ok=True)
        if dst.is_symlink() and dst.readlink()==src:return
        if dst.is_symlink():dst.unlink()
        dst.symlink_to(src)
    eng=parts['engine']
    py=eng/'uv/python/cpython-3.11.18-linux-x86_64-gnu/bin/python3.11'
    link(py,eng/'.venv/bin/python')
    link(parts['runtime'],Path('/opt/run'))
    link(eng/'mon5-tools',HOME/'.local/share/mon5-tools')
    link(parts['plugins']/'local-plugins',HOME/'.dsh/local-plugins')
    if not (HOME/'.dsh/profiles/web').exists():
        shutil.copytree(parts['plugins']/'profiles/web',HOME/'.dsh/profiles/web')
        subprocess.run(['chown','-R',str(UID)+':'+str(GID),str(HOME/'.dsh/profiles')],check=True)
    if not (ROOT/'.film-ready').exists():
        subprocess.run(['cp','-R',str(parts['montage'])+'/.',str(ROOT)],check=True,**USER)
        (ROOT/'.env').write_text('OPENAI_BASE_URL=http://127.0.0.1:18783/v1\nOPENAI_API_KEY=local-gateway\nTEXT_MODEL=ecnu-plus\nTTS_MODEL=ecnu-tts\n')
        (ROOT/'.film-ready').touch()
    link(eng/'.venv',ROOT/'.venv')
    link(eng/'remotion-composer/node_modules',ROOT/'remotion-composer/node_modules')
    for part in ('bin','lib','npm','cache'):
        link(eng/'.local-setup'/part,ROOT/'.local-setup'/part)
    for name in ('env.sh','fonts.conf'):link(HOST/name,ROOT/'.local-setup'/name)
    link(parts['runtime']/'node',ROOT/'.local-setup/node')
    link(parts['runtime']/'node',eng/'.local-setup/node')
    sys.path.insert(0,str(eng/'.venv/lib/python3.11/site-packages'))
    sys.path.insert(0,str(HOST))
    # Test-only checks of the packaged x86 toolchain, without submitting any requests.
    if TEST:
        subprocess.run(['bash','-ec','source ./.local-setup/env.sh; .venv/bin/python -I -B "$HOME/.dsh/local-plugins/dsh-openmontage/workflow.py" prepare <<< "{}" | grep -q animated-explainer; ffprobe -version >/dev/null; chrome --version; hyperframes --version'],cwd=ROOT,env=ENV,check=True,**USER)
class Forward(socketserver.BaseRequestHandler):
    def handle(self):
        with socket.create_connection(('127.0.0.1',30791)) as internal:
            a,b=self.request,internal
            while True:
                sockets=select.select([a,b],[],[],1800)[0]
                if not sockets:return
                for src in sockets:
                    data=src.recv(65536)
                    if not data:return
                    (b if src==a else a).sendall(data)
ENV=dict(PATH='/usr/local/bin:/usr/bin:/bin',HOME=str(HOME),USER='film',LANG='C.UTF-8',SHELL='/bin/bash',FILM_ENGINE_ROOT=str(ROOT))
if '--without-theme' in sys.argv:ENV['FILM_DESIGN']='0'
if '--without-intro' in sys.argv:ENV['FILM_INTRO']='0'
def main():
    key=json.loads(sys.stdin.readline(4096))
    lock=(HOME/'.film-lock').open('a')
    fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
    provision()
    import gateway, film_archive
    vault=ROOT/'film-library'
    # Docker may bind both volumes from the same filesystem (same st_dev).
    mounts={line.split()[4] for line in Path('/proc/self/mountinfo').read_text().splitlines()}
    if str(vault) not in mounts or vault.is_symlink() or vault.stat().st_uid!=0:
        raise ValueError('Missing root-owned Film archive volume')
    archive=film_archive.serve(ROOT,volume=True,address=film_archive.SOCKET)
    os.chown(film_archive.SOCKET,UID,GID)
    # Inspect the editable library only with the same privileges as the agent.
    subprocess.run([sys.executable,'-I','-B',str(HOST/'film_archive.py'),'--import-previous'],
                   cwd=ROOT,env=ENV,check=True,**USER)
    gateway.loadkey=lambda:key
    sock=Path('/run/mon5/ecnu.sock')
    api=gateway.serve(sock,TEST)
    api.profile=HOME/'.dsh/profiles/web/cordis.patch.yml'
    os.chown(sock,UID,GID)
    server=socketserver.ThreadingTCPServer(('0.0.0.0',30790),Forward)
    server.daemon_threads=True
    threading.Thread(target=server.serve_forever,daemon=True).start()
    child=subprocess.Popen(['/usr/local/bin/python3','-I','-B',str(HOST/'client.py'),'/bin/bash',str(HOST/'inside.sh')],cwd=ROOT,stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,env=ENV,start_new_session=True,**USER)
    try:
        data=b''
        while child.poll() is None:
            ready=select.select([sys.stdin,child.stdout],[],[],1)[0]
            if sys.stdin in ready:return
            if child.stdout in ready:
                data+=os.read(child.stdout.fileno(),65536)
                while b'\n' in data:
                    raw,data=data.split(b'\n',1)
                    token=re.search(rb'127\.0\.0\.1:30791/\?token=([A-Za-z0-9_.~-]+)',raw)
                    if token:send(port=30790,launch=token[1].decode(),user='film',engineRoot=str(ROOT))
                    elif TEST and not re.search(rb'token|cookie|authorization|secret|https?:|key',raw,re.I):
                        print(raw.decode(errors='replace')[:180],file=sys.stderr,flush=True)
        raise RuntimeError('Docker host closed')
    finally:
        if child.poll() is None:
            # The relay and its child share their own session. Signal as their uid,
            # without adding CAP_KILL to the container.
            subprocess.run([sys.executable,'-I','-c',
                'import os,sys,signal; os.killpg(int(sys.argv[1]),signal.SIGTERM)',str(child.pid)],**USER)
            child.wait(timeout=5)
        archive.shutdown();archive.server_close()
        api.shutdown()
        server.shutdown()
if __name__=='__main__':main()
