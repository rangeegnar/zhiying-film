"""Portable native runtime. All third party payloads come from pinned upstreams."""
import argparse
import concurrent.futures
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tarfile
import tempfile
import time
import zipfile

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
COMMON = ROOT / 'tools/bootstrap'
CACHE = ROOT / 'cache/native'
DESKTOP = ROOT / 'cache/clone'
sys.path.insert(0, str(COMMON))
from download import fetch, digest, desktop

PINS = json.loads((COMMON/'manifest.json').read_bytes())
TARGETS = json.loads((HERE/'manifest.json').read_bytes())
TARGETS['linux-x64'] = {k:PINS['downloads'][k] for k in ('python.tgz','node.tgz','ffprobe.tgz','ffmpeg.whl','chrome.zip')}
WIN = sys.platform == 'win32'
MAC = sys.platform == 'darwin'


def run(*args, **kw):
    subprocess.run(list(args), check=True, **kw)


def extract_exe(archive, suffix, dest):
    with tarfile.open(archive) as tf:
        member, = [m for m in tf if m.isfile() and m.name.endswith('/'+suffix)]
        with tf.extractfile(member) as source, dest.open('wb') as output:
            shutil.copyfileobj(source, output)
    dest.chmod(0o755)


def unzip_browser(archive, dest):
    if MAC:
        run('/usr/bin/ditto', '-x', '-k', archive, dest)
    else:
        with zipfile.ZipFile(archive) as z:
            z.extractall(dest)
    browser, = dest.glob('chrome-headless-shell-*/chrome-headless-shell'+('.exe' if WIN else ''))
    browser.chmod(0o755)
    return browser


def desktop_executable(target, doctor):
    folder = DESKTOP / target
    if not MAC:
        desktop(DESKTOP, PINS, target, doctor)
        return folder / ('electron.exe' if WIN else 'electron')

    # Same installation marker as the macOS fallback. Do not read the whole
    # downloaded ZIP on every launch. --doctor still verifies its SHA-256.
    binary = 'Electron.app/Contents/MacOS/Electron'
    stamp = folder / '.sha256'
    expected = PINS['desktop'][target]
    if folder.is_symlink() or stamp.is_symlink():
        raise ValueError('Invalid Electron directory')
    if stamp.is_file() and stamp.read_text().strip() != expected:
        raise ValueError('Electron version mismatch; move the old directory aside')
    if doctor or not stamp.is_file():
        desktop(DESKTOP, PINS, target, doctor)
    if not folder.exists() and not doctor:
        package = DESKTOP / f"electron-v{PINS['electron']}-{target}.zip"
        with tempfile.TemporaryDirectory(dir=DESKTOP) as tmp:
            stage = Path(tmp) / 'desktop'
            run('/usr/bin/ditto', '-x', '-k', package, stage)
            if not (stage / binary).is_file():
                raise RuntimeError('Incomplete Electron archive')
            (stage / '.sha256').write_text(expected + '\n')
            stage.rename(folder)
    # Older native installs have no marker. Preserve their full archive check.
    if not (folder / binary).is_file():
        raise RuntimeError('Missing Electron')
    return folder / binary


def installation_files(target):
    shared = {k: PINS['downloads'][k] for k in ('source.tar.gz', 'npm.tgz')}
    own = {k: v for k, v in TARGETS[target].items() if k != 'python.tgz'}
    def get(item):
        name, pin = item
        file = (target+'-' if name in own else '') + name
        return name, fetch(CACHE/'downloads'/file, *pin)
    with concurrent.futures.ThreadPoolExecutor(4) as pool:
        shell = pool.submit(desktop_executable, target, False)
        files = dict(pool.map(get, (shared | own).items()))
        return shell.result(), files


def build(target, dest, files):
    tools = dest/'bin'
    tools.mkdir(exist_ok=True)
    ext = '.exe' if WIN else ''
    node = tools/('node'+ext)
    print('Preparing native Node, FFmpeg and Chrome...')
    extract_exe(files['node.tgz'], 'bin/node'+ext, node)
    extract_exe(files['ffprobe.tgz'], 'ffprobe'+ext, tools/('ffprobe'+ext))
    with zipfile.ZipFile(files['ffmpeg.whl']) as z:
        name, = [n for n in z.namelist() if n.startswith('imageio_ffmpeg/binaries/ffmpeg-')]
        ffmpeg = tools/('ffmpeg'+ext)
        with z.open(name) as r, ffmpeg.open('wb') as w:
            shutil.copyfileobj(r, w)
        ffmpeg.chmod(0o755)
    browser = unzip_browser(files['chrome.zip'], dest/'browser')
    with tarfile.open(files['npm.tgz']) as tf:
        tf.extractall(dest/'npm', filter='data')
    with tarfile.open(files['source.tar.gz']) as tf:
        prefix = 'OpenMontage-'+PINS['downloads']['source.tar.gz'][0].split('/')[-1]
        def strip_root(member, path):
            if member.name == prefix:
                return None
            if not member.name.startswith(prefix+'/') or not (member.isfile() or member.isdir()):
                raise ValueError('Unexpected OpenMontage source entry')
            return tarfile.data_filter(member.replace(name=member.name[len(prefix)+1:]), path)
        tf.extractall(dest/'montage', filter=strip_root)
    env = {k:v for k,v in os.environ.items() if k.upper() in {
        'SYSTEMROOT','WINDIR','SYSTEMDRIVE','TEMP','TMP','TMPDIR','COMSPEC','PATHEXT',
        'HTTP_PROXY','HTTPS_PROXY','NO_PROXY','LANG','LC_ALL'}}
    home = CACHE/'build-home'
    home.mkdir(exist_ok=True)
    system = [os.path.join(os.environ['SystemRoot'],'System32')] if WIN else ['/usr/bin','/bin']
    env.update(PATH=os.pathsep.join([str(tools), *system]), HOME=str(home), USERPROFILE=str(home),
               APPDATA=str(home), LOCALAPPDATA=str(home), npm_config_cache=str(CACHE/'npm'),
               npm_config_update_notifier='false', PIP_CONFIG_FILE=os.devnull)
    py = dest / ('env/Scripts/python.exe' if WIN else 'env/bin/python')
    npm = dest/'npm/package/bin/npm-cli.js'

    def install_python():
        run(sys.executable, '-I', '-m', 'venv', dest/'env', env=env)
        pip = [py, '-I', '-m', 'pip', '--disable-pip-version-check', '--isolated']
        requirements = (COMMON if target == 'linux-x64' else HERE) / 'requirements.txt'
        run(*pip, 'install', '--cache-dir', CACHE/'pip', '--only-binary=:all:', '--no-compile',
            '--require-hashes', '--find-links', CACHE/'wheels', '-q', '-r', requirements, env=env)
        run(*pip, 'check', env=env)

    def install_node(lock, path):
        if lock:
            path.mkdir(exist_ok=True)
            for f in ('package.json','package-lock.json'):
                shutil.copyfile(COMMON/lock/f, path/f)
        run(node, npm, 'ci', '--ignore-scripts', '--prefer-offline', '--no-audit', '--no-fund',
            '--registry=https://registry.npmjs.org', cwd=path, env=env)
    print('Installing pinned Python wheels, DSH, HyperFrames and Remotion...')
    # Independent destinations. Keep the existing limit of three installers.
    with concurrent.futures.ThreadPoolExecutor(3) as pool:
        jobs = [pool.submit(install_python),
                pool.submit(install_node, 'deps', dest/'dsh'),
                pool.submit(install_node, 'hyper', dest/'hyper'),
                pool.submit(install_node, None, dest/'montage/remotion-composer')]
        for job in jobs:
            job.result()
    hf = dest/'hyper/node_modules/hyperframes'
    cli = json.loads((hf/'package.json').read_bytes())['bin']
    cli = hf/(cli['hyperframes'] if isinstance(cli,dict) else cli)
    run(node, '-e', "require('node-pty');require('koffi')", cwd=dest/'dsh', env=env)
    run(py, '-I','-B','-c','import yaml,pymupdf,jsonschema', env=env)
    return {k:p.relative_to(dest).as_posix() for k,p in dict(
        node=node, python=py, chrome=browser, hyperframes=cli, ffmpeg=ffmpeg,
        ffprobe=tools/('ffprobe'+ext), dsh=dest/'dsh/node_modules/@deepseek-ai/dsh/lib/bin.js',
        frontend=dest/'dsh/node_modules/@deepseek-ai/dsh-web-frontend/dist/index.html').items()}


def fingerprint(target):
    import hashlib
    h = hashlib.sha256()
    if target=='linux-x64':
        h.update((COMMON/'requirements.txt').read_bytes())
    for path in [HERE/'manifest.json', HERE/'requirements.txt', COMMON/'manifest.json',
                 COMMON/'deps/package-lock.json', COMMON/'hyper/package-lock.json']:
        h.update(path.read_bytes())
    return h.hexdigest()[:16]


def fixture_files(folder):
    """Minimal offline attachments; never borrow files from the user's machine."""
    import base64
    (folder/'probe.png').write_bytes(base64.b64decode(
        'iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII='))
    with zipfile.ZipFile(folder/'probe.docx','x') as doc:
        doc.writestr('[Content_Types].xml','<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
                     '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
                     '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
        doc.writestr('_rels/.rels','<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
                     '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
        doc.writestr('word/document.xml','<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
                     '<w:body><w:p><w:r><w:t>Film QA</w:t></w:r></w:p></w:body></w:document>')


def publish_marker(path, data):
    # An interrupted write must not leave a half-readable ready.json on retry.
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as tmp:
        tmp.write(data)
    Path(tmp.name).replace(path)


def provision(target, doctor):
    stamp = CACHE/(target+'.json')
    base = CACHE/(target+'-'+fingerprint(target))
    receipt = base/'ready.json'
    if stamp.is_symlink() or receipt.is_symlink():
        raise ValueError('Invalid runtime marker')
    if receipt.is_file():
        exe = desktop_executable(target, doctor)
    else:
        if doctor:
            raise RuntimeError('No native runtime; run --setup')
        print('Preparing the desktop and native runtime in parallel...')
        exe, files = installation_files(target)
        # Private venv launchers contain absolute paths. Build in the final directory.
        base.mkdir(parents=True, exist_ok=True)
        (CACHE/'wheels').mkdir(exist_ok=True)
        if (base/'montage').exists():
            # Retain incomplete installs, never recursively erase a user-supplied path.
            import uuid
            base.rename(CACHE/('incomplete-'+uuid.uuid4().hex))
            base.mkdir()
        paths = build(target, base, files)
        record = dict(base=base.name, paths=paths, hashes={k:digest(base/p) for k,p in paths.items()})
        publish_marker(receipt, json.dumps(record).encode())
    data = receipt.read_bytes()
    record = json.loads(data)
    if record['base'] != base.name:
        raise ValueError('Invalid native manifest')
    for key, rel in record['paths'].items():
        f = base/rel
        if not f.is_file() or not f.resolve().is_relative_to(CACHE) or (doctor and digest(f)!=record['hashes'][key]):
            raise RuntimeError('Missing or modified native component: '+key)
    if stamp.is_file() and stamp.read_bytes() == data:
        return exe
    if doctor:
        raise RuntimeError('Run --setup again')
    publish_marker(stamp, data)
    return exe


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('target', choices=TARGETS)
    group = ap.add_mutually_exclusive_group()
    for option in ['setup','doctor','verify','smoke']:
        group.add_argument('--'+option, action='store_true')
    opt = ap.parse_args()
    if not opt.target.startswith(sys.platform+'-'):
        ap.error('Bootstrap target does not match OS')
    guard = CACHE/'install.lock'
    sys.path.insert(0,str(ROOT/'host'))
    from native_lock import exclusive
    started = time.monotonic()
    with exclusive(guard):
        exe = provision(opt.target, opt.doctor)
    print('Native Film ready:', opt.target, f'({time.monotonic() - started:.2f}s)', flush=True)
    if opt.doctor or opt.setup:
        return
    if opt.smoke:
        cfg=json.loads((CACHE/(opt.target+'.json')).read_bytes())
        run(CACHE/cfg['base']/cfg['paths']['python'], '-IB','-X','utf8',ROOT/'host/native.py',
            '--smoke', '--test', '--target', opt.target)
        return
    cmd = [exe,ROOT/'app','--film-native']
    if opt.verify:
        log = ROOT/'checks/ui.log'
        progress=ROOT/'checks/native-ui.log'
        offset=progress.stat().st_size if progress.exists() else 0
        before = log.stat().st_size if log.exists() else 0
        with tempfile.TemporaryDirectory(prefix='film-fixtures-') as fixture:
            fixture_files(Path(fixture))
            result=subprocess.run([*cmd,'--verify-zhiying','--disable-gpu'],cwd=ROOT,timeout=180,
                                  env=dict(os.environ,FILM_QA_FIXTURES=fixture))
        if progress.exists():
            print(progress.read_bytes()[offset:].decode('utf8','replace')[:2400])
        if log.exists():
            for line in log.read_bytes()[before:].decode('utf8','replace').splitlines():
                if line.startswith(('PASS ','FAILED ','SKIP ','METRIC ')):print(line[:160])
        result.check_returncode()
        if not log.exists() or not log.read_bytes()[before:].rstrip().endswith(b'PASS VERIFY'):
            raise RuntimeError('Desktop verification failed; see checks/ui.log')
        print('PASS VERIFY')
    else:
        subprocess.Popen(cmd,cwd=ROOT,stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,
                         stderr=subprocess.DEVNULL, start_new_session=not WIN)


if __name__ == '__main__':
    main()
