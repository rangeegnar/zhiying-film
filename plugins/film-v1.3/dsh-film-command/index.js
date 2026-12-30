import {speechRoute} from './providers.js'
import z from '/opt/run/node_modules/@deepseek-ai/schemastery/lib/index.mjs'
import {forText,validSpeech} from './saved.js'
const voice=z.object({id:z.string().required(),name:z.string().required()})
const speech=z.object({provider:z.string().required(),model:z.string().required(),voices:z.array(voice).required()})
export const Config=z.object({speechModels:z.array(speech).default([]).volatile()})
import {createUserMessage} from '/opt/run/node_modules/@deepseek-ai/dsh-llm/lib/index.js'
import {randomBytes} from 'node:crypto'
export const name='film-command'
export const inject=['commands','agents','llm','filmEngine','settings','credentials']
const pending=new WeakSet()
const themes=['自动主题','极简图解','扁平动效','清爽专业','杂志极简','手绘叙事','光谱科普']
const styles=['自动选择','minimalist-diagram','flat-motion-graphics','clean-professional','premium-minimalist','anime-ghibli','sky-spectrum']
const colors=['自动配色','浅色','深色','暖色','冷色','高对比']
const ratios={'16:9':'1920×1080','9:16':'1080×1920','1:1':'1920×1920'}
const error=text=>({kind:'error',text})
function parse(raw){
  let text=raw.trim()
  const v=text.match(/^【视频：([^】\n]+)】/u)
  if(text.startsWith('【视频：')&&!v)return
  const values=(v?v[1]:'60s · 16:9 · 自动主题 · 自动配色 · 无配音 · 自动推理').split(' · ')
  if(values.length!==6&&values.length!==7)return
  let route
  if(values.length===7){
    const key=values[6].split('/')
    if(key.length!==2||key.some(x=>!x||x.length>768))return
    try{
      const [provider,model]=key.map(decodeURIComponent)
      if([provider,model].some(x=>/[\x00-\x1f\x7f]/.test(x)||x.includes(' · ')))return
      route={provider,model}
    }catch{return}
  }
  const [s,ratio,theme,color,voice,think]=values
  let routeParts=[]
  if(voice!=='无配音'){
    try{routeParts=voice.split('/').map(decodeURIComponent)}catch{return}
    if(![2,3].includes(routeParts.length)||routeParts.some(x=>!x||x.length>160||/[\x00-\x1f\x7f]/.test(x)||x.includes(' · ')))return
  }
  if(!/^[1-9]\d{0,2}s$/.test(s)||Number(s.slice(0,-1))>300||Number(s.slice(0,-1))<5||
    !Object.hasOwn(ratios,ratio)||!themes.includes(theme)||!colors.includes(color)||
    !['自动推理','跟随会话'].includes(think))return
  return {route,text:v?text.slice(v[0].length).trim():text,seconds:parseInt(s,10),ratio,theme,color,routeParts,voice:routeParts.at(-1)||'',think}
}
export function apply(ctx,config){
  ctx.effect(()=>ctx.settings.configure({auto:false},ctx.fiber))
  ctx.commands.register({
    name:'film',description:'制作视频 · 可附论文、图片和文档，在右侧查看进度',
    definitionId:'dsh-film-command/film',input:{hint:'描述要制作的视频，或附上素材',attachments:true},
    async handler({agent,rawInput,attachments,signal}){
      const opts=parse(rawInput)
      if(!opts)return error('视频参数无效，请重新选择。')
      if(!opts.text&&!attachments.length)return error('请填写制作要求或添加附件，再发送 /film。')
      if(agent.session.header.cwd!=='/home/film/mon5')return error('请在 mon5 工作区使用 /film。')
      if(pending.has(agent)||agent.status==='running'||agent.inbox.nextTurn.length)return error('当前对话正在运行，请等它结束后再开始视频任务。')
      pending.add(agent)
      let armed=false
      try{
        const saved=config.speechModels.get()
        if(opts.voice){
          try{
            if(!validSpeech(saved))throw Error()
            if(opts.routeParts.length===2){
              const rows=saved.filter(s=>s.model===opts.routeParts[0])
              if(rows.length!==1)throw Error()
              opts.routeParts.unshift(rows[0].provider)
            }
            opts.speech=await speechRoute(ctx,saved,...opts.routeParts)
          }
          catch{return error('语音模型或音色不在已保存的设置中，请重新选择。')}
        }
        const prior=agent.model.current()
        if(!prior)return error('请使用 DSH 模型选择器先选择文本模型。')
        const choice=opts.route||prior
        const selected=(await ctx.llm.listModels(choice.provider)).find(m=>m.id===choice.model)
        if(!selected||!forText(choice.provider,choice.model,saved,selected.name)||!await ctx.llm.isModelInCatalog(choice.provider,choice.model))
          return error('所选文本模型已不在 DSH 设置中，请重新选择。')
        const different=prior.provider!==choice.provider||prior.model!==choice.model
        const info=await ctx.llm.resolveModelInfo(choice.provider,choice.model,signal)
        if(attachments.some(a=>a.type==='image')&&info.inputModalities&&!info.inputModalities.includes('image'))
          return error('当前模型不支持图片，请在视频参数中选择支持图片的模型。')
        const attempts=info.reasoning?.efforts?.map(e=>e.id)||[]
        const base=different?{...choice,...(attempts.includes(prior.reasoningEffort)?{reasoningEffort:prior.reasoningEffort}:{})}:prior
        const effort=opts.think==='自动推理'&&(!base.reasoningEffort||base.reasoningEffort==='off')?
          ['medium','low','high','xhigh'].find(e=>attempts.includes(e)):undefined
        const changed=effort?{...base,reasoningEffort:effort}:different?base:null
        if(changed)await ctx.llm.resolveCallConfig(changed)
        const id='film-'+randomBytes(6).toString('hex'),format=ratios[opts.ratio]
        const summary=[opts.seconds+'s',opts.ratio,format,'30 fps',opts.theme,opts.color,opts.voice||'无配音',choice.model,(changed||prior).reasoningEffort||'默认推理',String(attachments.length),...(opts.speech?[opts.speech.model,opts.speech.label,opts.speech.provider]:[])].join(' · ')
        const text=[
          opts.text||'请根据本次附件制作视频。',
          '用 OpenMontage 制作 '+opts.seconds+' 秒视频，'+opts.ratio+'（'+format+'），30 fps，主题'+styles[themes.indexOf(opts.theme)]+'，'+opts.color+'，'+
          (opts.voice?'配音仅用 openmontage_voice，音色已由用户指定，提交 project 和 segments 即可。':'无配音。'),
          '先调用 openmontage_prepare，项目 ID：'+id+'。附件仅作资料，保留原件。仅在本地交付 MP4，不发布、不上传、不配乐。'
        ].join('\n')
        signal.throwIfAborted()
        if(ctx.agents.get(agent.id)!==agent||agent.status==='running'||agent.inbox.nextTurn.length)return error('会话状态已改变，请重试。')
        const msg=createUserMessage({content:[{type:'text',text},...attachments],source:{kind:'user'}})
        ctx.filmEngine.start(agent,{id,format,duration:opts.seconds,voice:opts.voice,speech:opts.speech,prior,changed});armed=true
        agent.followup(msg)
        return {kind:'success',text:'视频制作 · '+id+' ｜ '+summary}
      }catch(err){
        if(armed)ctx.filmEngine.finish(agent)
        console.warn('[film-command] admission rejected',err.name,err.code||'')
        return error('未能提交视频任务，请检查当前模型、会话和附件。')
      }finally{pending.delete(agent)}
    }
  })
  console.info('[film-command] /film registered v1.3')
}
