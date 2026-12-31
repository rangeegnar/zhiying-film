"""Common Linux/WSL/Docker provisioner. Never launch a model or migrate user data."""
from pathlib import Path
import argparse
import hashlib
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path[:0] = [str(HERE), str(ROOT / 'tools')]
import download
import prepare
import runtime

MANIFEST = json.loads((HERE / 'manifest.json').read_text())
BUILD = ROOT / 'build'
STATE = BUILD / '.clone.json'
INDEX = ROOT / 'host/archives.json'
DESKTOP = ROOT / 'cache/clone'
CACHE = Path.home() / '.cache/zhiying-bootstrap'
BUNDLES = ('runtime', 'engine', 'montage', 'plugins')


def fingerprint(files):
    h = hashlib.sha256()
    for path in sorted(files):
        h.update(path.relative_to(ROOT).as_posix().encode() + b'\0')
        h.update(download.digest(path).encode())
    return h.hexdigest()


def inputs():
    runtime_files = [HERE / name for name in ('manifest.json', 'requirements.txt', 'runtime.py')]
    runtime_files += list(HERE.glob('*/package*.json')) + [ROOT / 'tools/runtime.sh']
    plugin_files = [path for path, _ in prepare.sources()]
    plugin_files += [ROOT / 'tools' / name for name in ('prepare.py', 'campus.py')]
    plugin_files += [p for p in (ROOT / 'themes').rglob('*') if p.is_file()]
    return fingerprint(runtime_files), fingerprint(plugin_files)


def check_host(target):
    if platform.machine() != 'x86_64' or sys.version_info < (3, 11):
        raise ValueError('后端需要 Linux x86_64 和 Python 3.11+')
    for tool in ('bash', 'curl', 'tar', 'dpkg-deb', 'gzip'):
        if not shutil.which(tool):
            raise ValueError('缺少命令：' + tool)
    if not target.startswith('darwin-'):
        if os.getuid() == 0:
            raise ValueError('请使用普通用户运行，不能用 sudo 启动客户端')
        if target == 'win32-x64' and ('wsl2' not in platform.release().lower()
                                      or Path.home().parent != Path('/home')):
            raise ValueError('需要 WSL 2 Ubuntu 和 /home 下的普通用户')
        if not shutil.which('bwrap') or subprocess.call(
                ['bwrap', '--unshare-all', '--ro-bind', '/usr', '/usr',
                 '--symlink', 'usr/lib', '/lib', '--symlink', 'usr/lib64', '/lib64',
                 '--', '/usr/bin/true']):
            raise ValueError('bubblewrap 不能创建隔离环境，请检查用户及网络命名空间权限')
        if subprocess.call(['/usr/bin/python3', '-I', '-c', 'import yaml']):
            raise ValueError('请安装 python3-yaml')
    print(f'后端环境正常：{target} / Python {platform.python_version()}')


def existing():
    if BUILD.is_symlink() or INDEX.is_symlink() or STATE.is_symlink():
        raise ValueError('不接管链接的构建目录或清单')
    if STATE.is_file():
        return json.loads(STATE.read_text())
    if INDEX.exists() or (BUILD.exists() and any(BUILD.iterdir())):
        raise ValueError('已存在手工构建。请使用全新克隆，或先备份并移走 build 和 host/archives.json')
    return {}


def verify(full=False):
    if not (BUILD / 'frontend/index.html').is_file() or not INDEX.is_file():
        raise ValueError('缺少前端或归档清单')
    hashes = json.loads(INDEX.read_text())
    for name in BUNDLES:
        src = BUILD / (name + '.tgz')
        if not src.is_file() or not src.stat().st_size or (full and download.digest(src) != hashes[name]):
            raise ValueError(f'运行时缺失或已损坏：{name}，请备份并移走 build 和 host/archives.json 后重试')
    return hashes


def write_state(data):
    tmp = STATE.with_suffix('.new')
    tmp.write_text(json.dumps(data, indent=2) + '\n')
    tmp.replace(STATE)


def provision(state, engine, plugins, doctor):
    if not state:
        if doctor:
            raise ValueError('尚未初始化，请先运行启动脚本或 --setup')
        if min(shutil.disk_usage(CACHE).free, shutil.disk_usage(ROOT).free) < 4 * 2**30:
            raise ValueError('空间不足。请为首次安装和启动预留至少 15 GB')
        print('首次准备运行时，后续启动复用缓存…')
        with tempfile.TemporaryDirectory(dir=CACHE) as tmp:
            output = runtime.build(Path(tmp), CACHE, MANIFEST)
            # Publish only completed payloads; a failed download cannot leave a
            # half-built desktop in the checkout, even across filesystems.
            with tempfile.TemporaryDirectory(dir=DESKTOP) as publish:
                stage = Path(publish) / 'build'
                stage.mkdir()
                for name in ('frontend', 'runtime.tgz', 'engine.tgz', 'montage.tgz'):
                    shutil.move(str(output / name), stage / name)
                state = {'engine': engine}
                (stage / STATE.name).write_text(json.dumps(state))
                if BUILD.exists():
                    BUILD.rmdir()  # only an empty directory
                stage.rename(BUILD)
    if state.get('engine') != engine:
        raise ValueError('运行时版本已更新。请备份并移走 build 和 host/archives.json 后重试')
    if state.get('plugins') != plugins:
        if doctor:
            raise ValueError('插件需要更新，请重新运行启动脚本')
        print('装配 Film 插件、华东师大主题和花狮开场…')
        if 'hashes' in state:
            if verify(full=True) != state['hashes']:
                raise ValueError('拒绝覆盖手工修改的构建')
        runtime.run(sys.executable, '-IB', ROOT / 'tools/prepare.py', cwd=ROOT)
        state.update(plugins=plugins, hashes=verify())
        write_state(state)
    if verify(full=doctor) != state.get('hashes'):
        raise ValueError('本地清单与缓存不一致，请使用干净的克隆')


def main():
    import fcntl
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('target', choices=MANIFEST['desktop'])
    parser.add_argument('--doctor', action='store_true')
    args = parser.parse_args()
    os.umask(0o077)
    started = time.monotonic()
    check_host(args.target)
    if not args.doctor:
        DESKTOP.mkdir(parents=True, exist_ok=True)
        CACHE.mkdir(parents=True, exist_ok=True)
    # Shared native cache: serialize initializers from different checkouts.
    guard = None
    if not args.doctor:
        guard = (CACHE / 'setup.lock').open('a')
        fcntl.flock(guard, fcntl.LOCK_EX | fcntl.LOCK_NB)
    try:
        state = existing()
        download.desktop(DESKTOP, MANIFEST, args.target, args.doctor)
        provision(state, *inputs(), args.doctor)
    finally:
        if guard:
            guard.close()
    print(f'{"检查通过" if args.doctor else "桌面环境就绪"} · {time.monotonic()-started:.1f}s')


if __name__ == '__main__':
    try:
        main()
    except BlockingIOError:
        sys.exit('另一份安装正在运行，请稍后重试')
    except (OSError, ValueError, RuntimeError, KeyError, subprocess.CalledProcessError) as e:
        sys.exit(f'Film: {e}')
