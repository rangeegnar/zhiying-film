"""Assemble director-authored text only. No eval, shell, fetching or render."""
from collections import OrderedDict
import hashlib
import json
import re

from film_artifacts import LIMIT, checked, digest, encode, read, write
from film_figures import bindings, verify_staged

ID = re.compile(r'[a-zA-Z][a-zA-Z0-9_-]{0,63}')
SLOT = re.compile(r'\{\{([0-9]{1,3})\}\}')
SHOT = re.compile(r'(detail|rebuild)([0-9]+)')
CLOUD_AUDIO = re.compile(rb'(?<![\w./-])(?:\./)?(cloud-[a-f0-9]{28}\.mp3)(?![\w./-])')
# Old fromRough books have no marker. Recognize the generated structure, not
# arbitrary free compositions that also happen to use names like "detail1".
LEGACY_SEED = frozenset(('layout','look','player','scene1','end1',
                         'captions','voice','timeline','motion','footer'))


def expand(block, budget):
    source = block.get('source')
    if not isinstance(source, str) or len(source) > budget:
        raise ValueError('缺少 source 或超出长度上限')
    if 'rows' not in block:
        return source
    rows = block['rows']
    slots = list(SLOT.finditer(source))
    if not slots or not isinstance(rows, list) or not 1 <= len(rows) <= 2048:
        raise ValueError('表格展开须提供 {{0}} 等占位和 1–2048 行')
    fields = [int(slot[1]) for slot in slots]
    width = max(fields) + 1
    if set(fields) != set(range(width)) or len(slots) * len(rows) > 100000:
        raise ValueError('占位须从 0 连续编号，展开规模受限')
    fixed = len(source) - sum(len(s[0]) for s in slots)
    out = []
    for row in rows:
        if not isinstance(row, list) or len(row) != width or not all(isinstance(c, str) for c in row):
            raise ValueError('rows 须为列数匹配的字符串二维表')
        budget -= fixed + sum(len(row[i]) for i in fields)
        if budget < 0:
            raise ValueError('展开过大')
        # A value is inserted literally and never interpreted as another slot.
        out.append(SLOT.sub(lambda m: row[int(m[1])], source))
    rendered = ''.join(out)
    if not rendered.strip():
        raise ValueError('表格展开结果为空；停用可选块请清空 source 并省略 rows')
    return rendered


def check_shots(book, order, exclusive=()):
    """One slot per seeded shot. Only a promotion needs the shot to itself."""
    if 'roughFrames' not in book and not LEGACY_SEED.issubset(order):
        return
    pos = {key:i for i,key in enumerate(order)}
    last = pos['player']
    for key in order:
        slot = SHOT.fullmatch(key)
        if not slot:
            continue
        n = slot[2]
        start, end = pos.get('scene'+n,-1), pos.get('end'+n,-1)
        if not last < start < pos[key] < end < pos['footer']:
            raise ValueError(key+' 必须在对应镜头内，detail 和 rebuild 每镜只能有一个；请核对编排，原稿未改动')
        if key in exclusive and end != start+2:
            raise ValueError(key+' 所在镜头含其他手写块，保留原稿，请按现有块名修改或单独调整 order')
        last = end


def revise_shots(book, changes):
    """Promote an untouched detail slot in place, never after the HTML footer."""
    blocks = book['blocks']
    frames = book.get('roughFrames')
    rename = {}
    for key in changes:
        # Never regenerate a scene whose container the director has edited.
        container = re.fullmatch(r'(?:scene|end)([0-9]+)', key)
        if frames and container:
            frames.pop('scene'+container[1], None)
        match = SHOT.fullmatch(key)
        if not match or key in blocks:
            continue
        kind, n = match.groups()
        scene, detail, end = 'scene'+n, 'detail'+n, 'end'+n
        if frames is None:
            # Legacy seeds have no safe cut point. Never infer one from HTML.
            if LEGACY_SEED.issubset(blocks):
                raise ValueError(key+' 缺少镜头边界记录，请用现有块名修改，不自动追加')
            continue
        if kind != 'rebuild' or detail not in blocks:
            raise ValueError(key+' 不在当前镜头中，请按本次编排的镜号和块名修改')
        if scene not in frames or any(k in changes for k in (scene, detail, end)):
            raise ValueError(key+' 与手动修改或同批变动冲突，保留现有镜头，请核对后按原块名修改')
        if blocks[detail]['source'].strip():
            raise ValueError(detail+' 已有内容，保留原块。确认要重构时先单独用空 source 清空该块')
        source = changes[key].get('source')
        if not isinstance(source,str) or not source.strip():
            raise ValueError(key+' 需要包含背景的完整图形')
        blocks[scene] = dict(id=scene, source=blocks[scene]['source'][:frames.pop(scene)])
        rename[detail] = key
    # Check both the original span and the proposed order: the request must
    # neither move a hand-written overlay away silently nor introduce one.
    if rename:
        check_shots(book, blocks, rename)
    return OrderedDict((rename.get(k,k),v) for k,v in blocks.items()), rename.values()


def expanded(blocks):
    content = bytearray()
    for block in blocks.values():
        content.extend(expand(block, LIMIT - len(content)).encode())
        if len(content) > LIMIT:
            raise ValueError('编排超出长度上限')
    return content


def verify_audio(project, content, pins):
    """Check only literal, still-used local takes staged by Film."""
    if pins is None:
        return
    if not isinstance(pins, dict) or len(pins) > 64:
        raise ValueError('配音记录不完整，请核对编排')
    active = {m[1].decode() for m in CLOUD_AUDIO.finditer(content)}
    for name in sorted(active & pins.keys()):
        path = checked(project/'hyperframes'/name)
        if path.is_file() and 0 < path.stat().st_size <= 16 * 1024 * 1024:
            with path.open('rb') as audio:
                if hashlib.file_digest(audio,'sha256').hexdigest() == pins[name]:
                    continue
        raise ValueError(f'配音 {name} 缺失或已变化，请恢复原副本；主动换音请使用新文件名并更新引用')


def assemble(project, args, *, inherited=None, rough_frames=None, audio_hashes=None):
    path = project / '.film-drafts/assembly.json'
    index = project / 'hyperframes/index.html'
    previous = read(path)
    revision = digest(previous)
    book = json.loads(previous) if previous else {'published': None, 'blocks': {}}
    old = digest(read(index))
    # A stopped publisher may have replaced the HTML or not. Only those two
    # exact byte sequences are ours. Never adopt an unrelated manual edit.
    interrupted = 'baseHtml' in book
    if interrupted:
        if book.get('draft') is not True or 'published' in book:
            raise ValueError('编排发布记录不一致，请核对原稿')
        base = book.pop('baseHtml')
        book = {'published': base, **book}
        if old != base and old == digest(expanded(book['blocks'])):
            book['published'] = old
    if old != book['published']:
        raise ValueError('已有外部编排或手动修改，保留原文件；请继续使用原有编辑方式')
    if args.get('revision') != revision:
        return dict(conflict=True, revision=revision, order=list(book['blocks']),
                    action=('上次发布中断。核对 .film-drafts/assembly.json 后可用本次 revision 和 blocks=[] 完成发布'
                            if interrupted else '核对 .film-drafts/assembly.json 后重试'))
    changes = {}
    for block in args.get('blocks', []):
        name = block['id']
        if not ID.fullmatch(name) or name in changes:
            raise ValueError('块名须唯一，字母开头，允许数字、短横线和下划线')
        changes[name] = block
    blocks, promoted = revise_shots(book, changes) if previous else (OrderedDict(), ())
    if rough_frames is not None and not previous:
        # Only the local seed builder supplies shot offsets.
        book['roughFrames'] = rough_frames
        if audio_hashes:
            book['audioHashes'] = audio_hashes
    blocks.update(changes)
    order = args.get('order', list(blocks))
    if not 1 <= len(order) <= 256 or len(order) != len(set(order)) or set(order) != set(blocks):
        raise ValueError('order 必须按顺序包含全部块名各一次；停用某块时将其 source 置空')
    check_shots(book, order, promoted)
    book['blocks'] = {name: blocks[name] for name in order}
    if 'voiceBlock' in args:
        from film_preflight import Inputs
        from film_refine import voice_block
        slot = args['voiceBlock']
        if not isinstance(slot,str) or changes.get(slot) != dict(id=slot,source=''):
            raise ValueError('voiceBlock 须指定本批次空块的 id，放在合成容器内')
        doc = Inputs(expanded(book['blocks']).decode())
        if any(tag == 'audio' for tag,_,_ in doc.players):
            raise ValueError('已有音轨，请勿重复加入配音。请保留现有音轨或先明确移除它')
        source,pins = voice_block(project,args)
        book['blocks'][slot] = dict(id=slot,source=source)
        book['audioHashes'] = pins
    content = expanded(book['blocks'])
    draft = args.get('draft') is True
    if not draft:
        if not content.strip():
            raise ValueError('编排为空')
        verify_audio(project, content, book.get('audioHashes'))
        book['published'] = digest(content)
    book['draft'] = draft
    pins, fresh = bindings(project, content, book.get('figureHashes', {}),
                           args.get('figureIds', []), inherited or {})
    if pins or 'figureHashes' in book:
        book['figureHashes'] = pins
    state = encode(book)
    if len(state) > LIMIT:
        raise ValueError('块数据过大')
    if digest(read(index)) != old:
        raise ValueError('编排已被外部修改')
    verify_staged(project, pins, fresh)
    if not draft and old != book['published']:
        # Keep preview/render gated until both atomic replacements complete.
        # Use baseHtml instead of published so the draft fits the same limit.
        staging = dict(book, draft=True, baseHtml=old)
        del staging['published']
        write(path, encode(staging))
        try:
            if digest(read(index)) != old:
                raise ValueError('编排已被外部修改')
            write(index, content)
        except (OSError, ValueError):
            # Fail closed if the index cannot be published.
            if previous:
                write(path, previous)
            else:
                path.unlink(missing_ok=True)
            raise
    write(path, state)
    return dict(revision=digest(state), draft=draft, updated=sorted(changes),
                blocks=len(order), bytes=len(content), published=book['published'])


def pending(project, *, verify=False):
    state = read(project / '.film-drafts/assembly.json')
    if not state:
        return False  # standalone, hand-authored composition
    book = json.loads(state)
    if book.get('draft'):
        return True
    if not verify:
        return False
    check_shots(book, book['blocks'])
    pins = book.get('figureHashes')
    content = read(project/'hyperframes/index.html')
    verify_audio(project, content or b'', book.get('audioHashes'))
    if not pins:
        # A partial restore may have the index but not the original image directory.
        pins, _ = bindings(project, content or b'', {}, [], {})
    if pins:
        if digest(content) != book['published']:
            raise ValueError('含论文图的已发布编排已被外部修改，请核对版本')
        verify_staged(project, pins)
    return False
