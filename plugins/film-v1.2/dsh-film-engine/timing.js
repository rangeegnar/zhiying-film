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

// Track handles belong to a single live Film turn. After a restart the
// on-disk cache may still exist, but the new turn has not verified it yet.
export function draftTracks({voice,tracks}){
  if(!voice)return null
  if(tracks===undefined)throw new Error('本轮尚未核验配音。请先用 openmontage_voice 提交已确认的脚本分段，复用并核验缓存，再提交预演。不要为此改写镜头参数。')
  if(!Object.keys(tracks).length)throw new Error('本轮未获得有效配音。检查 openmontage_voice 返回的失败状态，若已阻塞请停止，不自动重试。')
  return tracks
}
