import {execFile} from 'node:child_process'
import {fileURLToPath} from 'node:url'
import {join} from 'node:path'
import {requireVoiceFit,voiceScriptIssue} from './timing.js'

const adapter=fileURLToPath(new URL('./approval.py',import.meta.url))
const labels={research:'研究',proposal:'视觉方案',script:'脚本',scene_plan:'分镜',assets:'素材',edit:'剪辑',compose:'成片终审'}
const accept='确认并继续',reject='停止本次制作'

export function modeRule(mode){
  if(mode==='全自动制作')return '本项目为全自动制作。用户在提交时仅预授权本项目按完整流程推进。Film 自动记录 approval_policy，在每个阶段校验和自审通过后处理确认；不要再次征求逐阶段许可。'
  if(mode==='人工确认')return '本项目为人工确认。Film 在每个必要节点展示确认卡，等待用户选择。事先准备好真实、清晰的审查摘要，不能自行推断同意。'
  throw Error('缺少有效的 Film 制作模式')
}

// The worker receives only trusted run state plus stage/summary, never tool-supplied authority.
function worker(cfg,params,signal){
  signal.throwIfAborted()
  return new Promise((resolve,reject)=>{
    const root=process.env.FILM_ENGINE_ROOT
    const child=execFile(process.env.FILM_PYTHON||join(root,'.venv/bin/python'),['-I','-B','-X','utf8',adapter],
      {cwd:root,signal,windowsHide:true,timeout:30000,maxBuffer:1024*1024},(error,stdout)=>{
        if(error)return reject(Error('Film 检查点服务暂不可用'))
        let value
        try{value=JSON.parse(stdout)}catch{return reject(Error('检查点服务返回异常'))}
        if(value.error)return reject(Error(value.error))
        resolve(value)
      })
    child.stdin.on('error',()=>{})
    child.stdin.end(JSON.stringify({...params,project:cfg.id,pipeline:cfg.pipeline,owner:cfg.owner,mode:cfg.mode==='全自动制作'?'auto':'manual'}))
  })
}

export async function initialize(cfg,exec){
  modeRule(cfg.mode)
  const {pipeline,stages}=await worker(cfg,{op:'init'},exec.signal)
  if(pipeline!==cfg.pipeline||pipeline==='animated-explainer'&&!Object.keys(stages||{}).length)
    throw Error('无法核实当前项目的原生阶段契约')
  cfg.stages=stages
  cfg.prepared=true
}

// A figure number cannot disambiguate multiple papers in the same turn.
export function rememberPaper(cfg,paper){
  if(!paper?.sha256)return
  cfg.paperSha??=paper.sha256
  if(cfg.paperSha!==paper.sha256)cfg.paperSha=false
  cfg.paperRefs=cfg.paperSha ? paper.figures?.references : undefined
}

// Product operations have entry points, never a second native dependency graph.
const filmEntry={voice:'script',draft:'scene_plan',assemble:'scene_plan',preview:'scene_plan',render:'edit'}

export function requireReceipts(cfg,op,args){
  if(op==='prepare'||cfg.pipeline!=='animated-explainer')return
  const order=Object.keys(cfg.stages)
  const entry=Object.hasOwn(filmEntry,op)?filmEntry[op]:null
  let target=entry
  if(op==='checkpoint')target=args.stage
  else if((op==='save'||op==='patch')&&args.review){
    target=order.find(name=>cfg.stages[name].primary===args.artifact)
    if(!target)return // Supplementary saves cannot produce a native checkpoint.
  }else if(!entry)return
  if(!order.includes(target)||target==='publish')throw Error('不支持此本地制作阶段')
  // All earlier checkpoints (including non-input gates) must be from this run.
  for(const name of order.slice(0,order.indexOf(target)+(entry?1:0))){
    if(!cfg.done.has(name))throw Error('请先通过 Film 完成 '+name+' 及其前置阶段。')
  }
  if(target==='scene_plan'&&cfg.voice)requireVoiceFit(cfg)
  return entry?undefined:target
}

export function recordReceipt(cfg,target,cp){
  if(cp?.status!=='completed'||cp.written!==true)return
  if(cfg.stages&&(!target||cp.stage!==target))throw Error('阶段回执不匹配')
  cfg.done.add(cp.stage)
}

// A structurally unmeasurable approved script must be repairable even if the
// provider could not produce a single track. A valid one still needs evidence.
// A stale notice from a downstream tool or a bare checkpoint is not a review.
export function scriptRevision(cfg,target,result){
  const cp=result?.checkpoint
  if(target!=='script'||cp?.stage!==target||cp.status!=='revision_required'||
     !result.saved||result.artifact!==target||!result.revision||!cfg.scriptStamp||
     !cfg.done.has(target)||!cfg.voice||(!Object.keys(cfg.tracks||{}).length&&!voiceScriptIssue(cfg)))return
  const order=Object.keys(cfg.stages)
  if(order.slice(order.indexOf(target)+1).some(s=>cfg.done.has(s)))return
  return {stage:target,revision:result.revision,previous:cfg.scriptStamp}
}

// A native user question is independent of DSH sandbox escalation (including "never").
export async function resolveGate(ctx,cfg,exec,cp,review,invoke=worker){
  const stage=cp.stage
  modeRule(cfg.mode)
  if(cfg.stopped||cfg.waiting||!cfg.prepared||!Object.hasOwn(labels,stage))throw Error('当前项目不能确认此阶段')
  const request={stage,review,movie:cfg.movie}
  if(stage==='scene_plan'&&cfg.pipeline==='animated-explainer')request.duration=cfg.duration
  if(stage==='scene_plan'&&cfg.paperRefs)request.paperRefs=cfg.paperRefs
  if(stage==='script'&&cfg.voice)request.voice=true
  if(stage==='scene_plan'&&cfg.voice&&cfg.pipeline==='animated-explainer'){
    requireVoiceFit(cfg)
    request.scriptStamp=cfg.scriptStamp
  }
  if(cp.previous){
    if(stage!=='script'||cp.previous!==cfg.scriptStamp||!cp.revision||!cfg.done.delete(stage))
      throw Error('本次脚本复审回执不匹配')
    Object.assign(request,{previous:cp.previous,revision:cp.revision})
    cfg.scriptStamp=null
  }
  const pause=action=>{
    cfg.stopped=true
    exec.concludeTurn()
    return {stage,status:'awaiting_human',written:false,action}
  }
  cfg.waiting=stage
  try{
    let result
    if(cfg.mode==='人工确认'){
      const inspected=await invoke(cfg,{...request,op:'inspect'},exec.signal)
      if(inspected.written===false)return inspected
      const {stamp,summary}=inspected
      exec.signal.throwIfAborted()
      const id=cfg.id+'-'+stage+(cp.previous?'-'+stamp.slice(0,16):'')
      const answer=await ctx.userQuestions.ask({agent:exec.agent,signal:exec.signal,questions:[{
        id,header:'Film · '+labels[stage],question:cp.previous?'确认修订后的脚本并继续？':'确认「'+labels[stage]+'」并继续？',
        detail:summary,options:[{label:accept},{label:reject}],
      }]})
      exec.signal.throwIfAborted()
      const item=answer?.answers?.[0]
      if(answer?.answers?.length!==1||item?.id!==id||item.custom||item.selected?.length!==1||item.selected[0]!==accept)
        return pause('未确认，已停止本次制作。已保存的成果和检查点会保留。')
      result=await invoke(cfg,{...request,op:'confirm',stamp},exec.signal)
    }else{
      result=await invoke(cfg,{...request,op:'auto'},exec.signal)
    }
    if(result?.written===false&&stage==='compose')return result
    if(result?.stage!==stage||result.status!=='completed')throw Error('未能核实本阶段审批结果')
    if(stage==='script'){
      cfg.scriptStamp=result.scriptStamp
      cfg.voiceSlots=result.voiceSlots
      // Do not carry measurements across approvals. The provider's MP3 cache stays intact.
      delete cfg.tracks
      delete result.voiceSlots
      delete result.scriptStamp
    }
    return result
  }catch(err){
    exec.signal.throwIfAborted()
    return pause('本次确认未完成：'+String(err.message).slice(0,220))
  }finally{cfg.waiting=''}
}

// Keep the normal chat and other Film sessions untouched.
export function filmGuard(cfg,exec){
  if(!cfg)return
  if(cfg.stopped||cfg.waiting)return 'Film 正在等待确认或已停止，不能继续本次制作。'
  if(!['bash','write','edit','apply_patch'].includes(exec.name))return
  const args=exec.arguments||{}
  const target=exec.name==='bash'||exec.name==='apply_patch'?JSON.stringify(args):String(args.path||args.file_path||args.filePath||'')
  if(/write_checkpoint|human_approved|approval\.py|checkpoint[_./]|decision_log\.json|proposal_packet\.json|\.film-session|approval_policy/i.test(target))
    return '审批记录仅由 Film 插件管理。请使用 openmontage_save 或 openmontage_checkpoint，禁止自行写入。'
}
