// Only fully delivered tool results count. Retain fingerprints, never file bodies.
import {createHash} from 'node:crypto'
import {join} from 'node:path'

const digest=text=>createHash('sha256').update(text).digest('hex')
const guideDigest=text=>digest(text.replace(/\n$/,''))

export function rememberGuide(reads,result){
  const {path,offset,lines,totalLines}=result.value??{}
  if(result.isError||!reads?.has(path)||offset!==1||!Array.isArray(lines)||
     !lines.length||lines.length!==totalLines)return
  if(!lines.every((line,i)=>line?.number===i+1&&typeof line.text==='string'))return
  // A spill or a shortened presentation must not suppress the next inline guide.
  const rendered=lines.map(l=>l.number+': '+l.text).join('\n')
  if(!result.content?.some(b=>b.type==='text'&&b.text.includes(rendered)))return
  reads.set(path,digest(lines.map(l=>l.text).join('\n')))
}

// A voice correction can reopen the script repeatedly. An inner tool result
// may never reach the model, so only trust an intact, direct handoff.
export function rememberScriptHandoff(reads,root,{name,parent},result){
  if(parent||!reads?.size||result.isError)return
  const value=result.value
  let cp
  if(name==='openmontage_checkpoint')cp=value
  else if((name==='openmontage_save'||name==='openmontage_patch')&&value?.saved===true)cp=value.checkpoint
  if(cp?.stage!=='script'||cp.status!=='completed'||cp.written!==true)return
  const stage=cp.next_stage
  if(stage?.name!=='scene_plan'||typeof stage.skill!=='string'||!stage.guide||typeof stage.guide!=='string')return
  const path=join(root,stage.skill)
  const block=result.content?.length===1&&result.content[0]
  if(!reads.has(path)||block?.type!=='text'||block.text!==JSON.stringify(value))return
  reads.set(path,guideDigest(stage.guide))
}

// Only automatic checkpoint handoffs. Explicit stage requests always get the original packet.
export function reuseGuide(reads,root,stage){
  if(!reads||!stage?.skill||!stage.guide)return
  const seen=reads.get(join(root,stage.skill))
  if(!seen||seen!==guideDigest(stage.guide))return
  delete stage.guide
  stage.guide_loaded=true
}
