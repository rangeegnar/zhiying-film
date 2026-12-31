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
// DSH's general model schema has no TTS output modality. Explicit speech
// settings win; use model ID / display name only to classify untagged rows.
export function isSpeech(id,name=''){
 const match=s=>/(?:^|[-_/.:\s])(?:tts\d*|text[-_. ]?to[-_. ]?speech|speech(?:[-_. ]?synthesis)?|voice[-_. ]?synthesis)(?:$|[-_/.:\s])|语音合成|文字转语音/i.test(s)
 return match(id)||match(name)
}
export function forText(p,m,speech,name=''){
 if(speech.some(x=>x.provider===p&&x.model===m)||isSpeech(m,name))return false
 return !/(?:^|[-_/.:\s])(?:asr|stt|embedding[s]?|embed|re-?rank(?:er)?|whisper|image|music|dall-e)(?:$|[-_/.:\s])/i.test(m)
}
export function joinModels(groups,profiles,saved){
 const available=new Map(groups.map(g=>[g.id,g]))
 const voices=new Map(),texts=[]
 const ids=new Set([...available.keys(),...Object.keys(profiles)])
 for(const row of saved){
  if(ids.has(row.provider)&&validSpeech([row]))voices.set(routeKey(row.provider,row.model),row)
 }
 for(const provider of ids){
  const g=available.get(provider)
  const config=Object.hasOwn(profiles,provider)?profiles[provider]:null
  const providerName=config?.displayName||g?.name||provider
  const native=new Map((g?.models||[]).map(m=>[m.id,m]))
  // A saved explicit list replaces the provider defaults. Do not resurrect
  // deleted entries from the previous session catalog while it reloads.
  const models=config?.models?.length?config.models:[...native.values()]
  for(const m of models){
   if(!cleanId(m?.id))continue
   const model=m.id,name=m.name||native.get(model)?.name||model
   const key=routeKey(provider,model)
   const row={provider,providerName,model,name}
   if(voices.has(key)||isSpeech(model,name)){
    voices.set(key,{...row,voices:voices.get(key)?.voices||[]})
   }else if(forText(provider,model,[],name)){
    texts.push({...row,disabled:!native.has(model),reasoning:native.get(model)?.reasoning})
   }
  }
 }
 return {texts,speech:[...voices.values()]}
}
export function resolveSpeech(models,value){
 if(value==='无配音')return {valid:true}
 let parts
 try{parts=value.split('/').map(decodeURIComponent)}catch{return {valid:false}}
 if(parts.length!==3&&parts.length!==2)return {valid:false}
 const [provider,model,id]=parts.length===3?parts:[null,...parts]
 const matches=models.filter(s=>s.model===model&&(provider===null||s.provider===provider))
 const active=matches.length===1?matches[0]:null
 const voice=active?.voices.find(v=>v.id===id)
 return {active,voice,id,valid:!!active&&cleanId(id)&&(!active.voices.length||!!voice)}
}
// Keep the menu, draft and host on DSH's level IDs. The adapter owns wire values.
export function effortPlan(reasoning,mode,current){
 const levels=new Map()
 for(const item of reasoning?.efforts||[]){
  if(!cleanId(item?.id))continue
  const id=item.id
  const label=id==='off'?'关闭':cleanId(item.name)?item.name:id
  levels.set(id,{id:'推理/'+encodeURIComponent(id),label,level:id})
 }
 const enabled=id=>id!=='off'&&levels.has(id)
 const auto=[current,reasoning?.defaultEffort,...levels.keys()].find(enabled)
 const options=[...levels.values()]
 const items=auto?[{id:'自动推理',label:'自动开启（'+levels.get(auto).label+'）',level:auto},...options]:options
 // Older drafts used the unchecked switch to request session inheritance.
 if(mode==='跟随会话'){
  const inherited=levels.has(current)?current:reasoning?.defaultEffort
  items.push({id:mode,label:'跟随会话',level:levels.has(inherited)?inherited:undefined})
 }
 const selected=items.find(row=>row.id===mode)
 const valid=!!selected||(!auto&&mode==='自动推理')
 const effective=selected?.level
 return {items,valid,effective,enabled:!!auto,
  label:selected?.label||(valid?'模型未提供推理等级':'请重新选择推理等级'),
  display:levels.get(effective)?.label||'模型默认'}
}
// A Film-only preference. An explicit route always wins, including 'session'.
// Do not substitute a different provider when the preferred model disappears.
export function filmTextChoice(value,preference){
 const route=value||preference
 if(!route||route==='session')return null
 if(typeof route!=='string')throw Error('Invalid Film model')
 const parts=route.split('/')
 if(parts.length!==2||parts.some(x=>!x||x.length>768))throw Error('Invalid Film model')
 const [provider,model]=parts.map(decodeURIComponent)
 if(!cleanId(provider)||!cleanId(model))throw Error('Invalid Film model')
 return {provider,model}
}
