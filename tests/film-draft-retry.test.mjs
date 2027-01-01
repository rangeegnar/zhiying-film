import assert from 'node:assert/strict'
import {test} from 'node:test'
import {renderDraft} from '../plugins/film/dsh-film-engine/draft.js'

const approval='f'.repeat(64)
const failed=async()=>{throw Object.assign(Error('缺少图形运动'),{motionApproval:approval})}
const shot=id=>({id,background:'#112233',layers:[{use:'x',move:[0,0,0,0],color:'#333333'}]})
const board=()=>({project:'sample',symbols:{x:'M0 0L2 0L0 2Z'},shots:[shot('b'),shot('a'),
  {id:'p',background:'#000000',figure:'f1-0123456789abcdef-01',figureCrop:[10,20,80,120]}]})
async function fail(cfg,args){
  let revision
  await assert.rejects(renderDraft(cfg,args,failed),err=>{
    revision=/retryRevision="([^"]+)"/.exec(err.message)?.[1]
    return !!revision&&err.message.includes('缺少图形运动')
  })
  return revision
}

test('partial retries retain exact visuals, not voice data, and replace by ID across failures',async()=>{
  const cfg={},first=board(),original=board()
  const one=await fail(cfg,{...first,tracks:{a:'private'},motionApproval:'untrusted'})
  first.shots[2].figureCrop[0]=999
  assert.ok(!JSON.stringify(cfg).includes('private'))
  const fixedA={...shot('a'),layers:[{use:'x',move:[0,0,40,0],color:'#ffffff'}]}
  const two=await fail(cfg,{project:'sample',shots:[fixedA],retryRevision:one})
  const fixedB={...shot('b'),layers:[{path:'M0 0L10 0L2 2Z',move:[0,0,12,0],color:'#ffffff'}]}
  const next={project:'sample',shots:[fixedB],tracks:{a:'fresh'},retryRevision:two}
  await assert.rejects(renderDraft(cfg,{...next,retryRevision:one},assert.fail),/版本/)
  const out=await renderDraft(cfg,next,async args=>{
    assert.deepEqual(args,{...original,shots:[fixedB,fixedA,original.shots[2]],tracks:{a:'fresh'},motionApproval:approval})
    return {name:'rough-v1.mp4'}
  })
  assert.equal(out.name,'rough-v1.mp4')
  assert.equal(next.shots.length,1)
  assert.deepEqual(cfg,{})
  await assert.rejects(renderDraft(cfg,next,assert.fail),/版本/)
})

test('no cross-project or cross-turn edits, unknown IDs, duplicate replacements or symbol changes',async()=>{
  const cfg={},retryRevision=await fail(cfg,board())
  const edit={project:'sample',retryRevision,shots:[shot('b')]}
  await assert.rejects(renderDraft({},edit,assert.fail),/版本/)
  for(const patch of [{project:'other'},{shots:[]},{shots:[shot('c')]},{shots:[shot('a'),shot('a')]},{symbols:{x:'other'}}])
    await assert.rejects(renderDraft(cfg,{...edit,...patch},assert.fail),/版本|镜头|共享图形/)
  const fresh=board()
  await renderDraft(cfg,{...fresh,motionApproval:'untrusted'},async args=>assert.deepEqual(args,fresh))
  await assert.rejects(renderDraft(cfg,edit,assert.fail),/版本/)
})

test('only bounded, pre-encode motion errors permit a retry; overlapping dispatch never runs twice',async()=>{
  const cfg={}
  await assert.rejects(renderDraft(cfg,board(),async()=>{
    await assert.rejects(renderDraft(cfg,board(),assert.fail),/正在处理/)
    throw Error('缺少图形运动')
  }),/^Error: 缺少图形运动$/)
  assert.deepEqual(cfg,{})
  const huge=board()
  huge.shots[0].layers[0].path='X'.repeat(2*1024*1024)
  await assert.rejects(renderDraft(cfg,huge,failed),/^Error: 缺少图形运动$/)
  assert.deepEqual(cfg,{})
})
