"""Film-owned read-only preflight and just-in-time stage context."""
import contextlib
import hashlib
import io
import json
import os
from pathlib import Path
import tempfile
import time

MENU_TTL = 600
MENU_VERSION = 1


def fingerprint(root):
    # Metadata only: never read a user's key, media, project or settings content.
    paths = [Path(__file__), root / '.env', root / '.venv/bin/python',
             root / 'tools/tool_registry.py', root / 'tools',
             root / 'remotion-composer/node_modules/.bin/remotion',
             Path.home() / '.dsh/profiles/web/cordis.patch.yml']
    paths.extend(root / '.local-setup/bin' / name for name in
                 ('ffmpeg', 'ffprobe', 'hyperframes', 'node', 'chrome'))
    paths.extend(sorted((root / 'tools').glob('*.py')))
    values = [MENU_VERSION, str(root)]
    for p in paths:
        try:
            st = p.stat()
            values.append((str(p), st.st_ino, st.st_mtime_ns, st.st_size, st.st_mode))
        except OSError:
            values.append((str(p), None))
    return hashlib.sha256(json.dumps(values).encode()).hexdigest()


def provider_summary():
    from tools.tool_registry import registry
    with contextlib.redirect_stdout(io.StringIO()):
        registry.discover()
        summary = registry.provider_menu_summary()
    if not isinstance(summary.get('composition_runtimes'), dict):
        raise ValueError('Provider menu unavailable')
    # Whitelist capability names/counts. Never cache the environment, the raw
    # support envelope, credentials or text captured from a provider.
    caps = [{k: row[k] for k in ('capability', 'configured', 'total', 'available_providers') if k in row}
            for row in summary.get('capabilities', []) if isinstance(row, dict)]
    return {'runtimes': summary['composition_runtimes'], 'capabilities': caps}


def preflight(root, refresh=False, *, probe=provider_summary, store=None):
    """Cache successful local registry discovery only. Not proof of API access."""
    store = store or Path.home() / '.cache/film-preflight'
    key = fingerprint(root)
    target = store / 'menu.json'
    can_cache = store.is_absolute() and store.resolve() == store and not store.is_symlink()
    if can_cache and refresh:
        try:
            target.unlink(missing_ok=True)
        except OSError:
            pass
    if can_cache and not refresh:
        try:
            if not target.is_symlink() and target.stat().st_size <= 65536:
                row = json.loads(target.read_bytes())
                if (isinstance(row, dict) and row.get('key') == key
                        and 0 <= time.time() - row['time'] < MENU_TTL and isinstance(row['menu'], dict)):
                    return dict(row['menu'], cached=True)
        except (OSError, ValueError, KeyError, TypeError):
            pass
    try:
        result = probe()
    except Exception as exc:
        return {'cached': False, 'unavailable': type(exc).__name__,
                'action': '能力清单失败；先诊断或刷新，不推断可用性。'}
    if can_cache:
        try:
            store.mkdir(mode=0o700, parents=True, exist_ok=True)
            with tempfile.NamedTemporaryFile(dir=store, delete=False) as f:
                tmp = Path(f.name)
                f.write(json.dumps(dict(key=key, time=time.time(), menu=result)).encode())
            tmp.replace(target)
        except OSError:
            pass  # Read-only home: a fresh result is still usable.
    return dict(result, cached=False)


def contract(schema):
    """Compact the schema for the model, never for validation."""
    if isinstance(schema, list):
        return [contract(i) for i in schema]
    if not isinstance(schema, dict):
        return schema
    out = {}
    for k, value in schema.items():
        if k in ('description', 'title', '$schema', '$id', '$comment', 'examples'):
            continue
        if k in ('properties', '$defs', 'patternProperties', 'definitions'):
            out[k] = {name: contract(child) for name, child in value.items()}
        elif k in ('enum', 'const', 'default'):
            out[k] = value
        else:
            out[k] = contract(value)
    return out


def stage_info(root, manifest, name, artifact=None, guide=False):
    from lib.pipeline_loader import get_stage_order, get_stage_skill
    from schemas.artifacts import ARTIFACT_NAMES, load_schema
    order = get_stage_order(manifest)
    if name not in order:
        raise ValueError('只能查询当前流程的阶段')
    stage = next(row for row in manifest['stages'] if row['name'] == name)
    skill = get_stage_skill(manifest, name)
    result = {k: stage[k] for k in ('name', 'required_artifacts_in', 'produces',
              'checkpoint_required', 'human_approval_default', 'review_focus',
              'success_criteria', 'sub_stages') if k in stage}
    if skill:
        path = root / 'skills' / (skill + '.md')
        if not path.resolve().is_relative_to((root / 'skills').resolve()):
            raise ValueError('无效技能路径')
        result['skill'] = str(path.relative_to(root))
        if guide:
            result['guide'] = path.read_text(encoding='utf8')
    if artifact:
        if artifact not in ARTIFACT_NAMES:
            raise ValueError('未知产物类型')
        result['schema'] = contract(load_schema(artifact))
    return result


def manifest_for(project):
    from lib.pipeline_loader import load_pipeline_readonly, list_pipelines
    flow = (project / '.dsh-openmontage').read_text()
    if flow not in list_pipelines():
        raise ValueError('项目流程不存在')
    return load_pipeline_readonly(flow)
