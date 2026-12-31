#!/bin/sh
# Installer payload starts after the marker; bash is not required.
set -eu
if [ "$(uname -sm)" != 'Linux x86_64' ];then echo '此安装包需要 Linux x86_64。' >&2;exit 1;fi
command -v python3 >/dev/null || { echo '需要 Python 3.11 或更新版本。' >&2;exit 1; }
exec python3 -IB - "$0" "$@" <<'INSTALL_PY'
import argparse,sys,pathlib,hashlib,zipfile,os,shutil,tempfile,subprocess,shlex
from pathlib import Path
if sys.version_info<(3,11):sys.exit("需要 Python 3.11+")
import json
parser=argparse.ArgumentParser()
parser.add_argument('--prefix',type=Path)
parser.add_argument('--projects',type=Path)
parser.add_argument('--no-shortcut',action='store_true')
params=parser.parse_args(sys.argv[2:])
def choose(title,default):
    if shutil.which('zenity') and (os.environ.get('DISPLAY') or os.environ.get('WAYLAND_DISPLAY')):
        r=subprocess.run(['zenity','--file-selection','--directory','--title='+title,'--filename='+str(default)+'/'],capture_output=True,text=True)
        if r.returncode:sys.exit('已取消')
        return Path(r.stdout.rstrip('\n'))
    with open('/dev/tty','r') as prompt, open('/dev/tty','w') as out:
        print(title+' ['+str(default)+']: ',end='',file=out,flush=True)
        return Path(prompt.readline().strip() or default)
def check(path):
    path=path.expanduser().absolute()
    if path==Path.home() or len(path.parts)<3 or path!=path.resolve() or any(c in str(path) for c in '\r\n'):
        sys.exit('请选择单独的绝对路径，不支持符号链接或根目录。')
    return path
print("DeepSeek Harness · Film 0.1.7 / Linux x64")
print("项目目录保存附件副本、脚本、分镜、素材与成片。首次启动会复制缺少的旧项目，保留原件。")
try:import yaml
except ImportError:sys.exit("缺少 python3-yaml。请先安装 python3-yaml 和 bubblewrap。")
if not shutil.which('bwrap'):sys.exit("请先安装 bubblewrap。")
root=check(params.prefix or choose('软件目录（将创建 DSH-Film-0.1.7）',Path.home()/'.local/opt'))
lib=check(params.projects or choose('项目资料目录（请选择空目录或已有资料库）',Path.home()/'Documents/DSH/Projects'))
dest=root/'DSH-Film-0.1.7'
if dest.is_relative_to(lib) or lib.is_relative_to(dest):sys.exit('软件和资料目录不能重叠')
if dest.exists():sys.exit('安装位置已有相同版本。请另选目录，不会覆盖已有文件。')
marker=lib/'.dsh-film-library'
signature='DSH Film projects v1'
if lib.exists() and any(lib.iterdir()) and (marker.is_symlink() or not marker.is_file() or marker.read_text().strip()!=signature):
    sys.exit('项目目录含其他文件，请选空目录或 DSH 项目资料库')
root.mkdir(parents=True,exist_ok=True)
lib.mkdir(parents=True,exist_ok=True)
with open(sys.argv[1],'rb') as source:
    while True:
        line=source.readline(4096)
        if line==b'__FILM_PAYLOAD__\n':break
        if not line or source.tell()>131072:sys.exit('文件已损坏')
    h=hashlib.sha256()
    for data in iter(lambda:source.read(2**20),b''):h.update(data)
    if h.hexdigest()!='PAYLOAD_HASH':sys.exit('安装包校验失败')
with tempfile.TemporaryDirectory(prefix='.film-',dir=root) as tmp:
    app=Path(tmp)/'app'
    with zipfile.ZipFile(sys.argv[1]) as archive:
        for item in archive.infolist():
            f=Path(archive.extract(item,app))
            f.chmod(0o755 if item.is_dir() or (item.external_attr>>16)&0o111 else 0o644)
    # Reuse the packaged runtime's NSS/ALSA libraries only on minimal desktops.
    import tarfile
    prefix='.local-setup/lib/usr/lib/x86_64-linux-gnu/'
    if b'not found' in subprocess.check_output(['ldd',str(app/'electron')]):
        libdir=app/'support-libs'
        libdir.mkdir()
        with tarfile.open(app/'resources/build/engine.tgz','r|gz') as tar:
            for info in tar:
                if not info.isfile() or not info.name.startswith(prefix):continue
                with (libdir/Path(info.name).name).open('xb') as dst:
                    shutil.copyfileobj(tar.extractfile(info),dst)
        (libdir/'libasound.so.2').symlink_to('libasound.so.2.0.0')
    launch=app/'DSH'
    launch.write_text('#!/bin/sh\nset -eu\napp=$(CDPATH= cd -- "$(dirname -- "$0")" && pwd)\nif [ -d "$app/support-libs" ];then export LD_LIBRARY_PATH="$app/support-libs";fi\nexec "$app/electron" "$@"\n')
    launch.chmod(0o755)
    (app/'resources/film-library.txt').write_text(str(lib))
    if not marker.exists():
        with marker.open('x') as m:m.write(signature)
    app.rename(dest)
if not params.no_shortcut:
    xdg=Path(os.environ.get('XDG_DATA_HOME',str(Path.home()/'.local/share')))/'applications'
    xdg.mkdir(parents=True,exist_ok=True)
    link=xdg/'dsh-film-local.desktop'
    exe=str(dest/'DSH').replace('\\','\\\\').replace('"','\\"').replace('%','%%').replace('\x60','\\\x60').replace('$','\\$')
    content='[Desktop Entry]\nType=Application\nName=DeepSeek Harness · Film\nExec="'+exe+'"\nIcon='+str(dest/'resources/build/frontend/icon-192.png')+'\nTerminal=false\nCategories=AudioVideo;Video;\n'
    with tempfile.NamedTemporaryFile(dir=xdg,mode='w',delete=False) as f:f.write(content)
    Path(f.name).replace(link)
print('安装成功。启动命令：',shlex.quote(str(dest/'DSH')))
print('项目资料：',lib)
INSTALL_PY
__FILM_PAYLOAD__
