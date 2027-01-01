"""Bounded PDF figure candidates. Never treat a caption or a tool argument as a path."""
import json
import math
import re
import struct
from time import monotonic

from film_artifacts import LIMIT, checked, digest, encode, read, write

MAX_PAGES, MAX_IMAGES, MAX_BYTES = 48, 18, 16 * 1024 * 1024
ID = re.compile(r'(f1-[0-9a-f]{16})-[0-9]{2}')
FILENAME = re.compile(rb'(?<![\w.-])(' + ID.pattern.encode() + rb')\.png(?![\w.-])')
CAPTION = re.compile(r'^(?:fig(?:ure)?\.?|table|图|表)\s*(?:[A-Z][.-]?)?[0-9一二三四五六七八九十]+', re.I)
# Narrower than crop detection: never turn a prefix of 10, 1.2, S1 or 1(a) into 1.
# 代表 is a verb and 图表 does not distinguish a figure from a table.
NUMBER = re.compile(
    r'((?<![a-z0-9_])(?:fig(?:ure)?\.?|table)|图|(?<![代图])表)[ \t\u00a0]*'
    r'((?:[a-z][.-]?)?[0-9]{1,4}(?:[.-][0-9]{1,4})?|[一二三四五六七八九十]{1,4})'
    r'(?![a-z0-9_一二三四五六七八九十]|[.–—-][0-9]|[ \t]*[(（][a-z0-9][)）])', re.I | re.ASCII)


def _label(match):
    # Preserve bare figure keys. Tables have their own namespace.
    return ('Table ' if match[1].lower() in ('table','表') else '') + match[2].upper()


def numbered(items):
    """Unique caption numbers are navigation hints, not decisions about artwork."""
    refs = {}
    for item in items:
        caption = item.get('caption')
        match = isinstance(caption,str) and NUMBER.match(caption)
        if not match or type(item.get('page')) is not int or not 1 <= item['page'] <= MAX_PAGES:
            continue
        label = _label(match)
        if label in refs:
            refs[label] = None  # ambiguous, including multiple panels under one title
        else:
            refs[label] = dict(id=item['id'], page=item['page'], mentions=[])
    return {label:entry for label,entry in refs.items() if entry}


def note_mentions(refs, text, page):
    """Reuse the sorted text pass. Keep only page numbers; skip likely caption lines."""
    if not refs or page > MAX_PAGES:
        return
    if len(text) > 24000:
        # Never cut a longer figure number into a shorter one at the budget boundary.
        text = text[:24000].rpartition('\n')[0]
    for line in text.splitlines():
        for match in NUMBER.finditer(line.lstrip()):
            if not match.start():
                continue
            entry = refs.get(_label(match))
            if entry:
                pages = entry['mentions']
                if len(pages) < 3 and page not in pages:
                    pages.append(page)


def scene_sources(scenes, refs):
    """Link explicit references in approved scenes. Do not select artwork or echo prose."""
    if not refs or not isinstance(scenes, list) or len(scenes) > 64:
        return []
    sources = {}
    for n, scene in enumerate(scenes, 1):
        fields = [scene.get(k) for k in ('description','information_role','overlay_notes')]
        if isinstance(scene.get('required_assets'), list):
            fields.extend(scene['required_assets'])
        for text in fields:
            if not isinstance(text, str):
                continue
            for match in NUMBER.finditer(text):
                key = _label(match)
                entry = refs.get(key)
                if not entry:
                    continue
                if key not in sources:
                    name = key if key.startswith('Table ') else 'Figure '+key
                    sources[key] = dict(source=name, page=entry['page'], figure=entry['id'], shots=[])
                shots = sources[key]['shots']
                if not shots or shots[-1] != n:
                    shots.append(n)
    return list(sources.values())


def _near(a, b, dx, dy):
    return (max(a[0], b[0]) <= min(a[2], b[2])+dx and
            max(a[1], b[1]) <= min(a[3], b[3])+dy)


def _union(a, b):
    return (min(a[0], b[0]), min(a[1], b[1]), max(a[2], b[2]), max(a[3], b[3]))


def regions(width, height, marks, text):
    """Find candidates in PDF points. Prefer leaving a caption empty to inventing a link."""
    groups = []
    for kind, rect in marks:
        if kind not in ('fill-image', 'fill-path', 'stroke-path', 'fill-shade'):
            continue
        if not all(math.isfinite(v) for v in rect):
            continue
        box = max(0, rect[0]), max(0, rect[1]), min(width, rect[2]), min(height, rect[3])
        w, h = box[2]-box[0], box[3]-box[1]
        image = kind == 'fill-image'
        if w < 0 or h < 0 or max(w, h) < 3 or (not image and w*h > width*height*.88):
            continue
        # Bound work for pages made of thousands of separate vector strokes.
        if len(groups) >= 128:
            break
        for i in range(len(groups)-1, -1, -1):
            other, raster = groups[i]
            if _near(box, other, 9, 9):
                box = _union(box, other)
                image |= raster
                groups.pop(i)
        groups.append((box, image))

    captions, labels = [], []
    for x, y, r, b, raw, _, typ in text:
        if typ != 0:
            continue
        title = ' '.join(raw.split())
        if CAPTION.match(title):
            captions.append(((x, y, r, b), title[:240]))
        elif len(title) <= 48 and b-y <= 30:
            labels.append((x, y, r, b))

    result = []
    for box, image in sorted(groups, key=lambda pair: (round(pair[0][1]/24), pair[0][0])):
        x, y, r, b = box
        if r-x < 60 or b-y < 36 or (r-x)*(b-y) < width*height*.009:
            continue
        kind = 'image' if image else 'vector'
        if image and (r-x)*(b-y) > width*height*.88:
            kind = 'page'
        crop = box
        for label in labels:
            if _near(box, label, 14, 12):
                crop = _union(crop, label)
        x, y, r, b = crop
        # A caption below the drawing is more common than a heading above.
        choices = []
        for rect, title in captions:
            overlap = min(r, rect[2])-max(x, rect[0])
            if overlap <= 0 or overlap < .35 * min(r-x, rect[2]-rect[0]):
                continue
            if -3 <= rect[1]-b <= 42:
                choices.append((abs(rect[1]-b), title, rect))
            elif 0 <= y-rect[3] <= 32:
                choices.append((y-rect[3]+12, title, rect))
        top, bottom = max(0, y-5), min(height, b+5)
        title = ''
        if choices and kind != 'page':
            _, title, rect = min(choices)
            if rect[1] >= b:
                bottom = min(bottom, rect[1])
            elif rect[3] <= y:
                top = max(top, rect[3])
        bbox = [round(v, 2) for v in (max(0, x-5), top, min(width, r+5), bottom)]
        result.append(dict(kind=kind, bbox=bbox, caption=title))
    return result


def _file(project, key):
    return project/'assets'/'figures'/(key+'.png')


def _index(project, stem):
    return project/'artifacts'/('figures-'+stem+'.json')


def _publish(path, data):
    old = read(path)
    if old is None:
        write(path, data)
    elif old != data:
        raise ValueError('已有同名不同内容的论文素材，不覆盖')


def _entries(index, stem):
    """A cached row must belong to this source, not just any PDF in the project."""
    source = index.get('source_sha256') if isinstance(index, dict) else None
    if not isinstance(source, str) or not re.fullmatch('[0-9a-f]{64}', source) or 'f1-'+source[:16] != stem:
        raise ValueError('论文图来源不匹配')
    items = index.get('items')
    if not isinstance(items, list) or len(items) > MAX_IMAGES:
        raise ValueError('论文图索引不匹配')
    entries = {}
    for item in items:
        key = item.get('id') if isinstance(item, dict) else None
        match = isinstance(key, str) and ID.fullmatch(key)
        if not match or match[1] != stem or key in entries:
            raise ValueError('论文图索引包含异源、无效或重复的 ID，请核对来源')
        entries[key] = item
    return entries


def _image(project, entry):
    # The caller has checked the ID; metadata file names are never paths.
    data = read(_file(project, entry['id']))
    if not data or digest(data) != entry.get('sha256'):
        raise ValueError('论文图缺失或摘要已变化，请重新核对')
    if len(data) < 33 or data[:16] != b'\x89PNG\r\n\x1a\n\0\0\0\rIHDR':
        raise ValueError('论文图不是有效 PNG')
    w, h = struct.unpack('>II', data[16:24])
    if not (0 < w <= 1600 and 0 < h <= 1600):
        raise ValueError('论文图尺寸异常')
    return entry, data, (w, h)


def _images(project, keys):
    """Share an index only inside the current operation. Recheck on every edit."""
    result, catalogs = {}, {}
    used = 0
    for key in keys:
        match = isinstance(key, str) and ID.fullmatch(key)
        if not match:
            raise ValueError('请使用本项目的论文图 ID')
        if key in result:
            continue
        if len(result) >= MAX_IMAGES:
            raise ValueError('单片论文图超出候选预算')
        stem = match[1]
        if stem not in catalogs:
            raw = read(_index(project, stem))
            if not raw:
                raise ValueError('当前项目没有该论文图索引')
            catalogs[stem] = _entries(json.loads(raw), stem)
        if key not in catalogs[stem]:
            raise ValueError('论文图索引中没有该 ID')
        result[key] = _image(project, catalogs[stem][key])
        used += len(result[key][1])
        if used > MAX_BYTES:
            raise ValueError('单片论文图超出候选预算')
    return result


def load(project, key):
    return _images(project, [key])[key]


def selected(project, shots):
    return _images(project, (s['figure'] for s in shots if 'figure' in s))


def bindings(project, content, prior, ids, inherited):
    """Track literal ID.png references in the final expanded blocks, not arbitrary HTML."""
    if not isinstance(ids, list) or len(ids) > MAX_IMAGES or not all(isinstance(k,str) for k in ids):
        raise ValueError('请传本项目论文图 ID 列表')
    if not inherited and not ids and not prior and b'f1-' not in content:
        return {}, {}
    incoming = dict(inherited)
    incoming.update(selected(project, ({'figure': k} for k in ids if k not in inherited)))
    active = set(incoming)
    for match in FILENAME.finditer(content):
        active.add(match[1].decode())
        if len(active) > MAX_IMAGES:
            raise ValueError('单片论文图超出候选预算')
    pins = {key: sha for key,sha in prior.items() if key in active}
    # In an old unpinned composition either source is evidence of a managed file.
    # A staged copy alone cannot establish its identity.
    for key in sorted(active - pins.keys() - incoming.keys()):
        index = checked(_index(project, ID.fullmatch(key)[1]))
        original = checked(_file(project,key))
        if not index.exists() and not original.exists():
            continue
        if not index.is_file() or not original.is_file():
            raise ValueError(f'论文图 {key} 来源不完整，请恢复图索引和原图或移除该引用')
        pins[key] = load(project,key)[0]['sha256']
    for key,(entry,_,_) in incoming.items():
        if key in prior and prior[key] != entry['sha256']:
            raise ValueError('论文图来源已变化，请重新选择')
        pins[key] = entry['sha256']
    fresh = {key: data for key,(_,data,_) in incoming.items() if key not in prior}
    return pins, fresh


def verify_staged(project, pins, fresh=None):
    """Only new bindings may create a file. A missing pinned copy is not auto-repaired."""
    if len(pins) > MAX_IMAGES:
        raise ValueError('单片论文图超出候选预算')
    total = 0
    missing = {}
    for key,sha in pins.items():
        if not ID.fullmatch(key):
            raise ValueError('非法论文图 ID')
        path = project/'hyperframes'/(key+'.png')
        data = read(path)
        if data is None and fresh and key in fresh:
            missing[path] = data = fresh[key]
        if not data or digest(data) != sha:
            raise ValueError(f'精修论文图 {key} 缺失或已变化，请核对原件或重新选择')
        total += len(data)
        if total > MAX_BYTES:
            raise ValueError('单片论文图超出候选预算')
    for path,data in missing.items():
        _publish(path, data)


def _sheet(project, items):
    import pymupdf as pdf
    with pdf.open() as thumbs:
        page = thumbs.new_page(width=960, height=204*((len(items)+2)//3))
        for n, item in enumerate(items):
            x, y = n%3*320, n//3*204
            page.insert_image((x+5, y+3, x+315, y+180), stream=read(_file(project, item['id'])))
            page.insert_text((x+8, y+196), f"{item['id']}   p.{item['page']}", fontsize=11)
        return page.get_pixmap(alpha=False).tobytes('png')


def _extract(doc, project, sha, stem):
    import pymupdf as pdf
    items, seen, used = [], set(), 0
    scanned = errors = 0
    deadline = monotonic()+8
    limit = 'pages' if len(doc) > MAX_PAGES else None
    for i in range(min(len(doc), MAX_PAGES)):
        if monotonic() >= deadline:
            limit = 'time'
            break
        try:
            page = doc[i]
            bounds = page.rect * page.derotation_matrix
            marks = page.get_bboxlog()
            scanned += 1
            if len(marks) > 12000:
                errors += 1
                continue
            candidates = regions(bounds.width, bounds.height, marks, page.get_text('blocks', sort=True))
            for candidate in candidates:
                if len(items) >= MAX_IMAGES or monotonic() >= deadline:
                    limit = 'count' if len(items) >= MAX_IMAGES else 'time'
                    break
                rect = pdf.Rect(candidate['bbox']) * page.rotation_matrix
                scale = min(3, 1560/max(rect.width, rect.height))
                for _ in range(2):
                    pix = page.get_pixmap(matrix=pdf.Matrix(scale, scale), clip=rect,
                                          colorspace=pdf.csRGB, alpha=False, annots=False)
                    data = pix.tobytes('png')
                    if len(data) <= LIMIT:
                        break
                    scale *= .5
                if len(data) > LIMIT or used+len(data) > MAX_BYTES:
                    limit = 'bytes'
                    break
                fingerprint = digest(data)
                if fingerprint in seen:
                    continue
                key = f'{stem}-{len(items)+1:02d}'
                path = _file(project, key)
                _publish(path, data)
                items.append(dict(candidate, id=key, page=i+1, sha256=fingerprint,
                                  file=path.relative_to(project).as_posix(), width=pix.width, height=pix.height))
                seen.add(fingerprint)
                used += len(data)
        except (RuntimeError, ValueError, OverflowError):
            errors += 1
        if limit in ('bytes', 'count', 'time'):
            break
    index = dict(source_sha256=sha, pages_scanned=scanned, skipped=errors, limit=limit, items=items)
    if items:
        sheet = _sheet(project, items)
        _publish(_file(project, stem+'-sheet'), sheet)
        index['sheet_sha256'] = digest(sheet)
    return index


def prepare(doc, project, sha):
    """An unavailable visual index must not turn a readable PDF into a failed import."""
    start = monotonic()
    stem = 'f1-'+sha[:16]
    path = _index(project, stem)
    try:
        raw = read(path)
        if raw is None:
            index = _extract(doc, project, sha, stem)
            _publish(path, encode(index))
        else:
            index = json.loads(raw)
            if index['source_sha256'] != sha:
                raise ValueError('论文图索引不匹配')
            for entry in _entries(index, stem).values():
                _image(project, entry)
        report = dict(count=len(index['items']), index=path.relative_to(project.parent.parent).as_posix(),
                      cached=raw is not None, pages_scanned=index['pages_scanned'],
                      skipped=index['skipped'], limit=index['limit'])
        if index['items']:
            sheet = _file(project, stem+'-sheet')
            if digest(read(sheet)) != index['sheet_sha256']:
                raise ValueError('论文图预览不一致')
            report['sheet'] = sheet.relative_to(project.parent.parent).as_posix()
            report['hint'] = '先看拼图，再查索引和原页。区域与图注仅为候选；页码从 1 开始。'
            refs = numbered(index['items'])
            if refs:
                report['references'] = refs
                report['hint'] += 'references 按编号列出候选 ID、原图页 page 和正文疑似提及页 mentions；图 1 查 "1"，表 1 查 "Table 1"。仅供定位，不代表已核实。'
        else:
            report['hint'] = '没有可靠候选图，按正文或原页继续，不虚构图表。'
    except (OSError, RuntimeError, ValueError, KeyError, TypeError, OverflowError):
        report = dict(count=0, unavailable=True, hint='候选图不可用，保留正文；请核对原页或自由绘制。')
    report['elapsed_ms'] = round((monotonic()-start)*1000)
    return report
