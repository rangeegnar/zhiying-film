"""Host-owned append-only Film library. No path on the host comes from the caller."""
from hashlib import sha256
import hashlib
import hmac
import json
import os
from pathlib import Path
import re
import shutil
import socket
import socketserver
import stat
import tempfile
import threading
import time

SOCKET = '/run/mon5/film.sock'
LIMIT = 2 * 1024**3
RESERVE = 512 * 1024**2
PROJECT = re.compile(r'[a-z0-9][a-z0-9-]{0,63}')
NAME = re.compile(r'(rough|cut)-v([1-9][0-9]*)\.mp4')
CHUNK = 1024 * 1024


def checked(path):
    if path.is_symlink() or path.resolve() != path:
        raise ValueError('unsafe storage path')
    return path


def check_container(stream, size):
    """Verify closed top-level MP4 boxes. Full decoding stays inside the sandbox."""
    offset = 0
    boxes = set()
    for _ in range(4096):
        if offset == size:
            break
        stream.seek(offset)
        data = stream.read(16)
        n = int.from_bytes(data[:4], 'big')
        kind = data[4:8]
        if n == 1:
            n = int.from_bytes(data[8:16], 'big')
            if n < 16:
                raise ValueError('invalid extended box')
        if not n and kind == b'mdat':
            n = size - offset
        if n < 8 or offset + n > size or (not offset and kind != b'ftyp'):
            raise ValueError('invalid MP4 box')
        if n > 8:
            boxes.add(kind)
        offset += n
    if offset != size or not {b'ftyp', b'moov', b'mdat'} <= boxes:
        raise ValueError('incomplete MP4')


class Library:
    def __init__(self, state, *, volume=False):
        self.root = checked(state / 'film-library')
        # On Docker Desktop the archive is a separate Linux volume. Keep
        # incoming bytes on that filesystem for atomic hardlink publication.
        self.volume = volume
        self.private = checked(self.root / '.incoming' if volume else state / 'film-incoming')
        for d in (self.root, self.private):
            d.mkdir(mode=0o700, exist_ok=True)
        if volume:
            self.root.chmod(0o755)
            self.private.chmod(0o700)
        self.lock = threading.Lock()

    def receive(self, stream):
        header = stream.readline(192).decode('ascii').split()
        if len(header) != 4:
            raise ValueError('bad header')
        project, kind, length, expected = header
        if not PROJECT.fullmatch(project) or kind not in ('rough', 'cut'):
            raise ValueError('invalid project or version')
        size = int(length)
        if not 100 < size <= LIMIT or not re.fullmatch('[a-f0-9]{64}', expected):
            raise ValueError('invalid size or digest')
        with self.lock:
            if shutil.disk_usage(self.private).free < size + RESERVE:
                raise ValueError('insufficient space')
            dest = checked(self.root / project)
            dest.mkdir(mode=0o700, exist_ok=True)
            if self.volume:
                dest.chmod(0o755)
            # No partial video is visible on the read-only mount. The host creates
            # the inode; a writer cannot retain an editable hardlink or descriptor.
            with tempfile.TemporaryDirectory(dir=self.private) as tmp, (Path(tmp)/'incoming').open('x+b') as f:
                h = sha256()
                remaining = size
                deadline = time.monotonic() + 90
                while remaining:
                    data = stream.read(min(CHUNK, remaining))
                    if not data or time.monotonic() > deadline:
                        raise ValueError('interrupted transfer')
                    f.write(data)
                    h.update(data)
                    remaining -= len(data)
                if h.hexdigest() != expected:
                    raise ValueError('changed in transit')
                f.flush()
                check_container(f, size)
                seq = 0
                for item in dest.iterdir():
                    match = NAME.fullmatch(item.name)
                    if not match:
                        continue
                    seq = max(seq, int(match[2]))
                    if checked(item).is_file() and item.stat().st_size == size:
                        with item.open('rb') as old:
                            if hashlib.file_digest(old, 'sha256').hexdigest() == expected:
                                return dict(name=item.name, reused=True)
                name = f'{kind}-v{seq+1}.mp4'
                if self.volume:
                    os.fchmod(f.fileno(), 0o444)
                os.fsync(f.fileno())
                if os.name=='nt':
                    f.close()
                os.link(f.name, dest / name)  # atomic, fails on collision
                if os.name!='nt':
                    fd = os.open(dest, os.O_DIRECTORY)
                    try:
                        os.fsync(fd)
                    finally:
                        os.close(fd)
                return dict(name=name, reused=False)


class Receive(socketserver.StreamRequestHandler):
    def handle(self):
        self.connection.settimeout(10)
        try:
            token = getattr(self.server, 'token', None)
            if token and not hmac.compare_digest(self.rfile.readline(96), token.encode()+b'\n'):
                raise ValueError('invalid sender')
            renderer = getattr(self.server, 'renderer', None)
            if token and renderer and self.rfile.peek(1).startswith(b'!'):
                from native_render import PREFIX
                if self.rfile.readline(64) != PREFIX:
                    raise ValueError('invalid render protocol')
                self.connection.settimeout(95)
                return renderer(self.rfile, self.wfile)
            data = self.server.library.receive(self.rfile)
        except (ValueError, OSError):
            data = dict(error='archive rejected')
        self.wfile.write(json.dumps(data).encode() + b'\n')


class Local(getattr(socketserver, 'UnixStreamServer', socketserver.TCPServer)):
    def handle_error(self, *_):
        pass


def serve_native(state, token):
    if not token: raise ValueError('Archive requires a session secret')
    server = socketserver.ThreadingTCPServer(('127.0.0.1', 0), Receive)
    server.daemon_threads = True
    server.token = token
    server.library = Library(state)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def serve(state, *, volume=False, address=None):
    path = Path(address) if address else state / 'gate/film.sock'
    if path.is_socket():
        path.unlink()
    library = Library(state, volume=volume)
    server = Local(str(path), Receive)
    server.library = library
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


def submit(path, project, kind, expected=None, *, address=SOCKET):
    """Sandbox client. The socket accepts a byte stream, never a file operation."""
    if not PROJECT.fullmatch(project) or kind not in ('rough', 'cut'):
        raise ValueError('无效成片参数')
    flags = os.O_RDONLY | getattr(os,'O_NOFOLLOW',0) | getattr(os,'O_NONBLOCK',0) | getattr(os,'O_BINARY',0)
    with os.fdopen(os.open(checked(path), flags), 'rb') as f:
        st = os.fstat(f.fileno())
        if not stat.S_ISREG(st.st_mode) or not 100 < st.st_size <= LIMIT:
            raise ValueError('视频文件类型或大小不支持')
        if not expected:
            expected = hashlib.file_digest(f, 'sha256').hexdigest()
            f.seek(0)
        port = os.getenv('FILM_ARCHIVE_PORT') if address==SOCKET else None
        with socket.socket(socket.AF_INET if port else socket.AF_UNIX) as client:
            client.settimeout(95)
            if port:
                client.connect(('127.0.0.1',int(port)))
                client.sendall(os.environ['FILM_ARCHIVE_SECRET'].encode()+b'\n')
            else:
                client.connect(str(address))
            client.sendall(f'{project} {kind} {st.st_size} {expected}\n'.encode('ascii'))
            client.sendfile(f, count=st.st_size)
            client.shutdown(socket.SHUT_WR)
            with client.makefile('rb') as resp:
                result = json.loads(resp.readline(256))
    match = NAME.fullmatch(result.get('name', ''))
    if not match:
        raise ValueError('归档被拒绝，请检查空间和视频完整性')
    return dict(name=result['name'], version=int(match[2]), rough=match[1] == 'rough',
                reused=result['reused'], sha256=expected)


def import_previous(workspace, *, address=SOCKET):
    """Run inside the sandbox, before tools start. Never delete or relink a legacy file."""
    projects = checked(workspace / 'projects')
    count = failed = 0
    for project in sorted(projects.iterdir()):
        if not PROJECT.fullmatch(project.name) or project.is_symlink() or not project.is_dir():
            continue
        marker = project / '.dsh-openmontage'
        folder = project / 'renders'
        if marker.is_symlink() or not marker.is_file() or folder.is_symlink() or not folder.is_dir():
            continue
        try:
            files = [f for f in folder.glob('*.mp4') if not f.is_symlink() and f.is_file()
                     and not re.match(r'(?:draft-|partial[_.-]|temp[_.-]|tmp[_.-]|video-only\.)', f.name)]
            files.sort(key=lambda f: (f.stat().st_mtime_ns, f.name))
        except OSError:
            failed += 1
            continue
        for f in files:
            try:
                result = submit(f, project.name, 'cut', address=address)
                count += int(not result['reused'])
            except (ValueError, OSError):
                failed += 1
    return count, failed


if __name__ == '__main__':
    import sys
    if sys.argv[1:] != ['--import-previous']:
        raise SystemExit('expected --import-previous')
    copied, failed = import_previous(Path.cwd())
    if copied or failed:
        print(f'[film-library] protected={copied} pending={failed}', file=sys.stderr)
