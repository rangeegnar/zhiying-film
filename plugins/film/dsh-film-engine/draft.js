import {randomUUID} from 'node:crypto'

// One failed board per live /film turn. Only visuals survive; the fingerprint
// detects changed input and never substitutes for checking the actual approvals.
function replaceShots(saved,changes){
  const board=JSON.parse(saved.visuals)
  const byId=new Map(board.shots.map((s,i)=>[s.id,i]))
  if(!Array.isArray(changes)||!changes.length||changes.length>byId.size)
    throw Error('重试须传有改动的完整镜头')
  for(const shot of changes){
    if(!byId.has(shot?.id))throw Error('镜头 ID 重复或不属于本次初稿')
    board.shots[byId.get(shot.id)]=shot
    byId.delete(shot.id)
  }
  return board
}

export async function renderDraft(cfg,params,execute){
  if(cfg.drafting)throw Error('本项目已有初稿请求正在处理')
  const args={...params}
  delete args.motionApproval
  if(Object.hasOwn(args,'retryRevision')){
    const saved=cfg.motionRetry
    if(!saved||args.retryRevision!==saved.revision||saved.project!==args.project)
      throw Error('本轮初稿重试版本不匹配，请不传 retryRevision 重新提交全片')
    if(args.symbols&&Object.keys(args.symbols).length)
      throw Error('局部重试沿用共享图形；修改 symbols 请不传 retryRevision 重新提交全片')
    delete args.retryRevision
    delete args.symbols
    Object.assign(args,replaceShots(saved,args.shots),{motionApproval:saved.approval})
  }
  cfg.drafting=true
  delete cfg.motionRetry
  try{
    return await execute(args)
  }catch(error){
    // Only a typed pre-encode failure can seed a retry. Never replay a render.
    if(!/^[a-f0-9]{64}$/.test(error?.motionApproval))throw error
    const visuals=JSON.stringify({shots:args.shots,symbols:args.symbols})
    if(Buffer.byteLength(visuals)>2*1024*1024)throw error
    const revision=randomUUID()
    cfg.motionRetry={project:args.project,revision,visuals,approval:error.motionApproval}
    throw Error('未渲染。重试传 retryRevision="'+revision+'" 和需改镜头的完整 shots，按原 ID 替换；省略 symbols，自动保留其余镜头并重新全片校验。'+error.message)
  }finally{
    delete cfg.drafting
  }
}
