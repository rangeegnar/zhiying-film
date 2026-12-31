"""Bundle only the reviewed plugin sources and the clean profile. Run from WSL."""
import argparse
import io
import sys
import hashlib
import json
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build"
sys.path.insert(0, str(ROOT / 'tools'))
from campus import theme_files
PLUGINS = {
    "dsh-film-guard": "index.js client.js",
    "dsh-openmontage": "index.js client.js workflow.py stagekit.py film_artifacts.py film_assemble.py film_draft.py film_refine.py",
    "film-v1.2/dsh-film-engine": "index.js cloud.js timing.js approval.js approval.py",
    "film-v1.3/dsh-film-command": "index.js client.js providers.js saved.js",
    "film-v1.3/dsh-film-studio": "index.js client.js",
}


def sources():
    for name in ("package.json", "cordis.yml", "cordis.patch.yml", "pnpm-workspace.yaml"):
        yield ROOT / "profiles/web" / name, "profiles/web/" + name
    for folder, names in PLUGINS.items():
        for name in ["package.json", *names.split()]:
            yield ROOT / "plugins" / folder / name, f"local-plugins/{folder}/{name}"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--legacy-campus', type=Path, metavar='RESOURCES',
                        help='personal builds only: reuse verified 1.1.2 campus artwork and intro')
    args = parser.parse_args()
    theme = theme_files(args.legacy_campus)
    if args.legacy_campus:
        print('LOCAL ONLY: legacy artwork included; do not distribute this build.')
    BUILD.mkdir(exist_ok=True)
    tmp = BUILD / "plugins.tmp"
    with tarfile.open(tmp, "w:gz") as archive:
        for src, name in sources():
            if not src.is_file() or src.resolve() != src:
                raise ValueError(f"Not an ordinary source file: {src}")
            meta = archive.gettarinfo(str(src), arcname=name)
            meta.uid = meta.gid = meta.mtime = 0
            meta.uname = meta.gname = ""
            meta.mode = 0o644
            data = src.read_bytes()
            if args.legacy_campus and name == 'profiles/web/cordis.patch.yml':
                data += (b'\n- insert:\n    - id: ecnu-intro\n'
                         b'      name: /home/film/.dsh/local-plugins/dsh-ecnu-intro/lib/index.js\n')
            meta.size = len(data)
            archive.addfile(meta, io.BytesIO(data))
        for name, data in theme.items():
            meta = tarfile.TarInfo(name)
            meta.size = len(data)
            meta.mode = 0o644
            archive.addfile(meta, io.BytesIO(data))
    tmp.replace(BUILD / "plugins.tgz")
    hashes = {n: digest(BUILD / (n + ".tgz")) for n in ("runtime", "engine", "montage", "plugins")}
    (ROOT / "host/archives.json").write_text(json.dumps(hashes, indent=2) + "\n")
    print("Verified inputs:", ", ".join(hashes))


if __name__ == "__main__":
    main()
