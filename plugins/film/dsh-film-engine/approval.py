"""Film's trusted checkpoint adapter. No model-supplied approval fields."""
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'dsh-openmontage'))
from workflow import ROOT, locked, pidpath, require
from film_artifacts import checked, read, write, encode, digest, over_budget
from film_figures import scene_sources
import stagekit
from lib.checkpoint import (CANONICAL_STAGE_ARTIFACTS, read_checkpoint,
                            write_checkpoint, validate_checkpoint)
from lib.pipeline_loader import get_stage_order
from schemas.artifacts import validate_artifact

MODES = {'auto': '全自动制作', 'manual': '人工确认'}


def policy(project, mode):
    return dict(decision_id='film-mode-' + project.name, stage='proposal',
                category='approval_policy', subject='Film · 仅限本次本地制作',
                options_considered=[dict(option_id=k, label=v, score=int(mode == k),
                                         reason='本次提交' if mode == k else '未选择')
                                    for k, v in MODES.items()],
                selected=mode, user_approved=True,
                reason='Film 提交：' + MODES[mode] + '。保留全部校验与审片；不授权额外支出或发布。')


def check_policy(project, mode, create):
    path = project / 'decision_log.json'
    entry = policy(project, mode)
    raw = read(path)
    if raw is None and create:
        log = dict(version='1.0', project_id=project.name, decisions=[entry])
        validate_artifact('decision_log', log)
        write(path, encode(log))
        return
    require(raw and path.stat().st_nlink == 1, '制作授权记录缺失')
    log = json.loads(raw)
    validate_artifact('decision_log', log)
    require(log['project_id'] == project.name and
            [d for d in log['decisions'] if d['category'] == 'approval_policy'] == [entry],
            '制作授权记录与提交不符')


def artifact(project, name):
    raw = read(project / 'artifacts' / (name + '.json'))
    require(raw, '缺少产物：' + name)
    draft = read(project / '.film-drafts' / (name + '.json'))
    require(not draft or json.loads(draft)['base'] != digest(raw), '存在待修订的产物：' + name)
    data = json.loads(raw)
    validate_artifact(name, data)
    return data


def verify_snapshot(project, cp):
    validate_checkpoint(cp)
    for name, snapshot in cp['artifacts'].items():
        current = artifact(project, name)
        if name == 'proposal_packet':
            # Native write_checkpoint fills this reference in its private snapshot.
            current['production_plan']['decision_log_ref'] = str(project / 'decision_log.json')
        require(current == snapshot, '待确认的产物已变化，请重新审查：' + name)
    if cp['stage'] == 'proposal':
        require(not any(d['category'] == 'approval_policy' or d['decision_id'].startswith('film-mode-')
                        for d in cp['artifacts'].get('decision_log', {}).get('decisions', [])),
                '制作授权只能由 Film 在本次提交时登记')
        packet = cp['artifacts']['proposal_packet']
        require(packet['approval'] == {'status': 'pending'}, '只接收待确认的方案，不能预填批准或预算')
        require(packet['production_plan'].get('render_runtime'), '方案缺少渲染引擎')
        require(not over_budget(packet['cost_estimate']), '方案超出预算，须重新规划')


def write_stage(project, stage, status, artifacts, cp, metadata):
    tmp = checked(project / ('checkpoint_' + stage + '.json.tmp'))
    require(not tmp.exists(), '检查点存在未完成的写入')
    checked(project / 'history')
    write_checkpoint(project.parent, project.name, stage, status, artifacts,
                     pipeline_type=cp['pipeline_type'], checkpoint_policy=cp['checkpoint_policy'],
                     human_approval_required=True, human_approved=status == 'completed',
                     cost_snapshot=cp.get('cost_snapshot'), review=cp['review'], metadata=metadata)


def compose(project, request, flow):
    # Final review is a prerequisite, not something pre-authorization can pass.
    review = request['review']
    require(isinstance(review, str) and review.strip(), '请先做成片审查并提供摘要')
    report = artifact(project, 'render_report')
    final = artifact(project, 'final_review')
    require(final['status'] == 'pass', '终审未通过，须修复后再审')
    checks = final['checks']
    require(checks['technical_probe'].get('valid_container') is True and
            checks['visual_spotcheck'].get('frames_sampled', 0) >= 4 and
            not checks['visual_spotcheck'].get('black_frames_detected') and
            all(checks[key] for key in ('audio_spotcheck', 'promise_preservation', 'subtitle_check')),
            '请完成容器、抽帧、音频、交付承诺与字幕检查')
    movie = request.get('movie')
    require(movie and movie.startswith('film-library/' + project.name + '/') and
            not Path(movie).name.startswith('rough-'), '缺少本项目已通过技术检查的精修成片')
    valid = {movie, str(ROOT / movie)}
    require(final['output_path'] in valid and any(v['path'] in valid for v in report['outputs']),
            '终审与本次技术检查的成片不一致')
    write_stage(project, 'compose', 'awaiting_human',
                dict(render_report=report, final_review=final),
                dict(pipeline_type=flow, checkpoint_policy='guided', review=dict(summary=review)),
                dict(source='film_local_delivery'))


def reopen_script(project, request, manifest, path):
    """Re-review the last gated script only, before any dependent checkpoint."""
    order = get_stage_order(manifest)
    require(request['stage'] == 'script' and request['pipeline'] == 'animated-explainer'
            and stagekit.stage_contract(manifest)['script']['gated']
            and manifest['stages'][order.index('script')]['produces'] == ['script'],
            '仅支持单一脚本产物的审批阶段')
    for name in order[order.index('script')+1:]:
        require(not checked(project / ('checkpoint_' + name + '.json')).exists(),
                '下游已有检查点，不覆盖上游审批')
    if request['op'] == 'confirm':
        return  # The normal manual gate checks the fresh pending stamp below.
    require((request['mode'], request['op']) in (('auto','auto'), ('manual','inspect')),
            '复审方式不符')
    raw = read(path)
    require(raw and digest(raw) == request['previous'], '脚本检查点已变化')
    old = json.loads(raw)
    validate_checkpoint(old)
    auth = old.get('metadata', {}).get('film_approval', {})
    require(old['stage'] == 'script' and old['project_id'] == project.name and
            old['pipeline_type'] == request['pipeline'] and old['status'] == 'completed' and
            old.get('human_approval_required') and old.get('human_approved') and
            auth.get('mode') == request['mode'] and
            auth.get('decision_id') == policy(project, request['mode'])['decision_id'] and
            (request['mode'] == 'manual' or old['checkpoint_policy'] != 'manual_all'),
            '旧版脚本未经本次流程确认')
    review = request.get('review')
    require(isinstance(review, str) and review.strip(), '请先自审修订稿')
    script = artifact(project, 'script')
    require(digest(read(project / 'artifacts/script.json')) == request['revision'] and
            set(old['artifacts']) == {'script'} and old['artifacts']['script'] != script,
            '待复审脚本版本不匹配')
    # Native write_checkpoint archives the previous approval in project history.
    write_stage(project, 'script', 'awaiting_human', {'script': script},
                dict(old, review={'summary': review}), dict(source='film_script_revision'))


def advance(project, request):
    mode, op = request['mode'], request['op']
    require(mode in MODES and op in ('init', 'inspect', 'confirm', 'auto'), '无效制作模式或操作')
    require(read(project / '.film-session') == request['owner'].encode(), '会话与项目不符')
    flow = read(project / '.dsh-openmontage').decode()
    require(flow == request.get('pipeline'), '项目流程与本次登记不符')
    check_policy(project, mode, op == 'init')
    manifest = stagekit.manifest_for(project)
    if op == 'init':
        stages = stagekit.stage_contract(manifest) if flow == 'animated-explainer' else None
        return dict(ok=True, pipeline=flow, stages=stages)
    stage = request['stage']
    require(stage in get_stage_order(manifest) and stage in CANONICAL_STAGE_ARTIFACTS and
            stage != 'publish', '授权仅限本地制作')
    if flow == 'animated-explainer':
        inherited, issue = stagekit.check_priors(project, flow, manifest, stage)
        if issue:
            raise ValueError(issue['reason'])
        require(not inherited or mode == 'manual', '上游要求人工确认')
        if stage == 'scene_plan' and 'scriptStamp' in request:
            require(request['scriptStamp'] == digest(read(project / 'checkpoint_script.json')),
                    '配音核验对应的脚本检查点已变化')
    path = checked(project / ('checkpoint_' + stage + '.json'))
    if 'previous' in request:
        reopen_script(project, request, manifest, path)
    if stage == 'compose' and op != 'confirm':
        require(not path.exists(), '已有合成记录，不能重复确认')
        try:
            compose(project, request, flow)
        except ValueError as exc:
            if path.exists():
                raise
            return dict(written=False, stage=stage, reason=str(exc)[:240],
                        action='按原因修正并重新审片，再用 openmontage_checkpoint 提交 compose。')
    cp = read_checkpoint(project.parent, project.name, stage)
    require(cp and cp['status'] == 'awaiting_human' and cp['human_approval_required'] and
            not cp['human_approved'] and cp['stage'] == stage and cp['project_id'] == project.name and
            cp['pipeline_type'] == flow and cp.get('review', {}).get('summary') and
            cp['review']['summary'] == request.get('review'),
            '只处理本次已审查的待确认检查点')
    verify_snapshot(project, cp)
    stamp = digest(path.read_bytes())
    if mode == 'manual' and op == 'inspect':
        return dict(stamp=stamp, summary=cp['review']['summary'][:1400])
    require((mode == 'manual' and op == 'confirm' and request.get('stamp') == stamp) or
            (mode == 'auto' and op == 'auto' and cp['checkpoint_policy'] != 'manual_all'),
            '授权方式不符或待确认内容已发生变化')
    auth = dict(source='film_submit' if mode == 'auto' else 'film_confirmation',
                mode=mode, decision_id=policy(project, mode)['decision_id'], snapshot=stamp)
    docs = cp['artifacts']
    if stage == 'proposal':
        docs['proposal_packet']['approval'] = dict(status='approved', user_notes=MODES[mode] + ' · 仅限本项目')
        validate_artifact('proposal_packet', docs['proposal_packet'])
    write_stage(project, stage, 'completed', docs, cp, dict(film_approval=auth))
    result = dict(written=True, stage=stage, status='completed', approval_source=auth['source'])
    if stage == 'script':
        result['scriptStamp'] = digest(read(path))
        if request.get('voice') and flow == 'animated-explainer':
            # Private worker response only. Never use timings from an unreviewed save.
            sections = docs['script']['sections']
            result['voiceSlots'] = [dict(slot, text=row['text'].strip())
                                    for slot, row in zip(stagekit.section_windows(sections), sections)]
    if stage == 'proposal':
        data = encode(docs['proposal_packet'])
        write(project / 'artifacts' / 'proposal_packet.json', data)
        result['revision'] = digest(data)
    if stage == 'compose':
        # Bind playback to the approved snapshot, not the highest version or
        # an editable report read later. Never export a host-specific prefix.
        result['file'] = f"film-library/{project.name}/" + Path(docs['final_review']['output_path']).name
        result['action'] = '本地交付终审完成。报告成片路径，不上传或发布。'
    else:
        result['action'] = '已记录本次确认，继续下一阶段，保留全部检查与审片。'
        try:
            # Only the quick animatic needs contiguous shots. Use its exact
            # check as advice, never as a new approval gate or a timing edit.
            duration = request.get('duration')
            if flow == 'animated-explainer' and stage == 'scene_plan' and type(duration) is int:
                from film_draft import timed
                try:
                    list(timed(docs['scene_plan']['scenes'], duration, continuous=True))
                except (ValueError, OverflowError):
                    result['draftTimingMismatch'] = True
                    result['action'] += ('已确认的分镜时序不适用 openmontage_draft，不要为预演改写已确认的分镜。'
                                         '按原定引擎先出完整初稿，再精修和审片。')
            result['next_stage'] = stagekit.next_packet(ROOT, project, manifest)
            if flow == 'animated-explainer' and (result['next_stage'] or {}).get('name') == 'scene_plan':
                result['next_stage']['draft_hint'] = ('若计划使用 openmontage_draft，提交前核对 1–64 镜编号唯一，'
                                                      '各镜按厘秒从 0 连续覆盖目标片长，不重叠、不留缺口。')
                # Private voiceSlots are stripped by the caller, not part of the model's packet.
                stagekit.fit_packet(result['next_stage'])
            if stage == 'scene_plan' and request.get('paperRefs'):
                sources = scene_sources(docs['scene_plan'].get('scenes'), request['paperRefs'])
                if sources:
                    result['paperSources'] = sources
                    result['action'] += 'paperSources 按已确认的分镜顺序列出图表候选（shots 从 1 起）。'
                    if result.get('draftTimingMismatch'):
                        result['action'] += '核对来源和可读性。'
                    else:
                        result['action'] += ('核对来源和可读性，适合时优先把 figure 填到对应的 shot.figure，按需标注或裁切；'
                                             '同一来源不必重复展示，重绘更清楚时可不用。')
                    stagekit.fit_packet(result['next_stage'], result)
        except Exception:
            result['action'] += '请用 openmontage_stage 读取下一阶段。'
    return result


if __name__ == '__main__':
    try:
        payload = json.load(sys.stdin)
        folder = pidpath(payload['project'])
        with locked(folder):
            print(json.dumps(advance(folder, payload), ensure_ascii=False))
    except Exception as exc:
        print(json.dumps({'error': str(exc)[:320]}, ensure_ascii=False))
