"""Native browser bridge. Don't nest Chrome's sandbox inside the DSH worker's.

The restricted process sends composition bytes, not host paths, commands or
environment variables. Only the pinned HyperFrames CLI can run here. Jobs use
a new private staging directory, never the source tree or the actual project.
"""
import filecmp
import json
import os
from pathlib import Path
import re
import socket
import subprocess
import tempfile
import threading

INPUT = {'.html','.css','.svg','.png','.jpg','.jpeg','.webp','.gif','.avif',
         '.mp3','.wav','.m4a','.aac','.mp4','.mov','.webm','.ogg',
         '.ttf','.woff','.woff2','.otf','.srt','.vtt'}
SNAP = re.compile(r'(?:frame-\d+-at-[0-9.]+s\.png|contact-sheet(?:-\d+)?\.jpg)')
MAX_BYTES = 2 * 1024**3
PREFIX = b'!film-render-v1\n'


def read_line(stream):
    line = stream.readline(16384)
    if not line.endswith(b'\n'):
        raise ValueError('incomplete render request')
    return json.loads(line)


def line(value):
    return json.dumps(value).encode('ascii') + b'\n'


def safe_name(name):
    if name=='gsap.min.js':return True
    if not isinstance(name, str) or len(name)>215 or Path(name).suffix.lower() not in INPUT:
        return False
    for part in name.split('/'):
        if (not re.fullmatch(r'[\w -][\w .()@+-]*', part) or part.endswith(('.', ' '))
                or part.casefold() in ('node_modules','__pycache__')
                or re.fullmatch(r'(?:con|prn|aux|nul|com\d|lpt\d)(?:\..*)?',part,re.I)):
            return False
    return True


def receive(stream, path, size):
    if type(size) is not int or not 0 < size <= MAX_BYTES:
        raise ValueError('invalid file size')
    with path.open('xb') as f:
        while size:
            block = stream.read(min(size,1024**2))
            if not block:raise ValueError('truncated render stream')
            f.write(block)
            size -= len(block)


def send(stream, path, name):
    if path.is_symlink() or not path.is_file() or path.resolve()!=path:
        raise ValueError('unexpected file')
    with path.open('rb') as f:
        remaining = os.fstat(f.fileno()).st_size
        stream.write(line([name, remaining]))
        while remaining:
            data = f.read(min(remaining,1024**2))
            if not data:raise ValueError('composition changed')
            stream.write(data)
            remaining -= len(data)


def options(action, times):
    if action == 'snapshot':
        if not isinstance(times,str) or not re.fullmatch(r'\d{1,4}(?:\.\d{1,3})?(?:,\d{1,4}(?:\.\d{1,3})?){0,23}',times):
            raise ValueError('invalid time list')
        return ['snapshot','.','--at',times,'--no-end','-o','../output']
    if action == 'render':
        return ['render','.','--fps','30','--quality','high','--output','../output/movie.mp4']
    if action == 'validate':
        return ['validate','.']
    raise ValueError('invalid render action')


def run_posix_render(cmd, *, timeout, **options):
    """Let HyperFrames cancel its work and release its slot on a deadline."""
    with subprocess.Popen(cmd, **options) as child:
        try:
            stdout,stderr=child.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            # subprocess.run goes straight to SIGKILL. Give only our CLI a
            # bounded chance to run its abort hooks, draining both pipes.
            try:
                child.terminate()
                child.communicate(timeout=1.5)
            except (subprocess.TimeoutExpired, OSError):
                child.kill()
            raise  # even a clean exit after cancellation is still a timeout
        except BaseException:
            child.kill()
            raise
    return subprocess.CompletedProcess(cmd,child.returncode,stdout,stderr)


class Renderer:
    def __init__(self, files):
        self.files=files
        self.lock=threading.Lock()

    def __call__(self, reader, writer):
        with self.lock, tempfile.TemporaryDirectory(prefix='film-browser-',ignore_cleanup_errors=True) as tmp:
            root=Path(tmp).resolve()
            src, out, home = root/'input',root/'output',root/'home'
            for folder in (src,out,home):folder.mkdir()
            req=read_line(reader)
            if not isinstance(req,dict):raise ValueError('invalid request')
            action=req.get('action')
            args=options(action,req.get('times'))
            budget=MAX_BYTES
            for _ in range(2049):
                entry=read_line(reader)
                if entry is None:break
                if not isinstance(entry,list) or len(entry)!=2:raise ValueError('invalid entry')
                name,size=entry
                if not safe_name(name) or type(size) is not int or size>budget:
                    raise ValueError('invalid asset')
                path=src/name
                path.parent.mkdir(exist_ok=True,parents=True)
                receive(reader,path,size)
                if name=='gsap.min.js':
                    vendors=self.files['hyperframes'].parents[1]/'dist/vendor/npm'
                    if not any(filecmp.cmp(path,p,shallow=False) for p in vendors.glob('gsap@*/dist/gsap.min.js')):
                        raise ValueError('unexpected GSAP build')
                budget-=size
            else:raise ValueError('too many assets')
            if not (src/'index.html').is_file():raise ValueError('missing entry point')
            files=self.files
            env={k:v for k,v in os.environ.items() if k.upper() in {
                 'SYSTEMROOT','WINDIR','SYSTEMDRIVE','COMSPEC','PATHEXT','NUMBER_OF_PROCESSORS',
                 'PROCESSOR_ARCHITECTURE','LANG','LC_ALL'}}
            system=[str(Path(os.environ['SystemRoot'])/'System32')] if os.name=='nt' else ['/usr/bin','/bin']
            env.update(HOME=home,USERPROFILE=home,APPDATA=home,LOCALAPPDATA=home,TEMP=home,TMP=home,TMPDIR=home,
                       PATH=os.pathsep.join([str(files['node'].parent),*system]),
                       HYPERFRAMES_BROWSER_PATH=files['chrome'],HYPERFRAMES_FFMPEG_PATH=files['ffmpeg'],
                       HYPERFRAMES_FFPROBE_PATH=files['ffprobe'],HYPERFRAMES_CHROME_SANDBOX='1',
                       HYPERFRAMES_TELEMETRY_DISABLED='1',HYPERFRAMES_NO_UPDATE_CHECK='1',
                       HYPERFRAMES_NO_AUTO_INSTALL='1',HYPERFRAMES_NO_OPTIONAL_INSTALL='1',
                       HYPERFRAMES_NO_CAPTURE_DOTENV='1',HYPERFRAMES_NO_ORPHAN_CLEANUP='1',
                       HYPERFRAMES_NO_WARM_CHECK='1',npm_config_offline='true',DO_NOT_TRACK='1')
            launch=run_posix_render if action=='render' and os.name=='posix' else subprocess.run
            try:
                proc=launch([files['node'],files['hyperframes'],*args],cwd=src,
                    env={k:str(v) for k,v in env.items()},stdin=subprocess.DEVNULL,
                    stdout=subprocess.PIPE,stderr=subprocess.PIPE,timeout=600 if action=='render' else 85,
                    creationflags=subprocess.CREATE_NO_WINDOW if os.name=='nt' else 0)
            except subprocess.TimeoutExpired:
                writer.write(line({'error':'HyperFrames timed out'}))
                return
            text=lambda data:data.decode('utf8','replace').replace(str(root),'[stage]')
            if action=='validate' and proc.returncode:
                # Keep both ends of the report before applying the bridge's
                # line limit; stderr alone may be just a deprecation warning.
                report,err=text(proc.stdout).strip(),text(proc.stderr).strip()
                if len(report)>630 and len(report)+len(err)>=950:
                    report=report[:420]+'\n…\n'+report[-207:]
                detail=(report+'\n'+err[-(949-len(report)):]).strip()
                writer.write(line(dict(error='validate failed: '+(detail or 'exit '+str(proc.returncode)))))
                return
            writer.write(line(dict(ok=proc.returncode==0,out=text(proc.stdout)[-950:],err=text(proc.stderr)[-950:])))
            if proc.returncode:return
            if action=='render':send(writer,out/'movie.mp4','movie.mp4')
            if action=='snapshot':
                for f in sorted(out.iterdir()):
                    if SNAP.fullmatch(f.name):send(writer,f,f.name)
            writer.write(line(None))


def request(cmd, folder, seconds):
    action=cmd[1]
    times=cmd[4] if action=='snapshot' else ''
    options(action,times)
    with socket.create_connection(('127.0.0.1',int(os.environ['FILM_ARCHIVE_PORT'])),timeout=10) as s:
        s.settimeout(seconds)
        with s.makefile('rwb') as stream:
            stream.write(os.environ['FILM_ARCHIVE_SECRET'].encode()+b'\n'+PREFIX)
            stream.write(line(dict(action=action,times=times)))
            for file in folder.rglob('*'):
                name=file.relative_to(folder).as_posix()
                if file.is_file() and not any(p.startswith('.') for p in name.split('/')) and file.stat().st_size:
                    if not safe_name(name):
                        raise ValueError('原生渲染目录仅支持静态素材，脚本请内联到 HTML：'+name)
                    send(stream,file,name)
            stream.write(line(None))
            stream.flush()
            reply=read_line(stream)
            if not reply.get('ok'):
                raise ValueError('HyperFrames: '+(reply.get('err') or reply.get('out') or reply.get('error','rejected')))
            while True:
                entry=read_line(stream)
                if entry is None:break
                name,size=entry
                if action=='snapshot' and SNAP.fullmatch(name):
                    receive(stream,Path(cmd[-1])/name,size)
                elif action=='render' and name=='movie.mp4':
                    receive(stream,Path(cmd[-1]),size)
                else:raise ValueError('unexpected renderer output')
            return reply['out'],reply['err']
