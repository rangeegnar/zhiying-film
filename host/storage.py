"""The desktop owns the library mount. User workspaces never select host paths."""
from pathlib import Path
import hashlib, json, os, re, shutil, stat, tempfile, uuid

MARKER = '.dsh-film-library'
SIGNATURE = 'DSH Film projects v1'
PROJECT = re.compile(r'film-[0-9a-f]{12}\Z')

def select_library(raw):
    dest = Path(raw)
    if (not dest.is_absolute() or dest == Path.home() or len(dest.parts) < 3 or
        dest.resolve(strict=True) != dest or not dest.is_dir() or dest.is_symlink()):
        raise ValueError('项目位置不可用或含链接；请重新选择独立的资料目录')
    marker = dest / MARKER
    if marker.is_symlink() or not marker.is_file() or marker.read_text(encoding='utf-8-sig').strip()!=SIGNATURE:
        raise ValueError('未找到资料目录标记；请检查磁盘或重新选择项目目录')
    return dest

def _hash(path):
    obj=hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda:f.read(1<<20),b''):obj.update(chunk)
    return obj.hexdigest()

def duplicate(source, target):
    # No overwriting, no link traversal, publish each complete project by rename.
    if os.path.lexists(target):
        if target.is_symlink() or not target.is_dir():raise ValueError('项目名称冲突：'+target.name)
        return False
    if source.is_symlink() or not source.is_dir():raise ValueError('不导入项目链接：'+source.name)
    with tempfile.TemporaryDirectory(prefix='.film-import-',dir=target.parent) as t:
        tmp=Path(t)/'data'
        tmp.mkdir()
        for folder,dirs,files in os.walk(source,followlinks=False,onerror=lambda exc: (_ for _ in ()).throw(exc)):
            base=Path(folder)
            dst=tmp/base.relative_to(source)
            for name in dirs:
                if (base/name).is_symlink():raise ValueError('旧项目内有目录链接，原件仍保留')
                (dst/name).mkdir()
            for name in files:
                old=base/name
                if not stat.S_ISREG(old.lstat().st_mode):raise ValueError('旧项目内有特殊文件，原件仍保留')
                new=dst/name
                with old.open('rb') as src,new.open('xb') as out:shutil.copyfileobj(src,out,1<<20)
                if _hash(old)!=_hash(new):raise IOError('项目副本校验失败')
        if os.path.lexists(target):raise FileExistsError(target.name)
        tmp.rename(target)
    return True

def activate(state, raw):
    old=state/'projects'
    if not raw:return old
    dest=select_library(raw)
    pointer=state/'film-library.json'
    previous=None
    if pointer.exists():
        previous=Path(json.loads(pointer.read_text())['path'])
    if previous==dest:return dest
    sources=[old]
    if previous and previous!=old:
        sources.insert(0,select_library(previous))
    for src in sources:
        if not src.exists() or src==dest:continue
        if src.is_symlink() or src.is_relative_to(dest) or dest.is_relative_to(src):raise ValueError('项目路径不能嵌套')
        for item in sorted(src.iterdir()):
            if PROJECT.fullmatch(item.name):duplicate(item,dest/item.name)
    temp=state/('.library-'+uuid.uuid4().hex)
    with temp.open('x') as out:json.dump({'path':str(dest)},out)
    temp.replace(pointer)
    return dest
