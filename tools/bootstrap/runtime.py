"""Build the Linux payload in a clean native filesystem, never in an existing engine."""
from pathlib import Path
import os
import shutil
import subprocess
import zipfile

from download import fetch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]


def run(*args, **kwargs):
    subprocess.run(list(args), check=True, **kwargs)


def untar(src, dest, *members):
    dest.mkdir(parents=True, exist_ok=True)
    run('tar', '--no-same-owner', '-xzf', src, '-C', dest, '--strip-components=1', *members)


def install_js(dest, env, lock=None):
    if lock:
        dest.mkdir(parents=True, exist_ok=True)
        for name in ('package.json', 'package-lock.json'):
            shutil.copyfile(HERE / lock / name, dest / name)
    run('npm', 'ci', '--no-fund', '--no-audit', '--ignore-scripts', '--prefer-offline',
        '--registry=https://registry.npmjs.org', cwd=dest, env=env)


def link_python(python):
    if not python.is_symlink():
        raise RuntimeError('需要支持符号链接的 Linux 临时目录')
    # Host adapters relink only bin/python. Avoid python -> python3.11 -> python.
    interpreter = python.resolve(strict=True)
    python.unlink()
    python.symlink_to(interpreter)
    for alias in ('python3', 'python3.11'):
        link = python.with_name(alias)
        if link.is_symlink():
            link.unlink()
            link.symlink_to('python')


def build(work, cache, manifest):
    files = {name: fetch(cache / 'files' / name, *pin)
             for name, pin in manifest['downloads'].items()}
    om, dsh, share = work / 'montage', work / 'harness', work / 'share'
    setup = om / '.local-setup'
    bin_dir = setup / 'bin'
    composer = om / 'remotion-composer'
    home = work / 'home'
    home.mkdir()
    # Do not inherit the user's Python/npm config, API keys or shell startup files.
    env = {k: v for k, v in os.environ.items()
           if k.lower() in {'https_proxy', 'http_proxy', 'no_proxy'}}
    env.update(HOME=str(home), PATH=str(bin_dir) + ':/usr/local/bin:/usr/bin:/bin',
               LANG='C.UTF-8', XDG_DATA_HOME=str(share), npm_config_cache=str(cache / 'npm'),
               npm_config_update_notifier='false', PIP_CONFIG_FILE=os.devnull)
    print('  • CPython 3.11 + Python 依赖', flush=True)
    py = share / 'uv/python/cpython-3.11.18-linux-x86_64-gnu'
    untar(files['python.tgz'], py)
    om.mkdir()
    run(py / 'bin/python3.11', '-I', '-m', 'venv', '--symlinks', om / '.venv', env=env)
    python = om / '.venv/bin/python'
    link_python(python)
    pip = [python, '-I', '-m', 'pip', '--isolated', '--disable-pip-version-check']
    run(*pip, 'install', '--cache-dir', cache / 'pip', '--no-compile', '--quiet',
        '--only-binary=:all:', '--require-hashes', '-r', HERE / 'requirements.txt', env=env)
    run(*pip, 'check', env=env)
    run(python, '-I', '-B', '-c', 'import yaml, jsonschema, pymupdf', env=env)

    print('  • Node、DSH、HyperFrames、Remotion（首次安装可能需要几分钟）', flush=True)
    untar(files['node.tgz'], setup / 'node', 'package/bin/node', 'package/LICENSE', 'package/package.json')
    untar(files['npm.tgz'], setup / 'npm')
    untar(files['ffprobe.tgz'], bin_dir, 'package/ffprobe')
    for name, rel in [('node', '../node/bin/node'), ('npm', '../npm/bin/npm-cli.js'),
                      ('npx', '../npm/bin/npx-cli.js')]:
        (bin_dir / name).symlink_to(rel)
        (bin_dir / name).chmod(0o755)
    install_js(dsh, env, 'deps')
    install_js(setup / 'cache/npm/_npx/film', env, 'hyper')
    (bin_dir / 'hyperframes').symlink_to('../cache/npm/_npx/film/node_modules/.bin/hyperframes')
    prefix = 'OpenMontage-' + manifest['downloads']['source.tar.gz'][0].split('/')[-1]
    untar(files['source.tar.gz'], om, *(f'{prefix}/remotion-composer/{name}'
                                       for name in ('package.json', 'package-lock.json')))
    install_js(composer, env)

    print('  • FFmpeg / FFprobe、浏览器、中文字体和动态库', flush=True)
    with zipfile.ZipFile(files['ffmpeg.whl']) as wheel:
        binary, = [n for n in wheel.namelist() if n.startswith('imageio_ffmpeg/binaries/ffmpeg-')]
        with wheel.open(binary) as source, (bin_dir / 'ffmpeg').open('wb') as dest:
            shutil.copyfileobj(source, dest)
    for name in ('ffmpeg', 'ffprobe'):
        (bin_dir / name).chmod(0o755)
    for name in ('fonts', 'alsa', 'nspr', 'nss'):
        run('dpkg-deb', '-x', files[name + '.deb'], setup / 'lib')
    (share / 'mon5-tools').mkdir()
    run('dpkg-deb', '-x', files['unzip.deb'], share / 'mon5-tools/unzip-6.0-29ubuntu1')
    chrome = composer / 'node_modules/.remotion/chrome-headless-shell'
    with zipfile.ZipFile(files['chrome.zip']) as archive:
        archive.extractall(chrome / 'linux64')
    (chrome / 'VERSION').write_text('149.0.7790.0')
    executable = chrome / 'linux64/chrome-headless-shell-linux64/chrome-headless-shell'
    executable.chmod(0o755)
    (bin_dir / 'chrome').symlink_to(os.path.relpath(executable, bin_dir))
    env.update(LD_LIBRARY_PATH=str(setup / 'lib/usr/lib/x86_64-linux-gnu'),
               HYPERFRAMES_TELEMETRY_DISABLED='1', HYPERFRAMES_NO_UPDATE_CHECK='1',
               HYPERFRAMES_NO_AUTO_INSTALL='1', npm_config_offline='true')
    run('chrome', '--version', env=env)
    run('hyperframes', '--version', cwd=om, env=env)
    run('node', '-e', "require('node-pty');require('koffi')", cwd=dsh, env=env)

    print('  • 打包本地运行时', flush=True)
    output = work / 'output'
    output.mkdir()
    env.update(MONTAGE=str(om), DSH_RUNNER=str(dsh))
    run('bash', ROOT / 'tools/runtime.sh', '--source-archive', files['source.tar.gz'],
        output, cwd=ROOT, env=env)
    return output
