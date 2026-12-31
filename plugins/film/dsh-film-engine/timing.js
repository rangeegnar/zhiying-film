// Derive a cue sheet only from verified durations. No rate changes or padding.
export function voiceTiming(segments, target){
  if(!segments.length || segments.some(s=>!Number.isFinite(s.seconds)||s.seconds<=0))return {}
  let ms=0
  const cues=segments.map(({id,seconds})=>{
    const startMs=ms
    ms+=Math.round(seconds*1000)
    return {id,startMs,endMs:ms}
  })
  return {timing:{cues,totalMs:ms,remainingMs:Math.round(target*1000)-ms,
    note:'无间隔基准，剩余时间留给停顿和首尾。负值表示超长，需主动调整后复核，不裁掉语句。'}}
}

// Compare each cloud measurement with its own time slot. This is a report
// only: the agent owns all text, retiming, revisions and review decisions.
export function slotReport(segments, windows){
  if(!Array.isArray(windows)||!windows.length)return {}
  const slots=new Map(windows.map(w=>[w.id,w]))
  const seen=new Set(),conflicts=[]
  for(const {id,seconds} of segments){
    const slot=slots.get(id)
    seen.add(id)
    if(!slot){conflicts.push({id,reason:'unknown_id'});continue}
    if(!Number.isFinite(seconds)||seconds<=0)continue
    const measuredMs=Math.ceil(seconds*100)*10
    const overMs=measuredMs-(slot.endMs-slot.startMs)
    if(overMs>0)conflicts.push({id,reason:'overrun',overMs,measuredMs,startMs:slot.startMs,endMs:slot.endMs})
  }
  const missing=[...slots.keys()].filter(k=>!seen.has(k))
  return {slotCheck:{conflicts,notMeasuredThisCall:missing,
    note:'按最近保存的脚本分段检查，不代表审批。总时长有余量不等于每段均合适。未改动任何内容或时间。'}}
}

// Match the provider's per-segment contract. Its batch limit does not constrain
// the number of approved slots, because a script can be measured in parts.
export function validVoiceSegment({id,text}){
  return typeof id==='string'&&/^[A-Za-z0-9_-]{1,42}$/.test(id)&&
    typeof text==='string'&&text.trim().length>0&&text.trim().length<=1500
}

// Use only the approved snapshot's already-rounded centisecond grid and the
// submitted duration, not the editable script's declared length.
export function voiceScriptIssue({pipeline,voiceSlots:slots,duration}){
  if(pipeline!=='animated-explainer'||!Array.isArray(slots))return
  const revise='。请在分镜前用 openmontage_patch 和新 review 复审脚本，再用 openmontage_voice 复核。'
  if(!slots.length||slots.length>64)return '配音脚本须有 1–64 段'+revise
  const ids=new Set()
  let last=0
  for(const [i,slot] of slots.entries()){
    if(!validVoiceSegment(slot)||ids.has(slot.id))
      return '第 '+(i+1)+' 段需唯一的 1–42 位英文、数字、下划线或连字符 ID，正文 1–1500 字'+revise
    ids.add(slot.id)
    const {startMs:a,endMs:b}=slot
    if(!Number.isSafeInteger(a)||!Number.isSafeInteger(b)||a%10||b%10||
       !Number.isFinite(duration)||a<last||a>=b||b>duration*1000)
      return '第 '+(i+1)+' 段时序无效：按厘秒顺序排列，允许停顿，不可重叠或超出目标片长'+revise
    last=b
  }
}

// The caller cannot author a measurement. Collect partial calls only within
// one approved script and keep the cloud cache available for unchanged text.
export async function measureVoice(cfg,params,signal,speak){
  const stamp=cfg.scriptStamp,slots=cfg.voiceSlots
  if(cfg.pipeline==='animated-explainer'){
    if(!stamp||!slots?.length)throw Error('缺少已确认的脚本分段，不能配音。')
    for(const {id,text} of params.segments){
      if(!slots.some(s=>s.id===id&&s.text===text.trim()))
        throw Error('配音 ID 和原文须与已确认的脚本一致，请核对 '+id)
    }
  }
  if(cfg.measuring)throw Error('当前配音仍在核验，请等待结果。')
  cfg.measuring=true
  try{
    const out=await speak(cfg,params,signal)
    if(stamp!==cfg.scriptStamp||slots!==cfg.voiceSlots)throw Error('脚本已变更，请重新调用 openmontage_voice。')
    cfg.tracks??=Object.create(null)
    for(const [i,seg] of out.segments.entries()){
      delete cfg.tracks[seg.id]
      if(seg.file)cfg.tracks[seg.id]={...seg,text:params.segments[i].text.trim()}
    }
    return {...out,...slotReport(out.segments,slots||cfg.windows)}
  }finally{cfg.measuring=false}
}

export function requireVoiceFit(cfg){
  const slots=cfg.voiceSlots
  if(cfg.measuring||!cfg.scriptStamp||!Array.isArray(slots))
    throw Error('请先用 openmontage_voice 核验已确认脚本的全部分段。')
  const issue=voiceScriptIssue(cfg)
  if(issue)throw Error(issue)
  const tracks=slots.map(s=>cfg.tracks?.[s.id])
  const missing=slots.filter((s,i)=>{
    const t=tracks[i]
    return !t?.file||t.id!==s.id||t.text!==s.text||!Number.isFinite(t.seconds)||t.seconds<=0
  })
  if(missing.length)throw Error('分镜前请用 openmontage_voice 核验当前脚本：'+missing.map(s=>s.id).join('、'))
  const {conflicts}=slotReport(tracks,slots).slotCheck
  if(conflicts.length)throw Error('配音超时：'+conflicts.map(s=>s.id+' 超出 '+s.overMs+'ms').join('、')+
    '。请修订脚本或时码，重新审批后用 openmontage_voice 复核。')
}

// Track handles belong to a single live Film turn. After a restart the
// on-disk cache may still exist, but the new turn has not verified it yet.
export function draftTracks({voice,tracks}){
  if(!voice)return null
  if(tracks===undefined)throw new Error('本轮尚未核验配音。请先用 openmontage_voice 提交已确认的脚本分段，复用并核验缓存，再提交预演。不要为此改写镜头参数。')
  if(!Object.keys(tracks).length)throw new Error('本轮未获得有效配音。检查 openmontage_voice 返回的失败状态，若已阻塞请停止，不自动重试。')
  return tracks
}
