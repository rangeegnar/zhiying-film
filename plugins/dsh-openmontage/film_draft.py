"""Director-authored animatic, not a final composition or an approval."""
import json
import math
from pathlib import Path
import re
import tempfile
import unicodedata

import stagekit
from film_artifacts import read, checked, write

SIZES = {'1920×1080': (1920, 1080), '1080×1920': (1080, 1920), '1920×1920': (1920, 1920)}


class ShotDesignError(ValueError):
    """Only local artwork failed, before any encoder or archive operation."""


class MissingMotion(ShotDesignError):
    """The complete board was received, but some shots lack visible motion."""


def need(ok, message):
    if not ok:
        raise ValueError(message)


def approved(project):
    """Use only the actual approved script and shot timings, never infer sign-off."""
    from lib.checkpoint import read_checkpoint
    from lib.pipeline_loader import get_stage_human_approval_default, get_stage_order
    manifest = stagekit.manifest_for(project)
    order = get_stage_order(manifest)
    need('scene_plan' in order and 'script' in order, '当前流程不支持快速分镜预演，请走原生编排')
    result = {}
    for stage in order[:order.index('scene_plan')+1]:
        checked(project / ('checkpoint_' + stage + '.json'))
        record = read_checkpoint(project.parent, project.name, stage)
        need(record and record['status'] == 'completed' and
             record['project_id'] == project.name and record['stage'] == stage and
             record['pipeline_type'] == (project/'.dsh-openmontage').read_text(),
             '先按流程完成阶段：' + stage)
        if (get_stage_human_approval_default(manifest, stage) or record.get('human_approval_required')
                or record.get('checkpoint_policy') == 'manual_all'):
            need(record.get('human_approved') is True, '需先由用户确认：' + stage)
        if stage in ('script', 'scene_plan'):
            doc = record['artifacts'][stage]
            current = read(project / 'artifacts' / (stage + '.json'))
            need(current and json.loads(current) == doc, '工作稿与已确认内容不同：' + stage)
            need(not read(project / '.film-drafts' / (stage + '.json')), '请先处理待修订稿：' + stage)
            result[stage] = doc
    return result['script']['sections'], result['scene_plan']['scenes']


def stamp(cs):
    return f'{cs//360000}:{cs//6000%60:02d}:{cs//100%60:02d}.{cs%100:02d}'


def rgb(value):
    need(isinstance(value, str) and re.fullmatch('#[0-9a-fA-F]{6}', value), '颜色格式应为 #RRGGBB')
    return '&H' + value[5:7] + value[3:5] + value[1:3] + '&'


def clean(text):
    # libass override sequences must never come from the script.
    return ' '.join(str(text).split()).translate(str.maketrans({'{':'｛','}':'｝','\\':'＼'}))


_STOPS = '，。！？；,.!?;'
_CAPTION_UNIT = re.compile(
    r'([+−-]?(?:\d+(?:[.,．]\d+)*|[.．]\d+)(?:[eE][+−-]?\d+)?(?: ?[%％‰])?)'
    rf'([{_STOPS}]?)|.')


def _caption_width(text):
    return sum(2 if unicodedata.east_asian_width(c) in 'WFA' else 1 for c in text)


def _caption_units(line, limit):
    # Keep a value with its ending punctuation when possible. Decimal points
    # and thousands separators are not sentence boundaries.
    for item in _CAPTION_UNIT.finditer(line):
        if not item[1] or _caption_width(item[0]) <= limit:
            yield item[0]
        elif item[2] and _caption_width(item[1]) <= limit:
            yield from item.groups()
        else:
            yield from item[0]


def _caption_chunks(units, limit):
    chunks, current, width = [], '', 0
    for unit in units:
        w = _caption_width(unit)
        if current and (width+w > limit or (width >= limit*.42 and current[-1] in _STOPS)):
            chunks.append(current.strip())
            current, width = '', 0
        if not current and unit == ' ':
            continue
        current += unit
        width += w
    if current:
        chunks.append(current.strip())
    return chunks


def captions(text, begin, end, limit):
    line = clean(text)
    need(line, '脚本有空段落')
    chunks = _caption_chunks(_caption_units(line, limit), limit)
    if end-begin < 30*len(chunks):
        # A forced break before a number must not invalidate a previously
        # usable time slot. Fall back to character wrapping, never faster cues.
        chunks = _caption_chunks(line, limit)
    need(end-begin >= 30*len(chunks), '字幕过密，请适当精简或调整该段节奏')
    for i, chunk in enumerate(chunks):
        yield (begin + round(i*(end-begin)/len(chunks)),
               begin + round((i+1)*(end-begin)/len(chunks)), chunk)


def path_data(value):
    # Only absolute SVG M L C Z paths; no markup, file references or scripts.
    need(isinstance(value,str) and len(value)<=4096 and
         re.fullmatch(r'[MLCZ0-9,\s.+\-]+', value), '图形仅支持绝对坐标 M/L/C/Z')
    tokens = re.findall(r'[MLCZ]|[+-]?(?:[0-9]*\.)?[0-9]+', value)
    need(tokens and tokens[0]=='M' and len(tokens)>=7, '无效图形')
    out = []
    while tokens:
        op = tokens.pop(0)
        need(op in ('M','L','C','Z'), '图形命令应为 M/L/C/Z')
        if op == 'Z':
            # Both ASS and the editable seed fill open contours implicitly.
            # SVG resumes drawing after Z at the last moveto, not the last
            # vertex. Keep that boundary without appending a trailing move.
            if tokens and tokens[0] in ('L','C'):
                out.extend(origin)
            continue
        coords = []
        while tokens and tokens[0] not in ('M','L','C','Z'):
            n = float(tokens.pop(0))
            need(math.isfinite(n) and abs(n)<=8192, '图形坐标越界')
            coords.append(str(round(n)))
        need(coords and len(coords) % (6 if op=='C' else 2)==0, '图形坐标须成对')
        if op=='M':
            origin = ['m',*coords[:2]]
            out.extend(origin)
            if len(coords)>2:
                out.extend(['l', *coords[2:]])
        else:
            out.extend(['l' if op=='L' else 'b', *coords])
    return ' '.join(out)


def timed(records, duration, *, continuous):
    need(isinstance(records, list) and 1<=len(records)<=64, '脚本和分镜须各含 1–64 段')
    last, ids = 0, set()
    for row in records:
        name = row['id']
        a,b = round(row['start_seconds']*100), round(row['end_seconds']*100)
        need(name and name not in ids and last <= a < b <= duration*100 and
             (not continuous or a==last), '时序重叠、缺口或重复编号：'+str(name))
        last = b
        ids.add(name)
        yield name,a,b
    need(not continuous or last==duration*100,'分镜应覆盖完整目标片长')


def frame_layers(layers, library, w, h, exact, *, on_figure=False):
    """Fit a shot as a group, never rescale objects independently or on every frame."""
    prepared, xs, ys = [], [], []
    for layer in layers:
        pos = layer['move']
        need(isinstance(pos,list) and len(pos)==4 and
             all(type(n) is int and abs(n)<=4096 for n in pos), 'move 需要四个整数坐标')
        need(sum(k in layer for k in ('use','path','label'))==1, '图层须选 use、path 或 label')
        art = None
        if 'label' in layer:
            # Keep authored callouts and objects in the same coordinate system.
            need(isinstance(layer['label'],str) and type(layer.get('size',86)) is int,'标注须为文字且字号为整数')
            if max(pos[1::2]) + layer.get('size',86) > h*.24:
                exact = True
        else:
            art = library.get(layer['use']) if 'use' in layer else path_data(layer['path'])
            need(art,'共享图形不存在')
            values = list(map(int,re.findall(r'-?\d+',art)))
            for axis, points in enumerate((xs,ys)):
                v = values[axis::2]
                points.extend((min(pos[axis::2])+min(v), max(pos[axis::2])+max(v)))
        prepared.append((layer,art))
    if on_figure:
        # Callouts use absolute coordinates so they stay aligned to the paper.
        for layer,art in prepared:
            yield layer,art,layer['move']
        return
    need(xs and max(xs)>min(xs) and max(ys)>min(ys),'镜头需要有面积的图形')
    scale = 1 if exact else min(.80*w/(max(xs)-min(xs)), .52*h/(max(ys)-min(ys)), 10)
    ox = w*.5-(min(xs)+max(xs))*scale/2
    oy = h*.52-(min(ys)+max(ys))*scale/2
    for layer,art in prepared:
        pos = layer['move']
        if not exact and art:
            pos = [round(n*scale + (ox if i%2==0 else oy)) for i,n in enumerate(pos)]
            art = re.sub(r'-?\d+',lambda m:str(round(int(m[0])*scale)),art)
        yield layer,art,pos


def figure_layout(shot, dims, w, h):
    """One fit shared by FFmpeg and the editable SVG; reserve the lower 15%."""
    if 'figureCrop' in shot:
        crop = shot['figureCrop']
        need(isinstance(crop,list) and len(crop)==4 and all(type(v) is int for v in crop),
             'figureCrop 应为原图 PNG 的 [左,上,宽,高] 整数像素')
        left,top,cw,ch = crop
        need(min(left,top)>=0 and min(cw,ch)>=2 and left+cw<=dims[0] and top+ch<=dims[1],
             f'figureCrop 超出 {dims[0]}×{dims[1]} 原图或太小；请核对图索引')
        dims = cw,ch
    box = shot.get('figureBox', [round(.05*w), round(.06*h), round(.90*w), round(.74*h)])
    need(isinstance(box,list) and len(box)==4 and all(type(v) is int for v in box),
         'figureBox 应为 [左,上,宽,高] 整数坐标')
    x,y,bw,bh = box
    need(min(x,y)>=0 and min(bw,bh)>=32 and x+bw<=w and y+bh<=h*.85,
         '论文图越界或遮挡底部字幕区')
    # Keep annotated plots stationary. Give a standalone figure a slow entrance.
    dy = 0 if shot.get('layers') else min(bh//12, h//80)
    scale = min(bw/dims[0], (bh-dy)/dims[1])
    fw,fh = [int(n*scale)//2*2 for n in dims]
    need(min(fw,fh)>=2, '论文图纵横比异常')
    return x+(bw-fw)//2, y+(bh-dy-fh)//2, fw, fh, dy


def instructions(sections, scenes, args):
    duration = args['duration']
    need(type(duration) is int and 5<=duration<=300, '预演仅支持 5–300 秒')
    need(args['format'] in SIZES,'请使用制作面板提供的尺寸')
    w,h = SIZES[args['format']]
    fs = 66 if w>=1800 else 52
    header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: {w}
PlayResY: {h}
WrapStyle: 2
ScaledBorderAndShadow: yes
YCbCr Matrix: TV.709
[V4+ Styles]
Format: Name,Fontname,Fontsize,PrimaryColour,SecondaryColour,OutlineColour,BackColour,Bold,Italic,Underline,StrikeOut,ScaleX,ScaleY,Spacing,Angle,BorderStyle,Outline,Shadow,Alignment,MarginL,MarginR,MarginV,Encoding
Style: Art,Noto Sans CJK SC,60,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,7,0,0,0,1
Style: Subs,Noto Sans CJK SC,{fs},&H00FFFFFF,&H00FFFFFF,&H20000000,&H50000000,-1,0,0,0,100,100,0,0,1,3,1,2,45,45,{round(h*.06)},1
[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    lines = [header]
    def emit(z,a,b,body,style='Art'):
        lines.append(f'Dialogue: {z},{stamp(a)},{stamp(b)},{style},,0,0,0,,{body}\n')

    shots = args.get('shots', [])
    need(isinstance(shots,list) and len(shots)==len(scenes),'每个分镜都需提供一份画面设计')
    symbols = args.get('symbols', {})
    need(isinstance(symbols, dict) and len(symbols)<=64, '共享图形上限 64')
    library = {key:path_data(value) for key,value in symbols.items()}
    designs = {s['id']:s for s in shots}

    def draw(shot,a,b):
        layers = shot.get('layers', [])
        paper = 'figure' in shot
        need(paper or not ('figureBox' in shot or 'figureCrop' in shot), 'figureBox / figureCrop 需要论文图 ID')
        need(isinstance(layers,list) and len(layers)<=32 and (paper or layers), '无图时需 1–32 层')
        # A label-only design has no geometry to fit. Include its position in
        # the same feedback as stationary shapes, rather than losing the ID.
        if not paper and not any('use' in layer or 'path' in layer for layer in layers):
            return False
        bg = rgb(shot['background'])
        # Validate each background on its own shot. An invalid first color
        # must not be reported as an error on every otherwise healthy shot.
        if not paper and shot['background'].upper()!=str(shots[0]['background']).upper():
            emit(0,a,b,r'{\pos(0,0)\p1\c'+bg+'}'+f'm 0 0 l {w} 0 {w} {h} 0 {h}')
        motion = False
        framed = frame_layers(layers, library, w, h, shot.get('exact',False), on_figure=paper)
        for i,(layer,art,pos) in enumerate(framed,1):
            color = rgb(layer['color'])
            move = r'\move(' + ','.join(map(str,pos)) + ')'
            if art:
                motion |= pos[:2]!=pos[2:] and color.upper()!=bg.upper()
                body = r'\p1}' + art
            else:
                label = clean(layer['label'])
                size = layer.get('size',86)
                need(type(size) is int and 18<=size<=220 and 0<len(label)<=80,'标注过长或字号超限')
                body = r'\fs' + str(size) + '}' + label
            emit(i,a,b,'{'+move+r'\c'+color+body)
        return paper or motion

    still = '缺少图形运动，无论文图时至少一个非背景色、有面积的图形须移动，仅移动标注不算'
    issues, failed = {}, []
    for number,(name,a,b) in enumerate(timed(scenes,duration,continuous=True),1):
        shot = designs.get(name)
        need(shot, '缺少镜头：'+name)
        # Only collect errors in this shot's pure drawing step. The full set
        # of IDs, shared symbols and approved timeline must remain valid.
        try:
            if draw(shot,a,b):
                continue
            reason = still
        except ValueError as exc:
            reason = str(exc)
        issues.setdefault(reason,[]).append(str(number))
        failed.append(name)
    if issues:
        message = '分镜顺序'+'；'.join('第 '+'、'.join(nums)+' 镜：'+reason for reason,nums in issues.items())
        ids = '，ID：'+json.dumps(failed,ensure_ascii=False)
        error = MissingMotion if len(issues)==1 and still in issues else ShotDesignError
        raise error(message+(ids if len(message)+len(ids)<=1100 else ''))

    clips = []
    for row,start,end,track in voice_windows(sections,args):
        if track:
            clips.append((start,track['file']))
        for a,b,caption in captions(row['text'],start,end,int(w*1.65/fs)):
            emit(64,a,b,caption,'Subs')
    return ''.join(lines),clips


def voice_windows(sections, args):
    """One approved clock for the draft, seeded refinement and independent voice blocks."""
    tracks = args.get('tracks') or {}
    for (_,start,end),row in zip(timed(sections,args['duration'],continuous=False),sections):
        key = row['id']
        track = None
        if args.get('needsAudio'):
            track = tracks.get(key)
            need(track and track.get('text')==row['text'].strip() and track.get('seconds',0)>0,
                 '缺少与脚本匹配的已验证云端配音：'+key)
            # Compare in seconds as in timing.js: 4.44 * 100 can exceed 444.
            length = math.floor(track['seconds']*100)
            if length/100 < track['seconds']:
                length += 1
            need(length<=end-start, f'配音超出已确认时段：{key}，需调整节奏，不自动截断')
            end = start+length
        yield row,start,end,track


def _figure_inputs(cmd, scenes, args, figures, offset):
    """Names, filters and timings are generated locally, never copied from PDF text."""
    w,h = SIZES[args['format']]
    draws = {shot['id']:shot for shot in args['shots']}
    streams = {}
    for n, key in enumerate(figures, offset):
        streams[key] = n
        cmd += ['-protocol_whitelist','file','-f','image2','-pattern_type','none',
                '-c:v','png','-i', key+'.png']
    filters = []
    src = '[0:v]'
    for i,(name,a,b) in enumerate(timed(scenes,args['duration'],continuous=True)):
        shot = draws[name]
        if 'figure' not in shot:
            continue
        key = shot['figure']
        x,y,fw,fh,dy = figure_layout(shot,figures[key][2],w,h)
        crop = ''
        if 'figureCrop' in shot:
            left,top,cw,ch = shot['figureCrop']  # validated in figure_layout
            crop = f'crop=w={cw}:h={ch}:x={left}:y={top}:exact=1,'
        active = f"enable='gte(t,{a/100})*lt(t,{b/100})'"
        bg = shot['background'][1:]  # rgb() validated this before building filters
        filters.extend([
            f'[{streams[key]}:v]{crop}scale={fw}:{fh}[img{i}]',
            f'{src}drawbox=w=iw:h=ih:c=0x{bg}:t=fill:{active}[bg{i}]',
            f"[bg{i}][img{i}]overlay=x={x}:y='{y}+{dy}*(t-{a/100})/{(b-a)/100}':{active}[v{i}]"
        ])
        src = f'[v{i}]'
    return filters+[src+'ass=story.ass[outv]']


def produce(project, sections, scenes, args, ffmpeg, run, output):
    from film_figures import selected
    art,clips = instructions(sections, scenes, args)
    figures = selected(project, args['shots'])
    duration=args['duration']
    w,h=SIZES[args['format']]
    background = args['shots'][0]['background'][1:]
    cmd=[ffmpeg,'-nostdin','-hide_banner','-v','error','-xerror','-f','lavfi','-i',
         f'color=c=0x{background}:s={w}x{h}:r=30:d={duration}']
    audio=[]
    for i,(start,filename) in enumerate(clips,1):
        f=checked(project/'assets/audio'/Path(filename).name)
        need(re.fullmatch(r'cloud-[a-f0-9]{28}\.mp3',f.name) and f.is_file() and
             filename==f.relative_to(project.parent.parent).as_posix(), '仅允许本项目缓存配音')
        cmd += ['-protocol_whitelist','file','-f','mp3','-i',f]
        audio.append(f'[{i}:a]aresample=48000,adelay={start*10}:all=1[a{i}]')
    if clips:
        inputs=''.join(f'[a{i}]' for i in range(1,len(clips)+1))
        # amix can lose timestamps as short inputs end. At this point delays
        # and padding are already PCM silence; clock the mix by sample count.
        audio.append(inputs+f'amix=inputs={len(clips)}:normalize=0,apad=whole_dur={duration},'
                     'asettb=1/sr,asetpts=N[vo]')
    if figures:
        video = _figure_inputs(cmd, scenes, args, figures, 1+len(clips))
        cmd += ['-filter_complex_threads','2','-filter_complex',';'.join(video+audio),'-map','[outv]']
    else:
        cmd += ['-filter_threads','2','-vf','ass=story.ass','-map','0:v']
        if clips:
            cmd += ['-filter_complex',';'.join(audio)]
    if clips:
        cmd += ['-map','[vo]','-c:a','aac','-b:a','192k']
    cmd += ['-c:v','libx264','-preset','veryfast','-threads','4','-crf','18',
            '-pix_fmt','yuv420p','-movflags','+faststart','-n',output]
    with tempfile.TemporaryDirectory() as tmp:
        (Path(tmp)/'story.ass').write_text(art, encoding='utf-8')
        for key,(_,data,_) in figures.items():
            (Path(tmp)/(key+'.png')).write_bytes(data)
        run(cmd, max(60, duration*2), Path(tmp))
    folder=checked(project/'artifacts/rough')
    write(folder/(output.stem+'.ass'),art.encode())
    return {key:entry['sha256'] for key,(entry,_,_) in figures.items()}
