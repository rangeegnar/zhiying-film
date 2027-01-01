"""Assemble only tracked source + public Film plugins, without a desktop installation."""
import argparse
import gzip
import io
import json
from pathlib import Path
import re
import subprocess
import sys
import tarfile
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
from prepare import digest, sources
from campus import ASSETS, theme_files, intro_files

VERSION = r'v(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)\.(?:0|[1-9]\d*)'
SCREENSHOTS = {f'docs/screenshots/{name}.png' for name in ('clean','film','intro','startup')}


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT).decode().strip()


def require(condition, message):
    if not condition:
        raise SystemExit(message)


def release_notes(tag, commit):
    text = (ROOT/'CHANGELOG.md').read_text(encoding='utf-8')
    match = re.search(r'^## ' + re.escape(tag) + r'\s*$([\s\S]*?)(?=^## |\Z)', text, re.M)
    require(match and match[1].strip(), 'Add a non-empty CHANGELOG section for ' + tag)
    return (match[1].strip() + '\n\nSource commit: ' + commit +
            '\n\n仅含源码、公开插件与 SHA-256 清单。按 BUILDING.md 自行组装，不含第三方运行时或安装包。\n')


def files_at_head():
    records = git('ls-tree', '-rz', '--full-tree', 'HEAD').rstrip('\0').split('\0')
    files = set()
    for row in records:
        meta, name = row.split('\t', 1)
        path = Path(name)
        require(meta.split()[0] in ('100644','100755'), 'Link/submodule not permitted: ' + name)
        require(path.parts[0] in {'.github','app','docs','host','plugins','profiles','tests','themes','tools'}
                or name in {'.gitattributes','.gitignore','LICENSE','README.md','BUILDING.md','start.cmd','start.sh',
                            'AGENTS.md','CHANGELOG.md','CONTRIBUTING.md','THIRD_PARTY_NOTICES.md'},
                'Review new source path: ' + name)
        require(not (set(path.parts) & {'node_modules','fixtures','__pycache__','sessions','projects'})
                and not path.name.startswith('.env')
                and (name in ASSETS or name in SCREENSHOTS or name in ('app/startup.html','themes/intro/src/preview.html','start.cmd') or path.suffix.lower() in {
                    '.md','.py','.cjs','.js','.mjs','.sh','.command','.ps1','.cs',
                    '.json','.conf','.yml','.yaml','.css','.txt',''}),
                'Unexpected source file: ' + name)
        files.add(name)
    return files


def assemble(source, plugins, version):
    tracked = files_at_head()
    prefix = 'zhiying-film-' + version + '/'
    git('archive', '--format=zip', '--prefix='+prefix, '--output='+str(source), 'HEAD')
    with zipfile.ZipFile(source) as archive:
        entries = [f.filename for f in archive.infolist() if not f.is_dir()]
        require(sorted(entries) == sorted(prefix+n for n in tracked), 'Unexpected ZIP contents')
        for name in tracked:
            data = archive.read(prefix+name)
            if name in SCREENSHOTS:
                require(data.startswith(b'\x89PNG\r\n\x1a\n') and len(data) < 3_000_000,
                        'Expected README screenshot: ' + name)
            require((ROOT/name).read_bytes() == data, 'Working tree differs: ' + name)
            require(not re.search(rb'-----BEGIN (?:[A-Z]+ )?PRIVATE KEY|github_pat_[a-zA-Z0-9_]{20,}|'
                                  rb'gh[pousr]_[a-zA-Z0-9]{28,}|sk-[a-zA-Z0-9_-]{20,}', data),
                    'Possible private key: ' + name)

    # Only the reviewed add-on assets, never preferences or old installations.
    payload = {}
    for src, name in sources():
        require(src.relative_to(ROOT).as_posix() in tracked, 'Untracked plugin input')
        payload[name] = src.read_bytes()
    for path in (ROOT/'themes').rglob('*'):
        if path.relative_to(ROOT).as_posix() in {'themes/intro/lib/client.js', 'themes/intro/preview.html', 'themes/intro/ecnu.local.yml'}:
            continue
        require(not path.is_symlink() and (not path.is_file() or path.relative_to(ROOT).as_posix() in tracked),
                'Untracked or linked theme input')
    payload.update(theme_files())
    payload.update(intro_files())
    with plugins.open('xb') as raw, gzip.GzipFile(filename='', fileobj=raw, mode='wb', mtime=0) as gz:
        with tarfile.open(mode='w', fileobj=gz) as archive:
            for name, data in sorted(payload.items()):
                entry = tarfile.TarInfo(name)
                entry.size = len(data)
                archive.addfile(entry, io.BytesIO(data))
    with tarfile.open(plugins) as archive:
        require(sorted(archive.getnames()) == sorted(payload), 'Unexpected plugin contents')
        for entry in archive:
            require(entry.isfile() and archive.extractfile(entry).read() == payload[entry.name],
                    'Plugin entry mismatch')
    print('Verified:', len(tracked), 'source files and', len(payload), 'plugin entries')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--preview', action='store_true')
    mode.add_argument('--tag', help='existing annotated or lightweight tag on main')
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    version = json.loads((ROOT/'app/package.json').read_text(encoding='utf-8'))['version']
    tag = 'v' + version
    require(re.fullmatch(VERSION, tag), 'Expected a numeric desktop version')
    commit = git('rev-parse', 'HEAD')
    if args.tag is not None:
        require(args.tag == tag, 'Tag and app/package.json version differ')
        require(git('rev-parse', '--verify', 'refs/tags/'+tag+'^{commit}') == commit,
                'Tag does not match HEAD')
        subprocess.run(['git','merge-base','--is-ancestor',commit,'refs/remotes/origin/main'],
                       cwd=ROOT, check=True)
    notes = release_notes(tag, commit)
    out = args.output.resolve()
    require(not out.exists(), 'Use a new output directory')
    out.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=out.parent) as tmp:
        folder = Path(tmp)/'payload'
        folder.mkdir()
        source = folder/f'zhiying-film-{version}.zip'
        plugins = folder/f'film-plugins-{version}.tgz'
        assemble(source, plugins, version)
        sums = ''.join(digest(f)+'  '+f.name+'\n' for f in (source, plugins))
        (folder/'SHA256SUMS.txt').write_text(sums, encoding='ascii', newline='\n')
        (folder/'RELEASE_NOTES.md').write_text(notes, encoding='utf-8')
        folder.rename(out)
        print(sums, end='')


if __name__ == '__main__':
    main()
