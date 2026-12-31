import {test} from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import vm from 'node:vm'
import {resolveGate,modeRule,filmGuard} from '../plugins/film-v1.2/dsh-film-engine/approval.js'

// Run the real sidebar components against a minimal session input rather than a second parser.
function sidebar(initial){
  const code=readFileSync(new URL('../plugins/film-v1.3/dsh-film-studio/client.js',import.meta.url),'utf8')
  let surface
  const R={createElement:(type,props,...children)=>({type,props,children}),useState:x=>[x,()=>{}],
    useEffect:()=>{},useCallback:f=>f,useSyncExternalStore:(_,get)=>get()}
  const widgets=new Proxy({}, {get:(_,name)=>name})
  const window={__ModuleLoader__:{load:({factory})=>{surface=factory(name=>name==='react'?R:widgets)}}}
  const hook="  return {inject:['slots'"
  vm.runInNewContext(code.replace(hook,`  mirror={getSnapshot:()=>({view:{namespaces:[]}})}
    return {Options,ParameterRecord}
`+hook),{window})
  const shell={draftSnapshot:{text:initial,references:[{offset:initial.length}],quotes:[]},
    state:{getSnapshot:()=>({draft:shell.draftSnapshot.text,phase:'plain'})},setDraft(v){this.draftSnapshot=v}}
  const directory={store:{getSnapshot:()=>({groups:[]})}}
  function find(node,condition){
    if(!node||typeof node!=='object')return
    if(condition(node))return node
    for(const child of node.children||[]){const v=find(child,condition);if(v)return v}
  }
  return {shell,record:surface.ParameterRecord,control:()=>find(surface.Options({shell,directory,draft:shell.state.getSnapshot()}),n=>n.props?.id==='film-mode').props,
    reset:()=>find(surface.Options({shell,directory,draft:shell.state.getSnapshot()}),n=>n.children.includes('恢复默认')).props.onClick()}
}

test('sidebar: default, mode change, attachment offsets and reset',()=>{
  const ui=sidebar('/film QA')
  assert.equal(ui.control().value,'全自动制作')
  ui.control().onChange('人工确认')
  assert.equal(ui.control().value,'人工确认')
  assert.ok(ui.shell.draftSnapshot.text.endsWith('自动推理 · 人工确认】 QA'))
  assert.equal(ui.shell.draftSnapshot.references[0].offset,ui.shell.draftSnapshot.text.length)
  ui.reset()
  assert.equal(ui.control().value,'全自动制作')
  assert.equal(ui.shell.draftSnapshot.text,'/film QA')
})
test('legacy 6/7 field and voice drafts keep their route and effort',()=>{
  for(const extra of ['',' · provider/model']){
    const lead='/film 【视频：60s · 16:9 · 自动主题 · 自动配色 · svc/tts/voice · 推理/low'+extra
    const ui=sidebar(lead+'】 QA')
    assert.equal(ui.control().value,'全自动制作')
    ui.control().onChange('人工确认')
    assert.equal(ui.shell.draftSnapshot.text,lead+' · 人工确认】 QA')
  }
})
test('mode is scoped to submission, not tool permission or model arguments',async()=>{
  assert.throws(()=>modeRule('never'))
  const cp={stage:'proposal',status:'awaiting_human',manual:true}
  const cfg={mode:'全自动制作',id:'qa',prepared:true}
  const result=await resolveGate({},cfg,{signal:AbortSignal.timeout(2000)},cp,'QA',async(_,req)=>{
    assert.equal(req.op,'auto')
    return {stage:req.stage,status:'completed'}
  })
  assert.equal(result.status,'completed')
  assert.equal(filmGuard(undefined,{name:'bash'}),undefined)
  assert.ok(filmGuard(cfg,{name:'bash',arguments:{command:'write_checkpoint()'}}))
  assert.equal(filmGuard(cfg,{name:'read'}),undefined)
})
test('manual confirmation stays on the same call and fails closed',async()=>{
  for(const reply of ['确认并继续','停止本次制作','other','wrong-stage','unavailable']){
    let ended=0,confirmed=0
    const exec={signal:AbortSignal.timeout(2000),agent:{},concludeTurn(){ended++}}
    const cfg={mode:'人工确认',id:'film-qa',prepared:true}
    const ctx={userQuestions:{async ask({agent,questions:[q]}){
      assert.equal(agent,exec.agent)
      assert.ok(filmGuard(cfg,{name:'openmontage_render'}))
      if(reply==='unavailable')throw Error('NO_PROVIDER')
      return {answers:[{id:reply==='wrong-stage'?'stale':q.id,selected:[reply==='wrong-stage'?'确认并继续':reply]}]}
    }}}
    const cp=await resolveGate(ctx,cfg,exec,{stage:'script'},'QA',async(_,req)=>{
      if(req.op==='inspect')return {stamp:'v1',summary:'QA'}
      assert.equal(req.op,'confirm');assert.equal(req.stamp,'v1');confirmed++
      return {stage:'script',status:'completed'}
    })
    const ok=reply==='确认并继续'
    assert.equal(cp.status,ok?'completed':'awaiting_human')
    assert.equal(confirmed,Number(ok));assert.equal(ended,Number(!ok))
  }
})
