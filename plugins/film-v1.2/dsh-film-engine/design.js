import {randomUUID} from 'node:crypto'

// Keep only the director's last failed design in this turn. Audio, timings,
// approvals and project identity are never restored from the design.
export async function submitDesign(cfg, params, execute, signal) {
  if(cfg.designPending)throw Error('上一份预演仍在执行，请等待结果。')
  const {reuseDesign,shots,symbols,...current}=params
  let design=cfg.failedDesign
  if(reuseDesign!==undefined){
    if(shots!==undefined||symbols!==undefined)throw Error('复用时不要同时提供 shots 或 symbols。')
    if(!design||design.id!==reuseDesign)throw Error('设计引用已失效，请提交完整设计。')
  }else{
    if(!Array.isArray(shots)||!shots.length)throw Error('请提交全部 shots 或本轮的 reuseDesign。')
    const data=symbols===undefined?{shots}:{shots,symbols}
    design={id:randomUUID(),data:structuredClone(data)}
  }
  cfg.designPending=true
  delete cfg.failedDesign
  try{
    return await execute({...current,...structuredClone(design.data)})
  }catch(error){
    if(signal?.aborted||!(error instanceof Error)||Buffer.byteLength(JSON.stringify(design.data))>1048576)throw error
    cfg.failedDesign=design
    throw Error(error.message+'。先核对已有版本和失败原因。仅在确认需要重试且设计不变时，可传 reuseDesign="'+design.id+'" 代替 shots 和 symbols，仍须通过全部校验。',{cause:error})
  }finally{
    cfg.designPending=false
  }
}
