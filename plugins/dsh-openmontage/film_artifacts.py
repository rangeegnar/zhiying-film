"""Revision-checked JSON editing. The caller owns the project lock."""
from collections import defaultdict
from hashlib import sha256
import json
from pathlib import Path
import re
import tempfile

LIMIT = 2 * 1024 * 1024
_REMOVE = object()


def checked(path):
    if path.resolve() != path or path.is_symlink():
        raise ValueError('路径包含符号链接')
    return path


def read(path):
    if not checked(path).exists():
        return None
    if not path.is_file() or path.stat().st_size > LIMIT:
        raise ValueError('文件过大或类型错误')
    return path.read_bytes()


def digest(data):
    return sha256(data).hexdigest() if data is not None else None


def write(path, data):
    if len(data) > LIMIT:
        raise ValueError('文件过大')
    checked(path).parent.mkdir(parents=True, exist_ok=True)
    f = tempfile.NamedTemporaryFile(dir=path.parent, delete=False)
    tmp = Path(f.name)
    try:
        with f:
            f.write(data)
        tmp.replace(checked(path))
    finally:
        tmp.unlink(missing_ok=True)


def encode(data):
    return (json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2) + '\n').encode()


def pointer(parts):
    return ''.join('/' + str(k).replace('~', '~0').replace('/', '~1') for k in parts)


def problems(schema, data):
    """Only group equal scalar enum errors at equivalent array positions.
    A group ID never denotes correct values, nor a wildcard write.
    """
    from jsonschema.validators import validator_for
    groups = defaultdict(list)
    removable = set()
    for e in validator_for(schema)(schema).iter_errors(data):
        route = list(e.absolute_path)
        rule = e.validator
        actual = e.instance
        # For closed objects, name each extra key without parsing the validator's
        # English message. Leave pattern schemas to normal schema validation.
        if (rule == 'additionalProperties' and e.validator_value is False and
                isinstance(actual, dict) and not e.schema.get('patternProperties')):
            for key in actual:
                if key in e.schema.get('properties', {}):
                    continue
                path = pointer([*route, key])
                removable.add(path)
                groups[(path, rule, None, '未声明的字段')].append([*route, key])
                if len(groups) > 32:
                    break
            if len(groups) > 32:
                break
            continue
        if rule == "required" and isinstance(actual, dict):
            # jsonschema reports the parent. Give the exact writable target;
            # never send a replacement object or synthesize missing values.
            missing = next((k for k in e.validator_value if k not in actual and
                            e.message == f"{k!r} is a required property"), None)
            if missing is not None:
                route.append(missing)
        if rule == 'enum' and isinstance(actual, str) and len(actual) <= 80:
            pattern = pointer('*' if isinstance(k, int) else k for k in route)
            key = (pattern, rule, actual, json.dumps(e.validator_value))
        else:
            key = (pointer(route), rule, None, e.message[:180])
        groups[key].append(route)
        if len(groups) > 32:
            break
    issues, targets = [], {}
    for i, ((path, rule, old, hint), routes) in enumerate(groups.items(), 1):
        if i > 32:
            break
        if old is not None:
            issues.append(dict(issue=i, path=path, count=len(routes), current=old, allowed=json.loads(hint)))
            targets[i] = routes
        else:
            issues.append(dict(path=path, rule=rule, message=hint))
            if rule == 'additionalProperties' and path in removable:
                issues[-1]['removable'] = True
    return issues, targets


def assign(doc, path, value):
    if not isinstance(path, str) or not path.startswith('/') or re.search(r'~(?![01])', path):
        raise ValueError('需要 JSON Pointer，不能替换根')
    keys = [k.replace('~1', '/').replace('~0', '~') for k in path[1:].split('/')]
    node = doc
    for index, key in enumerate(keys):
        if isinstance(node, list) and re.fullmatch(r'0|[1-9][0-9]*', key):
            key = int(key)
            if key >= len(node):
                raise ValueError('数组下标越界')
        elif not isinstance(node, dict):
            raise ValueError('路径不指向可编辑字段')
        if index == len(keys) - 1:
            if value is _REMOVE:
                if not isinstance(node, dict) or key not in node:
                    raise ValueError('只能移除已标出的多余字段')
                del node[key]
            else:
                node[key] = value
        else:
            if isinstance(node, dict) and key not in node:
                raise ValueError('父路径不存在')
            node = node[key]


def edit(doc, schema, changes, *, draft=False):
    if not isinstance(changes, list) or not 1 <= len(changes) <= 128:
        raise ValueError('每次修正 1 到 128 项')
    issues, targets = problems(schema, doc)
    removable = {i['path'] for i in issues if i.get('removable')}
    edits = {}
    for change in changes:
        if not isinstance(change, dict):
            raise ValueError('每项须为对象')
        if set(change) == {'path', 'value'}:
            paths = [change['path']]
        elif (draft and set(change) == {'path', 'remove'} and change['remove'] is True and
              isinstance(change['path'], str) and change['path'] in removable):
            paths = [change['path']]
        elif (set(change) == {'issue', 'value'} and type(change['issue']) is int
              and change['issue'] in targets):
            paths = [pointer(keys) for keys in targets[change['issue']]]
        else:
            raise ValueError('用 path 或枚举 issue 和 value 修订，仅 removable 字段可用 path 和 remove:true')
        for path in paths:
            if not isinstance(path, str) or path in edits:
                raise ValueError('目标错误或重复')
            edits[path] = change.get('value', _REMOVE)
    for path, value in edits.items():
        if any(path[:m.start()] in edits for m in re.finditer('/', path)):
            raise ValueError('不能同时改父对象和子字段')
        assign(doc, path, value)


def film_proposal(project, name):
    # The marker narrows writable fields. It never confers approval.
    return (name in ('decision_log', 'proposal_packet') and project is not None
            and checked(project/'.film-session').is_file())


def over_budget(estimate):
    """A verdict cannot override an explicit cap, including a zero cap."""
    cap = estimate.get('budget_cap_usd')
    return (estimate['budget_verdict'] == 'over_budget' or
            (cap is not None and estimate['total_estimated_usd'] > cap))


def proposal_issues(project, name, doc):
    """Catch Film-only review failures before a native checkpoint can copy them."""
    if not film_proposal(project, name):
        return []
    issues = []
    def flag(path, message):
        issues.append(dict(path=path, rule='film', message=message))

    if name == 'decision_log':
        for i, row in enumerate(doc['decisions']):
            if row['category'] == 'approval_policy':
                flag(f'/decisions/{i}/category', 'approval_policy 由 Film 登记，只提交创作决策。')
            if row['decision_id'].startswith('film-mode-'):
                flag(f'/decisions/{i}/decision_id', 'film-mode- 是本次授权保留的编号前缀。')
            if len(issues) >= 32:
                break
    else:
        # Decided proposals are immutable and already rejected by save/checkpoint.
        if doc['approval']['status'] == 'pending' and len(doc['approval']) != 1:
            flag('/approval', '仅提交 {"status":"pending"}，不代填审批意见或预算。')
        if not doc['production_plan'].get('render_runtime'):
            flag('/production_plan/render_runtime', '请填写实际选用的渲染引擎。')
        if over_budget(doc['cost_estimate']):
            flag('/cost_estimate', '方案超出预算，应重新规划并核算，不能只改结论；无法满足时停止并说明。')
    return issues[:32]


def save(project, args, patch=False):
    from schemas.artifacts import ARTIFACT_NAMES, load_schema, validate_artifact
    name = args.get('artifact')
    if name not in ARTIFACT_NAMES:
        raise ValueError('未知产物类型')
    dest = project / 'artifacts' / (name + '.json')
    draft = project / '.film-drafts' / (name + '.json')
    published = read(dest)
    base = digest(published)
    pending = read(draft)
    candidate = json.loads(pending) if pending is not None else None
    current = candidate is not None and candidate.get('base') == base
    revision = digest(pending) if current else base
    if args.get('revision') != revision:
        return dict(saved=False, conflict=True, revision=revision, draft=current,
                    action='版本不同。先核对项目内当前文件或 .film-drafts 草稿，不盲目覆盖。')
    schema = load_schema(name)
    if patch:
        if revision is None:
            raise ValueError('无可修正的版本')
        doc = candidate['data'] if current else json.loads(published)
        edit(doc, schema, args['changes'], draft=current)
    else:
        doc = args['data']
    if not isinstance(doc, dict):
        raise ValueError('产物须为 JSON 对象')
    if (doc.get('human_approved') or
            (name == 'proposal_packet' and isinstance(doc.get('approval'), dict)
             and doc['approval'].get('status') not in (None, 'pending'))):
        raise ValueError('本工具不能签署审批；提案仅传 approval={"status":"pending"}，由原生流程记录真实授权。')
    if name == 'proposal_packet' and published is not None:
        if json.loads(published).get('approval', {}).get('status') != 'pending':
            raise ValueError('已有审批记录，须先走原生修订流程')
    issues, _ = problems(schema, doc)
    # Check the fully edited document, including parent/array replacements.
    # Keep it repairable via revision + patch, never publish a partial fix.
    if issues and name == 'decision_log' and film_proposal(project, name):
        # A repair suggestion must not reintroduce the host-only category.
        for issue in issues:
            if issue['path'] == '/decisions/*/category' and 'allowed' in issue:
                issue['allowed'] = [k for k in issue['allowed'] if k != 'approval_policy']
    if not issues:
        issues = proposal_issues(project, name, doc)
    if issues:
        data = encode(dict(base=base, data=doc))
        write(draft, data)
        action='只用 openmontage_patch 传 revision 和 changes。required 的 path 已指向缺失字段本身，每项传 path 和 value，勿替换父对象。issue 仅适用于同值枚举。'
        if any(i.get('removable') for i in issues):
            action += '对 removable 字段，先把需保留的信息放入合规字段，再在同一批用 {"path":"对应路径","remove":true} 逐个移除多余键，不重传父对象。'
        return dict(saved=False, draft=True, revision=digest(data), issues=issues, action=action)
    validate_artifact(name, doc)
    data = encode(doc)
    write(dest, data)
    checked(draft).unlink(missing_ok=True)
    return dict(saved=True, revision=digest(data), artifact=name, validated=True)
