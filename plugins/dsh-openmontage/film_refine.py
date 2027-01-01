"""Preserve the approved timeline; the director can replace any or all artwork."""
from html import escape
import hashlib
import json
import os
from pathlib import Path
import re

from film_artifacts import checked, read, write, encode
from film_draft import SIZES, figure_layout, frame_layers, path_data, instructions, need


def fingerprint(sections, scenes):
    return hashlib.sha256(json.dumps([sections,scenes], sort_keys=True).encode()).hexdigest()


def build(sections, scenes, args, *, figures=None, rebuild=frozenset(), frames=None):
    """Every part derives from the approved script or actual motion data."""
    w,h = SIZES[args['format']]
    art,clips = instructions(sections, scenes, args)
    duration = args['duration']
    out = {}
    out['layout'] = f"""<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8"/>
<style>body{{margin:0;font-family:'Noto Sans CJK SC',sans-serif}}
#film{{position:relative;overflow:hidden;width:{w}px;height:{h}px;background:{args['shots'][0]['background']}}}
.shot{{position:absolute;inset:0;width:100%;height:100%}}
.sub{{position:absolute;width:92%;left:4%;bottom:6%;color:white;text-shadow:0 2px 5px #000,0 0 4px #000;
text-align:center;font-size:{54 if w>1200 else 42}px;font-weight:600;z-index:20}}
"""
    out['look'] = ''
    out['player'] = f"""</style><script src="gsap.min.js"></script></head><body>
<div id="film" data-composition-id="root" data-start="0" data-duration="{duration}" data-width="{w}" data-height="{h}">
"""
    symbols = {key:path_data(v) for key,v in args.get('symbols',{}).items()}
    shots = {x['id']:x for x in args['shots']}
    for i,scene in enumerate(scenes,1):
        a,b = scene['start_seconds'],scene['end_seconds']
        shot = shots[scene['id']]
        frame = (f'<svg class="shot clip" id="s{i}" viewBox="0 0 {w} {h}" data-start="{a}" '
                 f'data-duration="{b-a:.4f}" data-track-index="1" xmlns="http://www.w3.org/2000/svg">')
        if i in rebuild:
            # Only the timed container survives. Don't hide old layers under the new ones.
            out[f'scene{i}'] = frame+'\n'
            out[f'rebuild{i}'] = ''
            out[f'end{i}'] = '</svg>\n'
            continue
        if frames is not None:
            # Only this generated opening tag survives a later whole-shot rebuild.
            frames[f'scene{i}'] = len(frame)+1
        content = [frame, f'<rect width="{w}" height="{h}" fill="{shot["background"]}"/>']
        if 'figure' in shot:
            key = shot['figure']
            need(figures and key in figures, '缺少已核验的论文图')
            dims = figures[key][2]
            x,y,fw,fh,dy = figure_layout(shot, dims, w,h)
            if 'figureCrop' in shot:
                # Same verified PNG; the viewport, not the asset, changes per shot.
                view = ' '.join(map(str,shot['figureCrop']))
                image = (f'<svg width="{fw}" height="{fh}" viewBox="{view}" '
                         f'overflow="hidden" preserveAspectRatio="none">'
                         f'<image href="{key}.png" width="{dims[0]}" height="{dims[1]}"/></svg>')
            else:
                image = (f'<image href="{key}.png" width="{fw}" height="{fh}" '
                         f'preserveAspectRatio="xMidYMid meet"/>')
            content.append(f'<g id="s{i}figure" data-move="{x} {y} {x} {y+dy}">{image}</g>')
        layers=frame_layers(shot.get('layers',[]),symbols,w,h,shot.get('exact',False),
                            on_figure='figure' in shot)
        for n,(layer,shape,pos) in enumerate(layers,1):
            x,y,x2,y2 = pos
            content.append(f'<g id="s{i}l{n}" fill="{layer["color"]}" data-move="{x} {y} {x2} {y2}">')
            if shape:
                # ASS and SVG have different curve commands; paths were validated as absolute.
                content.append('<path d="'+shape.translate(str.maketrans('mlb','MLC'))+'"/>')
            else:
                size = layer.get('size',86)
                content.append(f'<text y="{size}" font-size="{size}">{escape(layer["label"])}</text>')
            content.append('</g>')
        out[f'scene{i}']='\n'.join(content)+'\n'
        out[f'detail{i}']=''
        out[f'end{i}']='</svg>\n'
    subs=[]
    def seconds(tc):
        h,m,s=tc.split(':')
        return int(h)*3600+int(m)*60+float(s)
    for line in art.splitlines():
        if line.startswith('Dialogue: 64,'):
            _,a,b,_,_,_,_,_,_,text=line.split(',',9)
            subs.append(f'<div class="sub clip" id="sub{len(subs)}" data-start="{seconds(a):.3f}" '
                        f'data-duration="{seconds(b)-seconds(a):.3f}" data-track-index="2">{escape(text)}</div>')
    out['captions']='\n'.join(subs)+'\n'
    out['voice']=voice_markup(sections,args,clips)
    out['timeline']="""<script>
window.__timelines=window.__timelines||{};
const tl=gsap.timeline({paused:true});
for(const clip of document.querySelectorAll('.clip')){
  const t=Number(clip.dataset.start),d=Number(clip.dataset.duration);
  tl.set(clip,{autoAlpha:0},0).set(clip,{autoAlpha:1},t).set(clip,{autoAlpha:0},t+d);
  for(const layer of clip.querySelectorAll('[data-move]')){
    const [x,y,endX,endY]=layer.dataset.move.split(' ').map(Number);
    tl.fromTo(layer,{x,y},{x:endX,y:endY,ease:'none',duration:d,immediateRender:false},t);
  }
}
"""
    out['motion']=''
    out['footer']="\nwindow.__timelines.root=tl;</script></div></body></html>"
    return out, clips


def voice_markup(sections,args,clips):
    return ''.join(
        f'<audio id="vo{i}" src="{Path(file).name}" data-start="{t/100:.3f}" '
        f'data-duration="{args["tracks"][sections[i]["id"]]["seconds"]:.3f}" data-track-index="3"></audio>\n'
        for i,(t,file) in enumerate(clips))


def motion_binding(item, motion):
    # Detect a swapped or damaged pending file, even for identical approvals.
    return hashlib.sha256(encode([item['name'], item['sha256'], motion])).hexdigest()


def save_motion(project,name,sections,scenes,args,figures=None,*,archive=None):
    folder=project/'artifacts/rough'
    path=folder/(name+'.json')
    chosen={k:args[k] for k in ('format','duration','shots','symbols','needsAudio') if k in args}
    if figures:
        chosen['figureHashes'] = figures
    tracks={}
    hashes={}
    if args.get('needsAudio'):
        for s in sections:
            file=args['tracks'][s['id']]
            tracks[s['id']]={k:file[k] for k in ('text','seconds','file')}
            audio=checked(project/'assets/audio'/Path(file['file']).name)
            hashes[audio.name]=hashlib.sha256(audio.read_bytes()).hexdigest()
    chosen.update(tracks=tracks,audioHashes=hashes,approvalKey=fingerprint(sections,scenes))
    if archive is not None:
        chosen['archiveBinding']=motion_binding(archive,chosen)
    if read(path) is None:
        write(path,encode(chosen))
    return path


def seed(project, request):
    from film_draft import approved
    from workflow import BIN, LIBRARY
    # A seed must never reset a user's edited index or new block revisions.
    dest=checked(project/'hyperframes')
    need(not read(project/'.film-drafts/assembly.json') and not checked(dest/'index.html').exists(),
         '已有编排。保留现有内容，省略 fromRough，沿用上次返回的 revision 只提交变动块')
    name=request['fromRough']
    need(re.fullmatch(r'rough-v[1-9][0-9]*\.mp4',name) and
         checked(LIBRARY/project.name/name).is_file(),'需要现有初稿文件名')
    raw=read(project/'artifacts/rough'/(name+'.json'))
    need(raw,'没有匹配的运动数据')
    args=json.loads(raw)
    sections,scenes=approved(project)
    return install(project,request,args,sections,scenes,BIN)


def install(project,request,args,sections,scenes,bin_dir):
    from film_assemble import assemble
    from film_figures import selected
    name=request['fromRough']
    dest=checked(project/'hyperframes')
    need(args['approvalKey']==fingerprint(sections,scenes),'分镜或脚本已变化，须重新核对初稿')
    names = {b['id'] for b in request['blocks']}
    rebuild = {i for i in range(1,len(scenes)+1) if f'rebuild{i}' in names}
    keep = {s['id'] for i,s in enumerate(scenes,1) if i not in rebuild}
    figures = selected(project, (s for s in args['shots'] if s['id'] in keep))
    for key,(entry,_,_) in figures.items():
        need(args.get('figureHashes',{}).get(key)==entry['sha256'], '初稿引用的论文图已变化')
    frames={}
    parts,clips=build(sections,scenes,args,figures=figures,rebuild=rebuild,frames=frames)
    changed={}
    for block in request['blocks']:
        key=block['id']
        need(key in parts and re.fullmatch(r'look|motion|(?:detail|rebuild)[1-9][0-9]*',key)
             and key not in changed and isinstance(block.get('source'),str) and block['source'].strip(),
             '初次用 look、motion、detailN 或 rebuildN。同一镜不能既增强又重构')
        # Preserve rows and slots. Initial and revised blocks share the same expander.
        changed[key]=block
    need(changed,'请补充本片独有的精修内容')
    # Use the exact GSAP runtime shipped with the installed HyperFrames CLI.
    cli=Path(os.environ.get('FILM_HYPERFRAMES',bin_dir/'hyperframes')).resolve()
    candidates=[p/'dist/vendor/npm' for p in cli.parents if p.name=='hyperframes']
    vendors=sorted(p for base in candidates for p in base.glob('gsap@*/dist/gsap.min.js'))
    need(vendors,'未发现本地 HyperFrames 依赖，请使用常规编排')
    copy_once(vendors[-1].read_bytes(),dest/'gsap.min.js')
    audio_hashes=stage_voice(project,clips,args['audioHashes']) if clips else {}
    result=assemble(project,dict(blocks=[changed.get(k,dict(id=k,source=v)) for k,v in parts.items()],
                                 figureIds=request.get('figureIds',[]),draft=request.get('draft') is True),
                    inherited=figures,rough_frames=frames,audio_hashes=audio_hashes)
    return dict(result,base=name,editable=list(parts),changed=sorted(changed),rebuilt=sorted(rebuild),
                next_step='续编不再传 fromRough。只传当前 revision 和变动块；可逐镜用 draft=true 暂存，最后一批去掉 draft。')


def copy_once(data, target):
    if checked(target).exists():
        need(target.is_file() and target.stat().st_size==len(data) and target.read_bytes()==data,
             '编排中存在同名不同内容的素材，保留原件')
    else:
        from workflow import output
        output(target,data)


def stage_voice(project,clips,hashes):
    pins={}
    for _,filename in clips:
        source=checked(project/'assets/audio'/Path(filename).name)
        need(re.fullmatch(r'cloud-[a-f0-9]{28}\.mp3',source.name),'非法配音素材')
        if source.name in pins:
            continue
        need(source.is_file() and 0 < source.stat().st_size <= 16*1024*1024,'本项目配音缺失或大小异常')
        data=source.read_bytes()
        need(hashlib.sha256(data).hexdigest()==hashes.get(source.name),'已确认的音频发生变化')
        copy_once(data,project/'hyperframes'/source.name)
        pins[source.name]=hashes[source.name]
    return pins


def voice_block(project,args):
    from film_draft import approved, voice_windows
    need(args.get('needsAudio') is True and not args.get('fromRough'),'请使用本轮已确认的配音')
    sections,_=approved(project)
    clips,hashes=[],{}
    for _,start,_,track in voice_windows(sections,args):
        name=Path(track['file']).name
        need(track['file']==f'projects/{project.name}/assets/audio/{name}','仅允许本项目缓存配音')
        clips.append((start,track['file']))
        hashes[name]=track.get('sha256')
    return voice_markup(sections,args,clips),stage_voice(project,clips,hashes)
