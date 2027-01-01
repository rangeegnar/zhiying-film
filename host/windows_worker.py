"""Drop this worker's own Windows integrity level before starting DSH.
The parent broker keeps normal integrity. The job owns the entire child tree.
"""
import ctypes as C
from ctypes import wintypes as W
from pathlib import Path
import subprocess
import sys
import threading


def confine():
    kernel=C.WinDLL('kernel32',use_last_error=True)
    security=C.WinDLL('advapi32',use_last_error=True)

    def check(result):
        if not result:
            raise C.WinError(C.get_last_error())
        return result

    class Label(C.Structure):
        _fields_=[('Sid',W.LPVOID),('Attributes',W.DWORD)]

    class Limits(C.Structure):
        _fields_=[('times',C.c_longlong*2),('flags',W.DWORD),('min',C.c_size_t),
                  ('max',C.c_size_t),('active',W.DWORD),('affinity',C.c_size_t),
                  ('priority',W.DWORD),('schedule',W.DWORD),('io',C.c_ulonglong*6),
                  ('memory',C.c_size_t*4)]

    proc=W.HANDLE(-1)
    kernel.CreateJobObjectW.restype=W.HANDLE
    job=W.HANDLE(check(kernel.CreateJobObjectW(None,None)))
    limits=Limits(flags=0x2000)  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
    check(kernel.SetInformationJobObject(job,9,C.byref(limits),C.sizeof(limits)))
    check(kernel.AssignProcessToJobObject(job,proc))
    # Job handle is not inheritable. Leave it open for the worker's lifetime.
    token=W.HANDLE()
    check(security.OpenProcessToken(proc,0x0080|0x0008,C.byref(token)))
    sid=W.LPVOID()
    try:
        check(security.ConvertStringSidToSidW('S-1-16-4096',C.byref(sid)))
        label=Label(sid,0x20)
        length=C.sizeof(label)+check(security.GetLengthSid(sid))
        check(security.SetTokenInformation(token,25,C.byref(label),length))
    finally:
        kernel.CloseHandle(token)
        if sid:kernel.LocalFree(sid)


def warm_locales(root):
    # The first plugin inventory opens thousands of tiny JSON files on
    # the Host loop. Overlap first reads with boot; never parse or cache
    # plugin data here. The worker's cwd is the pinned DSH installation.
    packages = root/'node_modules/@deepseek-ai'
    try:
        if packages.resolve() != packages:
            return
        for locales in packages.glob('*/locale'):
            if locales.resolve() != locales:
                continue
            for item in locales.glob('*.json'):
                if not item.is_symlink() and item.is_file():
                    with item.open('rb') as stream:
                        stream.read(1024)
    except (OSError, RuntimeError):
        pass  # Best effort only: DSH still owns loading and diagnostics.


def run(command):
    confine()
    if command[:1] == ['--warm-locales']:
        command = command[1:]
        try:
            threading.Thread(target=warm_locales,args=(Path.cwd(),),daemon=True).start()
        except (OSError, RuntimeError):
            pass
    return subprocess.call(command,close_fds=False)


if __name__=='__main__':
    sys.exit(run(sys.argv[1:]))
