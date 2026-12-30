"""Bundle only the reviewed plugin sources and the clean profile. Run from WSL."""
import hashlib
import json
import tarfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BUILD = ROOT / "build"
PLUGINS = {
    "dsh-film-guard": "index.js client.js",
    "dsh-openmontage": "index.js client.js workflow.py stagekit.py film_artifacts.py film_assemble.py film_draft.py film_refine.py",
    "film-v1.2/dsh-film-engine": "index.js cloud.js timing.js design.js",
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
            with src.open("rb") as f:
                archive.addfile(meta, f)
    tmp.replace(BUILD / "plugins.tgz")
    hashes = {n: digest(BUILD / (n + ".tgz")) for n in ("runtime", "engine", "montage", "plugins")}
    (ROOT / "host/archives.json").write_text(json.dumps(hashes, indent=2) + "\n")
    print("Verified inputs:", ", ".join(hashes))


if __name__ == "__main__":
    main()
