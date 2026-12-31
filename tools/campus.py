"""Build the two independent DSH packages from checked-in inputs, without npm or a profile."""
import argparse
import base64
import gzip
from hashlib import sha256
import io
import json
from pathlib import Path
import tarfile

ROOT = Path(__file__).resolve().parents[1]
SOURCE = ROOT / 'themes/ecnu'
SPLASH = ROOT / 'themes/intro'
DESIGN = 'local-plugins/dsh-ecnu-design/'
INTRO = 'local-plugins/dsh-ecnu-intro/'
FONT = 'SourceHanSerifCN-VF.ttf'
# Exact non-code input allowlist shared with the release builder.
ASSETS = {
    'themes/ecnu/assets/mark.svg': 'ee711394c83447a1750f560429502c2876c5b81ccb048f7e632d82f737f97986',
    'themes/ecnu/assets/motto.svg': '2960057e4f278e38bcdf2e4ca0452eaccc852f6420088ab639af4da94250a60b',
    'themes/ecnu/assets/' + FONT: '8e052cbcdbd0f03496c9ad05da7d57901549286d5efd30f3caf66a393f6c389b',
    'themes/ecnu/assets/LICENSE.txt': '9ff5bb567e1b92c801fc1069e5fbf992ff8efccacb9db94e5959a5b3ba9bb903',
    'themes/intro/assets/rocket-lion.gif': '69038255c1ea1c2188e2faaebbec408c09b68bb4e15c644fd4fbae991bf2c1e1',
}
for folder in ('ecnu', 'intro'):
    ASSETS[f'themes/{folder}/assets/ecnu-red.svg'] = 'd1c96f6c53065a0fc410d5e5ef53708195ff2aa64ff30adde5922bf9bc3e1df8'
    ASSETS[f'themes/{folder}/assets/ecnu-white.svg'] = 'bd1a8ddd3c707f88770e18750e966e83887dbb5325e8a287db3f6e985b3092f0'


def read(path):
    if not path.is_file() or path.resolve() != path:
        raise ValueError(f'Invalid plugin input: {path}')
    data = path.read_bytes()
    key = path.relative_to(ROOT).as_posix()
    if key in ASSETS and sha256(data).hexdigest() != ASSETS[key]:
        raise ValueError(f'Unexpected asset: {key}')
    return data


def embed(root, name):
    kind = 'image/gif' if name.endswith('.gif') else 'image/svg+xml'
    return f'data:{kind};base64,' + base64.b64encode(read(root/'assets'/name)).decode()


def theme_files():
    def text(name):
        return read(SOURCE/name).decode().replace('\r\n', '\n')

    styles = [text(p) for group in ('styles', 'adapters')
              for p in sorted((SOURCE/group).glob('*.css'))]
    art = {n: embed(SOURCE, n) for n in ('mark.svg', 'ecnu-red.svg', 'ecnu-white.svg', 'motto.svg')}
    client = (text('client.js').replace('/* PALETTE */', text('palette.js'))
              .replace('/* RIVER */', text('river.js'))
              .replace('/* SHEET */ null', json.dumps('\n'.join(styles), ensure_ascii=False))
              .replace('/* ART */ null', json.dumps(art, separators=(',', ':'))))
    files = {DESIGN + n: read(SOURCE/n) for n in ('package.json', 'host.js', 'cordis.patch.yml', 'README.md')}
    files.update({DESIGN + n: read(SOURCE/'assets'/n) for n in (FONT, 'LICENSE.txt')})
    files[DESIGN + 'client.js'] = client.encode()
    return files


def intro_files():
    lines = [f'const {var} = "{embed(SPLASH, image)}"' for var, image in (
        ('ECNU_RED', 'ecnu-red.svg'), ('ECNU_MARK', 'ecnu-white.svg'), ('ROCKET_LION', 'rocket-lion.gif'))]
    lines.extend(read(SPLASH/'src'/name).decode() for name in ('scene.js', 'host.js'))
    client = '(() => {\n"use strict";\n' + '\n'.join(lines) + '\n})()\n'
    files = {INTRO + n: read(SPLASH/n) for n in ('package.json', 'lib/index.js', 'cordis.patch.yml', 'README.md')}
    files[INTRO + 'lib/client.js'] = client.encode()
    return files


def pack(name, output):
    prefix, builder = {'theme': (DESIGN, theme_files), 'intro': (INTRO, intro_files)}[name]
    files = builder()
    package = json.loads(files[prefix + 'package.json'])
    output.mkdir(parents=True, exist_ok=True)
    dest = output / (package['name'] + '-' + package['version'] + '.tgz')
    with dest.open('wb') as f, gzip.GzipFile(filename='', fileobj=f, mode='wb', mtime=0) as gz:
        with tarfile.open(fileobj=gz, mode='w') as archive:
            for path, data in sorted(files.items()):
                entry = tarfile.TarInfo('package/' + path.removeprefix(prefix))
                entry.size = len(data)
                archive.addfile(entry, io.BytesIO(data))
    return dest


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('plugin', choices=('theme', 'intro', 'both'), nargs='?', default='both')
    parser.add_argument('--output', type=Path, default=ROOT/'dist/addons')
    args = parser.parse_args()
    for plugin in (('theme', 'intro') if args.plugin == 'both' else (args.plugin,)):
        print(pack(plugin, args.output))