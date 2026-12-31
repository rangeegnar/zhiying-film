"""Assemble director-authored text only. No eval, shell, fetching or render."""
from collections import OrderedDict
import json
import re

from film_artifacts import LIMIT, digest, encode, read, write
from film_figures import bindings, verify_staged

ID = re.compile(r'[a-zA-Z][a-zA-Z0-9_-]{0,63}')
SLOT = re.compile(r'\{\{([0-9]{1,3})\}\}')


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


def assemble(project, args, *, inherited=None):
    path = project / '.film-drafts/assembly.json'
    index = project / 'hyperframes/index.html'
    previous = read(path)
    revision = digest(previous)
    book = json.loads(previous) if previous else {'published': None, 'blocks': {}}
    old = digest(read(index))
    if old != book['published']:
        raise ValueError('已有外部编排或手动修改，保留原文件；请继续使用原有编辑方式')
    if args.get('revision') != revision:
        return dict(conflict=True, revision=revision, order=list(book['blocks']),
                    action='核对 .film-drafts/assembly.json 后重试')
    blocks = OrderedDict(book['blocks'])
    seen = set()
    for block in args.get('blocks', []):
        name = block['id']
        if not ID.fullmatch(name) or name in seen:
            raise ValueError('块名须唯一，字母开头，允许数字、短横线和下划线')
        seen.add(name)
        blocks[name] = block
    order = args.get('order', list(blocks))
    if not 1 <= len(order) <= 256 or len(order) != len(set(order)) or set(order) != set(blocks):
        raise ValueError('order 必须按顺序包含全部块名各一次；停用某块时将其 source 置空')
    book['blocks'] = {name: blocks[name] for name in order}
    content = bytearray()
    for block in book['blocks'].values():
        content.extend(expand(block, LIMIT - len(content)).encode())
        if len(content) > LIMIT:
            raise ValueError('编排超出长度上限')
    draft = args.get('draft') is True
    if not draft:
        if not content.strip():
            raise ValueError('编排为空')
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
    write(path, state)
    if not draft and old != book['published']:
        try:
            write(index, content)
        except OSError:
            # Fail closed if the index cannot be published.
            if previous:
                write(path, previous)
            else:
                path.unlink(missing_ok=True)
            raise
    return dict(revision=digest(state), draft=draft, updated=sorted(seen),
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
    pins = book.get('figureHashes')
    if not pins and not (pins is None and (project/'assets/figures').is_dir()):
        return False
    content = read(project/'hyperframes/index.html')
    if pins is None:
        # A pre-pin project must derive its dependencies from its published document.
        pins, _ = bindings(project, content or b'', {}, [], {})
    if pins:
        if digest(content) != book['published']:
            raise ValueError('含论文图的已发布编排已被外部修改，请核对版本')
        verify_staged(project, pins)
    return False
