import test from 'node:test'
import assert from 'node:assert/strict'
import {submitDesign} from '../plugins/film-v1.2/dsh-film-engine/design.js'

const full=()=>({project:'test',shots:[{id:'test',layers:[]}],symbols:{test:'shape'}})
const failure=()=>{throw Error('validation failed')}
async function stage(cfg,params=full()){
  await assert.rejects(submitDesign(cfg,params,failure),/validation failed.*reuseDesign=/)
  return cfg.failedDesign.id
}

test('an explicit retry restores only the original design and runs validation again',async()=>{
  const cfg={},params={...full(),tracks:'old',duration:5}
  const reuseDesign=await stage(cfg,params)
  params.shots[0].id='changed'
  const current={project:'test',tracks:'current',duration:10}
  let calls=0
  const result=await submitDesign(cfg,{...current,reuseDesign},args=>{
    calls++
    assert.deepEqual(args,{...full(),...current})
    return 'validated'
  })
  assert.equal(calls,1)
  assert.equal(result,'validated')
  await assert.rejects(submitDesign(cfg,{reuseDesign},failure),/已失效/)
})

test('no cross-turn, stale or ambiguous references',async()=>{
  const cfg={},reuseDesign=await stage(cfg)
  await assert.rejects(submitDesign({},{reuseDesign},failure),/已失效/)
  await assert.rejects(submitDesign(cfg,{reuseDesign,shots:[]},failure),/不要同时/)
  await assert.rejects(submitDesign(cfg,{reuseDesign,symbols:{}},failure),/不要同时/)
  await assert.rejects(submitDesign(cfg,{},failure),/全部 shots/)
  assert.notEqual(await stage(cfg),reuseDesign)
  await assert.rejects(submitDesign(cfg,{reuseDesign},failure),/已失效/)
})

test('no overlap or automatic retry, cache stays bounded and abort clears it',async()=>{
  const cfg={}
  let finish
  const p=submitDesign(cfg,full(),()=>new Promise(resolve=>{finish=resolve}))
  await assert.rejects(submitDesign(cfg,full(),failure),/等待结果/)
  finish(true)
  assert.equal(await p,true)
  await assert.rejects(submitDesign(cfg,{...full(),symbols:{s:'x'.repeat(1048576)}},failure),/validation failed$/)
  assert.equal(cfg.failedDesign,undefined)
  const reuseDesign=await stage(cfg)
  await assert.rejects(submitDesign(cfg,{reuseDesign},failure,AbortSignal.abort()),/validation failed$/)
  assert.equal(cfg.failedDesign,undefined)
})
