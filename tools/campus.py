"""Assemble the public theme or opt in to a matching local legacy skin.

Only known theme files are read. No discovery of profiles, accounts or user data.
Private content never becomes a source file in the repository.
"""
from hashlib import sha256
from pathlib import Path
import json
import tarfile

SOURCE = Path(__file__).resolve().parents[1] / 'themes/ecnu'
DESIGN = 'local-plugins/dsh-ecnu-design/'
INTRO = 'local-plugins/dsh-ecnu-intro/'
# Fixed assets from the supported desktop skin. Do not import arbitrary code
# from an old installation, profile or archive.
SKIN = {
    'client.js': 'e59801012828b0a7d1c5e4ecf01de7062fa500fac54d37fb304584838f73f016',
    'LICENSE.txt': '9ff5bb567e1b92c801fc1069e5fbf992ff8efccacb9db94e5959a5b3ba9bb903',
    'SourceHanSerifCN-VF.ttf': '8e052cbcdbd0f03496c9ad05da7d57901549286d5efd30f3caf66a393f6c389b',
}
INTRO_FILES = {
    'lib/client.js': '3c9f26c5969b2d6915c63a57c7a2ed551ba04b682a057069207a2dee6e270323',
    'lib/index.js': '188388f60c999be54a9edda484ccdcad251b6a0c8996d521e570d87062fb9130',
    'package.json': '6ea6ee0cb4c095ddcff796576d2aeb8439b224aeabe33a50298e2c5a23828948',
    'cordis.patch.yml': 'ff7fd66faf964bd9f8189263f9bf5da9c8a6152081d22993f1e96a1c0e174bf4',
}


def public_client():
    def text(path):
        return path.read_text(encoding='utf-8')
    styles = [text(f) for group in ('styles', 'adapters')
              for f in sorted((SOURCE / group).glob('*.css'))]
    source = text(SOURCE / 'client.js')
    return (source.replace('/* PALETTE */', text(SOURCE / 'palette.js'))
            .replace('/* SHEET */ null', json.dumps('\n'.join(styles))).encode())


def checked(data, expected):
    if sha256(data).hexdigest() != expected:
        raise ValueError('Unsupported legacy theme. Use a clean public build.')
    return data


def theme_files(legacy=None):
    out = {DESIGN + n: (SOURCE / n).read_bytes()
           for n in ('package.json', 'host.js', 'cordis.patch.yml')}
    if legacy is None:
        out[DESIGN + 'client.js'] = public_client()
        return out

    legacy = Path(legacy).resolve(strict=True)
    for name, digest in SKIN.items():
        src = legacy / 'host/dsh-ecnu-design' / name
        if src.resolve() != src or not src.is_file() or src.stat().st_size > 32 * 1024**2:
            raise ValueError('Invalid local skin')
        out[DESIGN + name] = checked(src.read_bytes(), digest)
    path = legacy / 'build/plugins.tgz'
    if path.resolve() != path or not path.is_file() or path.stat().st_size > 16 * 1024**2:
        raise ValueError('Invalid legacy bundle')
    with tarfile.open(path, 'r:gz') as old:
        for name, digest in INTRO_FILES.items():
            info = old.getmember(INTRO + name)
            if not info.isfile() or info.size > 3 * 1024**2:
                raise ValueError('Invalid local intro')
            with old.extractfile(info) as stream:
                out[INTRO + name] = checked(stream.read(), digest)
    return out
