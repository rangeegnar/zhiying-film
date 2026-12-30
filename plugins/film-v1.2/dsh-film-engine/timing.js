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
