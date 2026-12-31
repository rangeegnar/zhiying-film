import {isIP} from 'node:net'
import {cleanId,isSpeech} from './saved.js'
import {credentialKey,isCredentialKeySegment,credentialRef,resolveCredentialRef} from '/opt/run/node_modules/@deepseek-ai/dsh-credentials/lib/index.js'

// Provider addresses and credential references only come from the active DSH profile.
// No endpoint, headers or credential values may be supplied by the browser or the agent.
const gateway='http://127.0.0.1:18783/v1'
const clean=x=>typeof x==='string'&&/^[\p{L}\p{N}._:@/+ -]{1,160}$/u.test(x)
const title=(s,fallback)=>typeof s==='string'&&s.length<100&&!/[\x00-\x1f]| · /.test(s)?s:fallback
export function providers(ctx){
  const configured=ctx.llm.listConfigurableProviders(),active=ctx.llm.listProviders()
  const settings=ctx.get('settings')?.describe?.({redactSecrets:true})??[]
  const result=[]
  for(const p of active){
    if(!clean(p.id))continue
    const meta=configured.find(r=>r.provider===p.id)
    let profile=settings.find(s=>s.ns===meta?.settingsNs)?.value
    for(const key of meta?.settingsPath||[])profile=profile?.[key]
    if(!profile)profile=settings.find(s=>s.ns==='llm-pi-ai')?.value?.providers?.[p.id]
    // The restricted mon5 ChatECNU gateway is the only loopback route supported here.
    const base=(profile?.baseURL||((p.id==='chatecnu')?gateway:profile&&meta?.defaultBaseURL)||'').replace(/\/+$/,'')
    if(!base)continue
    try{
      const url=new URL(base)
      if(url.username||url.password||url.search||url.hash)continue
      const local=base===gateway&&p.id==='chatecnu'
      if(!local&&(url.protocol!=='https:'||isIP(url.hostname)||url.hostname.includes(':')||!url.hostname.includes('.')||/(?:^|[.])(?:localhost|local|internal)[.]?$/i.test(url.hostname)))continue
      const isEcnu=local||url.hostname==='chat.ecnu.edu.cn'
      const ref=!local&&profile?.apiKeyEnv
      const request=async(path,init={},ms=6500)=>{
        const headers={Accept:'application/json',...init.headers}
        if(local&&process.env.FILM_NATIVE)headers.Authorization='Bearer '+process.env.CHATECNU_API_KEY
        if(!local){
          let key
          if(ref){
            key=await resolveCredentialRef(ctx,credentialRef(ref))
            if(!key)throw Error('credential')
          }else if(profile&&isCredentialKeySegment(p.id)&&meta?.settingsNs){
            const record=await ctx.get('credentials')?.readRecord?.(credentialKey('llm-pi-ai',p.id))
            if(record&&record.kind!=='api-key')throw Error('unsupported-auth')
            key=record?.key
          }
          if(key)headers.Authorization='Bearer '+key
        }
        return fetch(base+path,{...init,headers,redirect:'error',
          signal:init.signal?AbortSignal.any([init.signal,AbortSignal.timeout(ms)]):AbortSignal.timeout(ms)})
      }
      const name=title(p.name??meta?.displayName,p.id)
      result.push({id:p.id,name,request,isEcnu,base})
    }catch{}
  }
  return result
}
async function body(r,cap){
  if(!r.ok||!r.body||Number(r.headers.get('content-length'))>cap){await r.body?.cancel();throw Error('upstream')}
  const blocks=[];let bytes=0
  for await(const b of r.body){
    bytes+=b.byteLength
    if(bytes>cap)throw Error('large response')
    blocks.push(b)
  }
  return Buffer.concat(blocks)
}
// The settings snapshot is the only source of models and voices. Validate again
// at dispatch; only the actual MP3 synthesis may contact the selected endpoint.
export async function speechRoute(ctx,saved,provider,model,voice){
  const entry=saved.find(s=>s.provider===provider&&s.model===model)
  let item=entry?.voices?.find(v=>v.id===voice)
  if(!entry&&cleanId(voice)){
    // Native TTS rows need not have a duplicate entry in Film settings.
    const row=(await ctx.llm.listModels(provider)).find(m=>m.id===model)
    if(row&&isSpeech(row.id,row.name))item={id:voice,name:voice}
  }
  if(!item)throw Error('not configured')
  const p=providers(ctx).find(x=>x.id===provider)
  if(!p)throw Error('unavailable provider')
  return {provider,model,id:item.id,label:item.name,
    async synthesize(input,signal){
      const res=await p.request('/audio/speech',{method:'POST',headers:{'Content-Type':'application/json',Accept:'audio/mpeg'},
        body:JSON.stringify({model,voice:item.id,input,response_format:'mp3'}),signal},36000)
      return body(res,16*1024*1024)
    }}
}
