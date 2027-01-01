"""Content-checked downloads. No remote script execution or unverified mirror."""
from pathlib import Path
import hashlib
import os
import shutil
import subprocess
import tempfile
import zipfile


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def _resume(cmd, url):
    result = subprocess.run([*cmd, '-C', '-', '--write-out', '%{http_code}', url],
                            stdout=subprocess.PIPE)
    # curl: 33 = unsupported range, 36 = bad resume, 22 = any HTTP error
    # with -f. Only HTTP 416 rejects the range; keep progress on e.g. 503.
    if result.returncode in (33, 36) or (result.returncode == 22 and result.stdout == b'416'):
        return False
    result.check_returncode()
    return True


def fetch(path, url, expected, *, windows=False):
    if not url.startswith('https://'):
        raise ValueError('HTTPS required')
    if path.is_symlink():
        raise ValueError(f'Refusing linked cache file: {path}')
    if path.is_file() and digest(path) == expected:
        return path
    path.parent.mkdir(parents=True, exist_ok=True)
    print(f'  ↓ {path.name}', flush=True)
    # Keep partial transfers across interrupts. Never unpack a partial or
    # replace an existing cache entry before checking the complete digest.
    part = path.with_suffix(path.suffix + '.part')
    if part.is_symlink():
        raise ValueError(f'Refusing linked partial file: {part}')
    curl, out = 'curl', str(part)
    if os.name != 'nt' and windows and shutil.which('curl.exe') and shutil.which('wslpath'):
        curl = 'curl.exe'
        out = subprocess.check_output(['wslpath', '-w', str(part)], text=True).strip()
    cmd = [curl, '-q', '-fsSL', '--proto', '=https', '--proto-redir', '=https',
           '--connect-timeout', '25', '--max-time', '900', '--retry', '2', '-o', out]
    partial = part.is_file()
    verified = partial and digest(part) == expected
    if partial and not verified:
        verified = _resume(cmd, url) and digest(part) == expected
        if not verified:
            part.unlink(missing_ok=True)
    if not verified:
        subprocess.run([*cmd, url], check=True)
        if digest(part) != expected:
            part.unlink()
            raise ValueError(f'SHA-256 不匹配，停止安装：{path.name}')
    part.replace(path)
    return path


def desktop(cache, manifest, target, doctor=False):
    version = manifest['electron']
    name = f'electron-v{version}-{target}.zip'
    sha = manifest['desktop'][target]
    mac = target.startswith('darwin-')
    exe = 'electron.exe' if target == 'win32-x64' else 'electron'
    dest = cache / target
    stamp = dest / '.sha256'
    if not mac and dest.exists():
        if (dest.is_symlink() or not stamp.is_file() or stamp.read_text() != sha
                or not (dest / exe).is_file()):
            raise ValueError(f'请移走不完整或旧版 Electron 目录后重试：{dest}')
        if not doctor:
            return
    archive = cache / name
    if doctor:
        if not archive.is_file() or digest(archive) != sha or (not mac and not dest.is_dir()):
            raise ValueError('Electron 缺失或校验失败，请重新运行启动脚本')
        return
    url = f'https://github.com/electron/electron/releases/download/v{version}/{name}'
    fetch(archive, url, sha, windows=target == 'win32-x64')
    if mac:
        # ditto on the Mac must preserve framework links and file modes.
        (cache / 'mac-archive').write_text(name + '\n' + sha + '\n')
        return
    with tempfile.TemporaryDirectory(dir=cache) as tmp:
        stage = Path(tmp) / 'electron'
        with zipfile.ZipFile(archive) as source:
            for item in source.infolist():
                file = Path(source.extract(item, stage))
                if target == 'linux-x64' and not item.is_dir() and item.external_attr >> 16 & 0o111:
                    file.chmod(0o755)
        if not (stage / exe).is_file():
            raise ValueError('Electron archive is incomplete')
        (stage / '.sha256').write_text(sha)
        stage.rename(dest)
