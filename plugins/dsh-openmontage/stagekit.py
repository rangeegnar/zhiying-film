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
MENU_VERSION = 2


def fingerprint(root):
    # Metadata only: never read a user's key, media, project or settings content.
    paths = [Path(__file__), root / '.env', root / '.venv/bin/python',
             root / 'tools/tool_registry.py', root / 'tools',
             root / 'remotion-composer/node_modules/.bin/remotion',
             Path.home() / '.dsh/profiles/web/cordis.patch.yml']
    paths.extend(root / '.local-setup/bin' / name for name in
                 ('ffmpeg', 'ffprobe', 'hyperframes', 'node', 'chrome'))
    paths.extend(sorted((root / 'tools').glob('*.py')))
    values = [MENU_VERSION, str(root), os.environ.get('npm_config_prefix')]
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
    # Whitelist public registry fields. Never cache the environment, the raw
    # support envelope, credentials or text captured from a provider.
    caps = [{k: row[k] for k in ('capability', 'configured', 'total', 'available_providers', 'unavailable_providers') if k in row}
            for row in summary.get('capabilities', []) if isinstance(row, dict)]
    # Provider availability already maps each capability to the vendors.
    # Group installation shortcuts instead of repeating a row per tool.
    offers = {}
    for row in summary.get('setup_offers', []):
        if isinstance(row, dict) and row.get('provider'):
            offers.setdefault(row.get('kind') or 'setup', set()).add(row['provider'])
    offers = {kind: sorted(vendors) for kind, vendors in offers.items()}
    warnings = summary.get('runtime_warnings') or []
    return {'runtimes': summary['composition_runtimes'], 'capabilities': caps,
            'setup_offers': offers, 'runtime_warnings': [str(w) for w in warnings]}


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
                        and 0 <= time.time() - row['time'] < MENU_TTL and isinstance(row['menu'], dict)
                        and isinstance(row['menu'].get('runtimes'), dict) and row['menu']['runtimes']):
                    return dict(row['menu'], cached=True)
        except (OSError, ValueError, KeyError, TypeError):
            pass
    try:
        result = probe()
        if not isinstance(result.get('runtimes'), dict) or not result['runtimes']:
            raise ValueError('Missing composition runtimes')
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


def director_contract(project, name, schema):
    from film_artifacts import film_proposal
    view = contract(schema)
    if not film_proposal(project, name):
        return view
    if name == 'decision_log':
        category = view['properties']['decisions']['items']['properties']['category']
        if 'enum' in category:
            # Never mutate the native schema's cached enum.
            category['enum'] = [k for k in category['enum'] if k != 'approval_policy']
    else:
        fields = view['properties']
        approval = fields['approval']['properties']
        approval.pop('user_notes', None)
        approval.pop('approved_budget_usd', None)
        approval['status']['enum'] = ['pending']
        required = fields['production_plan']['required']
        if 'render_runtime' not in required:
            required.append('render_runtime')
    return view


def stage_info(root, manifest, name, artifact=None, guide=False, *, project=None):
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
    if stage.get('checkpoint_required') or name == 'research':
        from lib.checkpoint import CHECKPOINT_SCHEMA_PATH
        fields = json.loads(CHECKPOINT_SCHEMA_PATH.read_bytes())['properties']
        result['cost_snapshot_schema'] = contract(fields['cost_snapshot'])
    if skill:
        path = root / 'skills' / (skill + '.md')
        if not path.resolve().is_relative_to((root / 'skills').resolve()):
            raise ValueError('无效技能路径')
        result['skill'] = path.relative_to(root).as_posix()
        if guide:
            result['guide'] = path.read_text(encoding='utf8')
    if artifact:
        if artifact not in ARTIFACT_NAMES:
            raise ValueError('未知产物类型')
        result['schema'] = director_contract(project, artifact, load_schema(artifact))
    return result


def manifest_for(project):
    from lib.pipeline_loader import load_pipeline_readonly, list_pipelines
    flow = (project / '.dsh-openmontage').read_text()
    if flow not in list_pipelines():
        raise ValueError('项目流程不存在')
    return load_pipeline_readonly(flow)


def stage_contract(manifest):
    """Native checkpoint order, primary artifacts and required input producers."""
    from lib.checkpoint import CANONICAL_STAGE_ARTIFACTS
    from lib.pipeline_loader import get_stage_order, get_stage_human_approval_default
    stages, producers = {}, {}
    for name, row in zip(get_stage_order(manifest), manifest['stages'], strict=True):
        if name != row['name'] or name in stages:
            raise ValueError('阶段顺序或名称无效：' + name)
        primary = CANONICAL_STAGE_ARTIFACTS.get(name)
        outputs = row.get('produces', [])
        if primary and primary not in outputs:
            raise ValueError('流程未声明主产物：' + primary)
        inputs = {}
        for key in row.get('required_artifacts_in', []):
            if key not in producers:
                raise ValueError('缺少上游产物定义：' + key)
            inputs[key] = producers[key]
        stages[name] = dict(primary=primary, inputs=inputs,
                            gated=get_stage_human_approval_default(manifest, name) is not False)
        for key in outputs:
            if key in producers:
                raise ValueError('上游产物来源不唯一：' + key)
            producers[key] = name
    return stages


def check_priors(project, flow, manifest, stage):
    """Recheck persisted facts under the project lock, including after a manual pause."""
    from film_artifacts import checked
    from lib.checkpoint import read_checkpoint
    from lib.pipeline_loader import get_stage_order
    # Only the Film explainer enforces a complete run. Preserve the native
    # adapter's existing optional-checkpoint behavior for other pipelines.
    stages = stage_contract(manifest) if flow == 'animated-explainer' else None
    required = stages[stage]['inputs'] if stages else {}
    manual = False
    for name in get_stage_order(manifest):
        if name == stage:
            break
        path = checked(project / ('checkpoint_' + name + '.json'))
        if not stages and not path.exists():
            continue
        prior = read_checkpoint(project.parent, project.name, name)
        if stages and (not prior or prior['status'] != 'completed' or prior['stage'] != name or
                       prior['project_id'] != project.name or prior['pipeline_type'] != flow):
            raise ValueError('请先完成本项目上游阶段：' + name)
        manual |= prior.get('checkpoint_policy') == 'manual_all'
        gated = prior.get('human_approval_required') or (stages and (stages[name]['gated'] or manual))
        if gated and not prior.get('human_approved'):
            raise ValueError('请先完成上游人工确认：' + name)
        for key, source in required.items():
            if source == name and key not in prior['artifacts']:
                raise ValueError('上游检查点缺少产物：' + key)
        issue = revision_notice(project, name, prior)
        if issue:
            return manual, issue
    return manual, None


def field_index(schemas):
    """Index only unconditional required fields; full schemas still decide validity."""
    out = {}
    for name, schema in schemas.items():
        def visit(item, path, depth):
            if not isinstance(item, dict) or depth > 3 or len(out) >= 32:
                return
            if item.get("required"):
                out[path] = item["required"]
            for key in item.get("required", []):
                visit(item.get("properties",{}).get(key), path+"."+key, depth+1)
            if "items" in item:
                visit(item["items"], path+"[]", depth+1)
        visit(schema,name,0)
    return out


def fit_packet(stage, envelope=None):
    # Keep the validation contracts inline. If a skill is too long, expose the
    # real workspace path, never a private spill file or a truncated JSON value.
    if not stage:
        return
    payload = envelope if envelope is not None else stage
    def large():
        return len(json.dumps(payload, ensure_ascii=False, separators=(',', ':')).encode()) > 44000
    if large() and stage.get('skill') and stage.get('guide'):
        del stage['guide']
        stage['read_skill'] = stage['skill']
    if large() and stage.get('contracts'):
        contracts = stage['contracts']
        for key in sorted(list(contracts),key=lambda k:len(json.dumps(contracts[k])),reverse=True):
            stage.setdefault('schema_files',{})[key]='schemas/artifacts/'+key+'.schema.json'
            del contracts[key]
            if not large():
                break


def next_packet(root, project, manifest, stage=None):
    """Return the next director and related contracts in a single tool response."""
    from lib.checkpoint import get_next_stage
    from schemas.artifacts import ARTIFACT_NAMES, load_schema
    flow = (project/'.dsh-openmontage').read_text()
    name = stage or get_next_stage(project.parent, project.name, flow)
    if not name:
        return None
    result = stage_info(root, manifest, name, guide=True)
    schemas = {k: director_contract(project, k, load_schema(k))
               for k in result.get('produces', []) if k in ARTIFACT_NAMES}
    # A director skill may discuss optional fields at length. List the actual
    # required item keys first so each array element can be checked before send.
    result = dict(required_fields=field_index(schemas), **result)
    result['contracts'] = schemas
    from lib.checkpoint import CANONICAL_STAGE_ARTIFACTS
    primary = CANONICAL_STAGE_ARTIFACTS.get(name)
    if primary in schemas:
        result['save_order'] = [k for k in schemas if k != primary] + [primary]
        result['submit_review_with'] = primary
    if name == 'proposal':
        from film_artifacts import film_proposal
        result['submission_rule'] = ('先单独保存 decision_log，再保存 proposal_packet 并附 review。'
            'approval.status 只能传 pending，不传 user_notes 或 approved_budget_usd。'
            'production_plan 必须有 render_runtime。仅由审批方处理授权，不可以替用户签字。')
        if film_proposal(project, 'decision_log'):
            result['submission_rule'] = ('decision_log 只含创作决策，不复制项目授权：禁止 approval_policy 和 film-mode- 前缀。'
                                         + result['submission_rule'])
    fit_packet(result)
    return result


def completed_packet(root, project, args):
    result = checkpoint(project, args)
    if result.get('written') and result.get('status') == 'completed':
        try:
            result['next_stage'] = next_packet(root, project, manifest_for(project))
        except Exception:
            result['action'] = '已记录检查点；请用 openmontage_stage 读取下一阶段。'
    return result


def review_inputs(project):
    # Keep the standalone adapter's original script/scene checks. Film's
    # explainer also consumes the other approved production snapshots.
    from film_artifacts import checked
    names = {'script':'script', 'scene_plan':'scene_plan'}
    if (checked(project/'.film-session').is_file() and
            checked(project/'.dsh-openmontage').read_text() == 'animated-explainer'):
        from lib.checkpoint import CANONICAL_STAGE_ARTIFACTS
        names.update({s:CANONICAL_STAGE_ARTIFACTS[s] for s in ('research','proposal','assets','edit')})
    return names


def revision_notice(project, stage, checkpoint):
    if not checkpoint or checkpoint.get('status') not in ('completed','awaiting_human'):
        return None
    from film_artifacts import read
    name = review_inputs(project).get(stage)
    if not name:
        return None
    for key in ([name,'decision_log'] if stage=='proposal' else [name]):
        raw = read(project/'artifacts'/(key+'.json'))
        if not raw or json.loads(raw) != checkpoint['artifacts'].get(key):
            break
    else:
        return None
    return dict(stage=stage, written=False, existing=True, status='revision_required',
                reason=stage+' 工作稿 '+key+' 与检查点不一致，旧审批不覆盖该修订。',
                action='如属误改，请核对原批准内容并用当前 revision 恢复变动字段。保留新内容须重新审查确认，未完成前只能暂存，不能交付。')


def stale_reviews(project, *, only=None):
    """A save only reports its own revision."""
    from film_artifacts import checked
    from lib.checkpoint import read_checkpoint
    result=[]
    for k,name in review_inputs(project).items():
        if only is not None and name != only and not (k=='proposal' and only=='decision_log'):
            continue
        if checked(project/('checkpoint_'+k+'.json')).is_file():
            issue=revision_notice(project,k,read_checkpoint(project.parent,project.name,k))
            if issue:
                result.append(issue)
    return result


def require_delivery(project, op):
    """Inside the project lock. A JS receipt alone cannot vouch for current bytes."""
    if 'edit' not in review_inputs(project):
        return
    # Authoring can begin after scene_plan. Never skip an existing later gate.
    from film_artifacts import checked
    target = 'assets'
    if op=='render' or checked(project/'checkpoint_edit.json').exists():
        target = 'compose'
    elif checked(project/'checkpoint_assets.json').exists():
        target = 'edit'
    _, issue = check_priors(project,'animated-explainer',manifest_for(project),target)
    if issue:
        raise ValueError(issue['reason']+issue['action'])


def section_windows(sections):
    """Match the centisecond grid used by the renderer; do not return prose."""
    if not isinstance(sections,list) or not 1 <= len(sections) <= 64:
        return []
    return [dict(id=s['id'],startMs=10*round(s['start_seconds']*100),
                 endMs=10*round(s['end_seconds']*100)) for s in sections]


def script_windows(project):
    from film_artifacts import read
    raw=read(project/'artifacts/script.json')
    if not raw:
        return []
    try:
        return section_windows(json.loads(raw)['sections'])
    except (TypeError, ValueError, KeyError, OverflowError):
        return []


def persist(root, project, args, patch):
    """Optional single-round save and review. Never choose approval on behalf of a user."""
    from film_artifacts import save
    from lib.checkpoint import CANONICAL_STAGE_ARTIFACTS
    result = save(project,args,patch)
    if result.get('saved') and args.get('artifact')=='script':
        result['scriptWindows']=script_windows(project)
    if result.get('saved'):
        for issue in stale_reviews(project, only=args['artifact']):
            result.update(checkpoint=issue,action=issue['action'])
            return result
    if not result.get('saved') or not args.get('review'):
        return result
    stage = next((k for k,v in CANONICAL_STAGE_ARTIFACTS.items() if v==args['artifact']), None)
    if not stage:
        result['action'] = '已保存此辅助产物，检查点应在对应主产物上记录。'
        return result
    try:
        result['checkpoint'] = completed_packet(root,project,dict(stage=stage,review=args['review'],
                                                                  manual=args.get('manual') is True))
    except Exception as exc:
        result['checkpoint'] = dict(written=False,reason=str(exc)[:320],
                                     action='产物已保存，只补缺失前置条件再用 openmontage_checkpoint，不要重发产物。')
    return result


def checkpoint(project, args):
    """Create a planning checkpoint from validated files, never sign or replace one."""
    from lib.checkpoint import CANONICAL_STAGE_ARTIFACTS, write_checkpoint, read_checkpoint
    from lib.pipeline_loader import get_stage_order, get_stage_human_approval_default
    from schemas.artifacts import ARTIFACT_NAMES, validate_artifact
    from film_artifacts import checked, digest, proposal_issues, read

    stage = args.get('stage')
    manifest = manifest_for(project)
    order = get_stage_order(manifest)
    if stage not in order or stage not in ('research', 'proposal', 'script', 'scene_plan', 'assets', 'edit'):
        raise ValueError('仅支持前期和剪辑检查点，其他阶段请遵循原生审片及交付流程')
    if set(args) - {'stage', 'project', 'review', 'manual', 'cost_snapshot'}:
        raise ValueError('不能传入审批或状态')
    review = args.get('review')
    if not isinstance(review, str) or not review.strip():
        raise ValueError('请先按阶段规范完成审查，传入真实审查摘要')
    flow = (project / '.dsh-openmontage').read_text()
    identity = json.loads(read(project / 'project.json'))
    if identity.get('project_id') != project.name or identity.get('pipeline_type') != flow:
        raise ValueError('项目标识不一致')
    manual = args.get('manual') is True or identity.get('checkpoint_policy') == 'manual_all'
    inherited, issue = check_priors(project, flow, manifest, stage)
    if issue:
        return issue
    manual |= inherited
    path = checked(project / ('checkpoint_' + stage + '.json'))
    if path.exists():
        old = read_checkpoint(project.parent, project.name, stage)
        return revision_notice(project, stage, old) or dict(
            written=False, existing=True, stage=stage, status=old['status'],
            action='已存在原生记录，不重复写入。审批或修订须遵守原生流程。')
    # Native code opens these files by name. Do not follow links or truncate
    # existing temp files. A pre-existing checkpoint is never overwritten.
    temp = checked(project / ('checkpoint_' + stage + '.json.tmp'))
    if temp.exists():
        raise ValueError('有未完成的原生写入')
    log = checked(project / 'decision_log.json')
    if log.exists() and log.stat().st_nlink != 1:
        raise ValueError('无效决策日志')
    row = next(r for r in manifest['stages'] if r['name'] == stage)
    names = list(dict.fromkeys([CANONICAL_STAGE_ARTIFACTS[stage], *row.get('produces', [])]))
    artifacts = {}
    for name in names:
        if name not in ARTIFACT_NAMES:
            raise ValueError('此产物需要原生检查点流程')
        raw = read(project / 'artifacts' / (name + '.json'))
        if not raw:
            raise ValueError('缺少阶段产物：' + name)
        draft = read(project / '.film-drafts' / (name + '.json'))
        if draft and json.loads(draft)['base'] == digest(raw):
            raise ValueError('尚有待修正的产物：' + name)
        doc = json.loads(raw)
        validate_artifact(name, doc)
        # Recheck older native-valid files, too. The native writer also
        # updates the project's decision log before Film can inspect it.
        if stage == 'proposal' and (issues := proposal_issues(project, name, doc)):
            return dict(written=False, stage=stage, artifact=name, revision=digest(raw), issues=issues,
                        reason=name+'：'+issues[0]['message'],
                        action='先用 openmontage_patch 局部修正该产物，再重新自审并提交提案检查点。')
        artifacts[name] = doc
    if stage == 'proposal' and artifacts['proposal_packet']['approval']['status'] != 'pending':
        raise ValueError('已有提案决策，请走原生审批流程')
    gated = manual or get_stage_human_approval_default(manifest, stage) is not False
    status = 'awaiting_human' if gated else 'completed'
    write_checkpoint(project.parent, project.name, stage, status, artifacts, pipeline_type=flow,
                     checkpoint_policy='manual_all' if manual else 'guided',
                     human_approval_required=gated, review={'summary': review},
                     cost_snapshot=args.get('cost_snapshot'))
    return dict(written=True, stage=stage, status=status,
                action='展示成果，结束本轮并等待用户批准。' if gated else '继续按原生流程制作。')
