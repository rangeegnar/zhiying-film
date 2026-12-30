// Both host and UI use the same locally saved model and voice IDs.
export const speechNs='film-command-v13'
export const cleanId=s=>typeof s==='string'&&s.length>0&&s.length<=160&&s.trim()===s&&!/[\x00-\x1f\x7f】]/.test(s)&&!s.includes(' · ')
export const routeKey=(p,m)=>JSON.stringify([p,m])
export function validSpeech(list){
 const seen=new Set()
 return Array.isArray(list)&&list.length<=100&&list.every(s=>{
  if(!s||!cleanId(s.provider)||!cleanId(s.model)||!Array.isArray(s.voices)||!s.voices.length||s.voices.length>600)return false
  const k=routeKey(s.provider,s.model)
  if(seen.has(k))return false
  seen.add(k)
  return s.voices.every(v=>v&&cleanId(v.id)&&cleanId(v.name))&&new Set(s.voices.map(v=>v.id)).size===s.voices.length
 })
}
export function forText(p,m,speech){
 if(speech.some(x=>x.provider===p&&x.model===m))return false
 return !/(?:^|[-_/.:\s])(?:tts|asr|text.to.speech|speech.synthesis|embedding[s]?|embed|re-?rank(?:er)?|whisper|gpt-image|ecnu-image|ecnu-music|dall-e)(?:$|[-_/.:\s])/i.test(m)
}
