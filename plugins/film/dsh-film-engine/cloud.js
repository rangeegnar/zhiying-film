// The only audio bytes accepted here come from the selected cloud provider.
// Local ffprobe validates the returned file; there is no on-device voice engine.
import {voiceTiming,validVoiceSegment,voiceBatchSize,voiceBatchRule} from './timing.js'
import {defineTool} from '/opt/run/node_modules/@deepseek-ai/dsh-tools/lib/index.js'
import {mkdir,realpath,writeFile,rename,unlink,stat} from 'node:fs/promises'
import {createHash,randomUUID} from 'node:crypto'
import {execFile} from 'node:child_process'
import {promisify} from 'node:util'
import {join,relative} from 'node:path'
const run=promisify(execFile),root=process.env.FILM_ENGINE_ROOT
export function voiceTool(){
  return defineTool({name:'openmontage_voice',description:'按本次用户已选定的云端音色，为确认的脚本合成 MP3。'+voiceBatchRule+'音色不可由工具更换。blocked 时停止，不自动重试。',timeoutMs:190000,
    parameters:{project:{type:'string',required:true},segments:{type:'array',required:true,items:{type:'object',additionalProperties:false,properties:{
      id:{type:'string',required:true},text:{type:'string',required:true},retake:{type:'boolean'}}}}},
    output:{schema:{type:'json'},render:(_args,value)=>[{type:'text',text:JSON.stringify(value)}]},
    execute:async()=>{throw Error('Missing film context')}})
}
async function verify(path,signal){
  if(await realpath(path)!==path)throw Error()
  const result=await run(process.env.HYPERFRAMES_FFPROBE_PATH||join(root,'.local-setup/bin/ffprobe'),['-v','error','-protocol_whitelist','file','-f','mp3','-show_entries','stream=codec_name:format=duration','-of','json',path],{timeout:6500,signal,windowsHide:true})
  const d=JSON.parse(result.stdout),n=Number(d.format?.duration)
  if(!d.streams?.some(x=>x.codec_name==='mp3')||!Number.isFinite(n)||n<=0)throw Error('invalid MP3')
  return +n.toFixed(3)
}
export async function speak(cfg,args,signal){
  const route=cfg.speech,seq=args.segments
  if(!route||!/^film-[0-9a-f]{12}$/.test(cfg.id)||!Array.isArray(seq)||!seq.length||seq.length>voiceBatchSize)throw Error('配音未启用或段落数量无效')
  const seen=new Set(),queue=new Map(),jobs=[]
  for(const s of seq){
    const text=typeof s.text==='string'?s.text.trim():''
    if(!validVoiceSegment(s)||seen.has(s.id))throw Error('请检查配音段落 ID 和字数。')
    seen.add(s.id)
    const key=createHash('sha256').update(JSON.stringify([route.provider,route.model,route.id,text,s.retake?randomUUID():''])).digest('hex').slice(0,28)
    queue.set(key,text);jobs.push({id:s.id,key})
  }
  const project=join(root,'projects',cfg.id)
  if(await realpath(project)!==project||!(await stat(project+'/.dsh-openmontage')).isFile())throw Error('请先准备视频项目。')
  let dir=project
  for(const seg of ['assets','audio']){
    dir=join(dir,seg)
    await mkdir(dir,{mode:0o700}).catch(e=>{if(e.code!=='EEXIST')throw e})
    if(await realpath(dir)!==dir)throw Error('无效音轨目录')
  }
  const pending=[...queue],results=new Map();let blocked=false
  async function worker(){
    while(pending.length&&!blocked){
      signal?.throwIfAborted()
      const [key,text]=pending.shift()
      const path=join(dir,'cloud-'+key+'.mp3'),tmp=join(dir,'.'+randomUUID()+'.part')
      try{
        const exists=await stat(path).then(()=>true,e=>{if(e.code==='ENOENT')return false;throw e})
        let seconds
        if(exists)seconds=await verify(path,signal)
        else{
          const bytes=await route.synthesize(text,signal)
          signal?.throwIfAborted()
          if(bytes.length<65||bytes.length>16777216)throw Error()
          await writeFile(tmp,bytes,{mode:0o600,flag:'wx'})
          seconds=await verify(tmp,signal)
          signal?.throwIfAborted()
          await rename(tmp,path)
        }
        results.set(key,{status:exists?'cached':'generated',file:relative(root,path).replaceAll('\\','/'),seconds})
      }catch{
        await unlink(tmp).catch(()=>{})
        signal?.throwIfAborted()
        blocked=true
        results.set(key,{status:'failed',error:'云端配音失败或返回的音频无效，未切换引擎。'})
      }
    }
  }
  await Promise.all([worker(),worker()])
  const segments=jobs.map(({id,key})=>({id,...(results.get(key)||{status:'skipped'})}))
  return {blocked,unique:queue.size,segments,...(blocked||cfg.voiceSlots?{}:voiceTiming(segments,cfg.duration))}
}
