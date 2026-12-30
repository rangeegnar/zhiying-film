import {test} from 'node:test'
import assert from 'node:assert/strict'
import * as api from '../plugins/film-v1.3/dsh-film-command/saved.js'
const profile=(ids,defaultEffort)=>({efforts:ids.map(id=>({id,name:'Label '+id})),defaultEffort})

test('auto ignores disabled defaults and uses the catalog, not a list of known levels',()=>{
  const plan=api.effortPlan(profile(['off','trial','fast'],'off'),'自动推理','off')
  assert.equal(plan.effective,'trial')
  assert.equal(plan.label,'自动开启（Label trial）')
  assert.deepEqual(plan.items.map(row=>row.id),['自动推理','推理/off','推理/trial','推理/fast'])
  assert.equal(api.effortPlan(profile(['fast','trial'],'trial'),'自动推理').effective,'trial')
  assert.equal(api.effortPlan(profile(['fast','trial'],'trial'),'自动推理','fast').effective,'fast')
})

test('explicit off, stale levels, legacy drafts, and unsupported models',()=>{
  const meta=profile(['off','slow'],'off')
  assert.equal(api.effortPlan(meta,'推理/off','slow').effective,'off')
  assert.equal(api.effortPlan(meta,'跟随会话','slow').effective,'slow')
  assert.equal(api.effortPlan(meta,'推理/removed').valid,false)
  assert.equal(api.effortPlan(profile(['custom']),'推理/off').valid,false)
  assert.equal(api.effortPlan(null,'自动推理').effective,undefined)
  assert.equal(api.effortPlan(null,'自动推理').valid,true)
  assert.equal(api.effortPlan(null,'推理/high').valid,false)
  assert.equal(api.effortPlan(meta,'推理/%FF').valid,false)
})

test('same ID on a different provider gets its own live capabilities',()=>{
  const groups=['one','two'].map(id=>({id,models:[{id:'atlas',reasoning:profile(['off',id])}]}))
  const {texts}=api.joinModels(groups,{one:{models:[{id:'atlas',name:'Renamed'}]}},[])
  assert.deepEqual(texts.map(e=>api.effortPlan(e.reasoning,'自动推理').effective),['one','two'])
  const latest=api.effortPlan(profile(['off','custom/novel']),'推理/custom%2Fnovel')
  assert.equal(latest.effective,'custom/novel')
  assert.equal(api.effortPlan(profile(['off','new']),'推理/one').valid,false)
})
