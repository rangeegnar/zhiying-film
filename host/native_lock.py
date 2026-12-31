"""Host-owned, nonblocking lock: release on process exit, no stale PID files."""
from contextlib import contextmanager
import os


@contextmanager
def exclusive(path):
    if path.is_symlink() or (path.exists() and path.resolve() != path):
        raise ValueError('Invalid lock path')
    with path.open('a+b') as handle:
        if os.name == 'nt':
            import msvcrt
            handle.seek(0)
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield
