"""Linux x86-64 worker option for desktops without user namespaces.
Apply a Landlock write allowlist, inherited by DSH and all its subprocesses.
"""
import ctypes as C
import os
import platform
import sys

def restrict(folders):
    if platform.machine() != 'x86_64':
        raise RuntimeError('Landlock runtime requires x86-64')
    libc = C.CDLL(None, use_errno=True)
    libc.syscall.restype = C.c_long

    def checked(result):
        if result < 0:
            code=C.get_errno()
            raise OSError(code,os.strerror(code))
        return result

    create,add,apply = 444,445,446  # Linux x86-64
    abi = checked(libc.syscall(create,None,0,1))
    if abi < 3:
        raise RuntimeError('Landlock ABI 3+ required (including TRUNCATE)')
    class PathBeneath(C.Structure):
        _pack_ = 1
        _fields_=[('allowed_access',C.c_uint64),('parent_fd',C.c_int32)]

    # WRITE_FILE, REMOVE_{DIR,FILE}, MAKE_*, REFER, TRUNCATE. No device nodes.
    write = 1 << 1
    managed = write | sum(1 << bit for bit in range(4,15))
    allowed = managed & ~((1<<6)|(1<<11))
    rights=C.c_uint64(managed)
    fd=checked(libc.syscall(create,C.byref(rights),C.sizeof(rights),0))
    try:
        for folder in [*folders,'/dev/null']:
            pathfd=os.open(folder,os.O_PATH|os.O_CLOEXEC|os.O_NOFOLLOW)
            try:
                rule=PathBeneath(write if folder=='/dev/null' else allowed,pathfd)
                checked(libc.syscall(add,fd,1,C.byref(rule),0))
            finally:
                os.close(pathfd)
        checked(libc.prctl(38,1,0,0,0))  # PR_SET_NO_NEW_PRIVS
        checked(libc.syscall(apply,fd,0))
    finally:
        os.close(fd)


if __name__=='__main__':
    boundary=sys.argv.index('--')
    restrict(sys.argv[1:boundary])
    os.execv(sys.argv[boundary+1],sys.argv[boundary+1:])
