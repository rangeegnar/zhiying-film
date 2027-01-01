import {test} from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import vm from 'node:vm'
import {resolveGate,modeRule,filmGuard,requireReceipts,recordReceipt,scriptRevision,rememberPaper} from '../plugins/film/dsh-film-engine/approval.js'

// Run the real sidebar components against a minimal session input rather than a second parser.
function sidebar(initial){
  const code=readFileSync(new URL('../plugins/film/dsh-film-studio/client.js',import.meta.url),'utf8')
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
  return {shell,record:surface.ParameterRecord,control:(label='制作模式')=>find(surface.Options({shell,directory,draft:shell.state.getSnapshot()}),n=>n.props?.label===label).props,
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
test('paper search is opt-in per draft, independent of mode, voice, model, attachments and brief',()=>{
  for(const extra of ['',' · provider/model']){
    const lead='/film 【视频：60s · 16:9 · 自动主题 · 自动配色 · svc/tts/voice · 推理/low'+extra
    const ui=sidebar(lead+'】 论文找图')
    const toggle=()=>ui.control('论文找图')
    const draft=()=>ui.shell.draftSnapshot
    draft().quotes=[{offset:draft().text.length-4}]
    assert.equal(toggle().checked,false)
    toggle().onChange(true)
    assert.equal(draft().text,lead+' · 论文找图】 论文找图')
    ui.control().onChange('人工确认')
    assert.equal(toggle().checked,true)
    assert.equal(draft().text,lead+' · 人工确认 · 论文找图】 论文找图')
    assert.equal(draft().references[0].offset,draft().text.length)
    assert.equal(draft().quotes[0].offset,draft().text.length-4)
    toggle().onChange(false)
    assert.equal(draft().text,lead+' · 人工确认】 论文找图')
    assert.equal(ui.control().value,'人工确认')
    toggle().onChange(true)
    ui.reset()
    assert.equal(toggle().checked,false)
    assert.equal(draft().text,'/film 论文找图')
    assert.equal(draft().quotes[0].offset,6)
  }
})
test('paper option in the submitted record keeps old modes and voice metadata readable',()=>{
  const ui=sidebar('/film QA')
  for(const voice of [false,true])for(const setting of ['','开','关']){
    const info=['60s','16:9','1920×1080','30 fps','自动主题','自动配色',voice?'speaker':'无配音','text','low','1']
    if(voice)info.push('tts','name','svc')
    if(setting)info.push('论文找图：'+setting)
    info.push('人工确认')
    const rows=ui.record({info}).children[0].children
    const fields=Object.fromEntries(rows.map(n=>n.children.map(c=>c.children[0])))
    assert.equal(fields.制作模式,'人工确认')
    assert.equal(fields.语音模型,voice?'svc · tts · name':'无配音')
    assert.equal(fields.论文找图,setting||undefined)
  }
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
test('source hints do not mix papers or retain an unavailable index',()=>{
  const cfg={},paper={sha256:'a'.repeat(64),figures:{references:{'1':{page:1}}}}
  rememberPaper(cfg,paper)
  rememberPaper(cfg,undefined)
  assert.deepEqual(cfg.paperRefs,paper.figures.references)
  rememberPaper(cfg,{...paper,figures:{unavailable:true}})
  assert.equal(cfg.paperRefs,undefined)
  rememberPaper(cfg,paper)
  assert.deepEqual(cfg.paperRefs,paper.figures.references)
  rememberPaper(cfg,{...paper,sha256:'b'.repeat(64)})
  rememberPaper(cfg,paper)
  assert.equal(cfg.paperRefs,undefined)
})
test('only the scene gate gets the submitted duration and prepared references, never model fields',async()=>{
  const refs={'Table 1':{id:'f1-aaaaaaaaaaaaaaaa-01',page:2,mentions:[]}}
  const cfg={mode:'全自动制作',id:'qa',prepared:true,pipeline:'animated-explainer',duration:60}
  for(const [stage,paperRefs] of [['scene_plan',undefined],['scene_plan',refs],['assets',refs]]){
    let request
    const cp=await resolveGate({},{...cfg,paperRefs},{signal:AbortSignal.timeout(2000)},
      {stage,paperRefs:{bad:true},duration:99},'QA',async(_,req)=>{
        request=req
        return {stage,status:'completed'}
      })
    assert.equal(cp.status,'completed')
    assert.equal(request.duration,stage==='scene_plan'?60:undefined)
    assert.deepEqual(request.paperRefs,stage==='scene_plan'?paperRefs:undefined)
  }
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

test('native stage order and primary artifact route are run-scoped',()=>{
  assert.doesNotThrow(()=>requireReceipts({pipeline:'animated-explainer'},'prepare',{}))
  const stages={research:{primary:'research_brief'},extra:{primary:'new_brief'},script:{primary:'script'}}
  const cfg={pipeline:'animated-explainer',stages,done:new Set(['research'])}
  const call=()=>requireReceipts(cfg,'patch',{artifact:'script',review:'QA'})
  assert.throws(call,/extra/)
  assert.equal(requireReceipts(cfg,'save',{artifact:'script'}),undefined)
  assert.equal(requireReceipts(cfg,'save',{artifact:'new_brief',review:'QA'}),'extra')
  for(const [status,written] of [['awaiting_human',true],['completed',false],['revision_required',false]]){
    recordReceipt(cfg,'extra',{stage:'extra',status,written})
    assert.throws(call,/extra/)
  }
  const receipt={stage:'extra',status:'completed',written:true}
  assert.throws(()=>recordReceipt(cfg,'script',receipt),/不匹配/)
  recordReceipt(cfg,'extra',receipt)
  assert.equal(call(),'script')
  assert.throws(()=>requireReceipts({...cfg,done:new Set()},'checkpoint',{stage:'script'}),/research/)
  assert.throws(()=>requireReceipts(cfg,'checkpoint',{stage:'publish'}))
})

test('only an owned measured script can be reviewed again before downstream approvals',async()=>{
  const cfg={mode:'全自动制作',id:'qa',prepared:true,pipeline:'animated-explainer',
    stages:{script:{primary:'script'},extra:{},scene_plan:{}},done:new Set(['script']),
    voice:true,tracks:{segment:{}},scriptStamp:'prior'}
  const result={saved:true,artifact:'script',revision:'new',checkpoint:{stage:'script',status:'revision_required'}}
  const revise=(extra={})=>scriptRevision({...cfg,...extra},'script',result)
  for(const bad of [{done:new Set()},{tracks:{}},{voice:false},{scriptStamp:null},{done:new Set(['script','extra'])}])
    assert.equal(revise(bad),undefined)
  assert.equal(scriptRevision(cfg,undefined,result),undefined)
  assert.equal(scriptRevision(cfg,'scene_plan',result),undefined)
  assert.equal(scriptRevision(cfg,'script',{...result,saved:false}),undefined)
  const gate=revise()
  const exec={signal:AbortSignal.timeout(2000),concludeTurn(){assert.fail()}}
  const receipt=await resolveGate({},cfg,exec,gate,'QA',async(_,request)=>{
    assert.equal(request.previous,'prior')
    assert.equal(request.revision,'new')
    assert.throws(()=>requireReceipts(cfg,'voice',{}))
    return {stage:'script',status:'completed',written:true,scriptStamp:'next'}
  })
  assert.equal(receipt.scriptStamp,undefined)
  assert.equal(cfg.scriptStamp,'next')
  recordReceipt(cfg,'script',receipt)
  assert.doesNotThrow(()=>requireReceipts(cfg,'voice',{}))
  await assert.rejects(resolveGate({},cfg,exec,gate,'QA'),/不匹配/)
})

test('Film operations require their own entry checkpoint and its full prefix',()=>{
  const stages={script:{},scene_plan:{},assets:{},edit:{},compose:{}}
  const cfg={pipeline:'animated-explainer',stages,done:new Set()}
  for(const [stage,ops] of [['script',['voice']],['scene_plan',['draft','assemble','preview']],['edit',['render']]]){
    if(stage==='edit')cfg.done.add('assets')
    for(const op of ops)assert.throws(()=>requireReceipts(cfg,op,{}),new RegExp(stage))
    cfg.done.add(stage)
    for(const op of ops)assert.doesNotThrow(()=>requireReceipts(cfg,op,{}))
  }
  cfg.done.delete('assets')
  assert.throws(()=>requireReceipts(cfg,'render',{}),/assets/)
  assert.throws(()=>requireReceipts(cfg,'checkpoint',{stage:'compose'}),/assets/)
})

for(const mode of ['全自动制作','人工确认'])test(mode+': scene entry needs a fresh, matching voice check',async()=>{
  const cfg={id:'qa',mode,prepared:true,pipeline:'animated-explainer',voice:true,duration:5,
    stages:{script:{primary:'script'},scene_plan:{primary:'scene_plan'}},done:new Set()}
  const exec={signal:AbortSignal.timeout(2000),concludeTurn(){assert.fail()}}
  const ctx={userQuestions:{ask:async({questions:[{id}]})=>({answers:[{id,selected:['确认并继续']}]})}}
  const approve=async(stamp,previous)=>{
    const cp=await resolveGate(ctx,cfg,exec,{stage:'script',previous,revision:stamp},'QA',
      async(_,req)=>req.op==='inspect'?{stamp,summary:'QA'}:{stage:'script',status:'completed',
        written:true,scriptStamp:stamp,voiceSlots:[{id:'a',text:'fixture',startMs:0,endMs:1200},
          {id:'b',text:stamp,startMs:1200,endMs:2400}]})
    assert.equal(cp.voiceSlots,undefined)
    recordReceipt(cfg,'script',cp)
  }
  const gates=[()=>requireReceipts(cfg,'save',{artifact:'scene_plan',review:'QA'}),
    ()=>requireReceipts(cfg,'patch',{artifact:'scene_plan',review:'QA'}),
    ()=>requireReceipts(cfg,'checkpoint',{stage:'scene_plan'})]
  const blocked=re=>gates.forEach(fn=>assert.throws(fn,re))
  await approve('v1')
  blocked(/openmontage_voice/)
  const {measureVoice}=await import('../plugins/film/dsh-film-engine/timing.js')
  const measure=(segments,seconds=1,fail=false)=>measureVoice(cfg,{segments},exec.signal,
    async()=>({blocked:fail,segments:segments.map(({id})=>fail?{id,status:'failed'}:{id,file:'cache.mp3',seconds})}))
  const a={id:'a',text:'fixture'},b={id:'b',text:'v1'}
  await measure([a,b])
  gates.forEach(fn=>assert.doesNotThrow(fn))
  await approve('v2','v1')
  blocked(/openmontage_voice/)
  await assert.rejects(measure([b]),/已确认/)
  await measure([a],2)
  blocked(/openmontage_voice/)
  await measure([{...b,text:'v2'}])
  blocked(/800/)
  await measure([a],1.2)
  gates.forEach(fn=>assert.doesNotThrow(fn))
  await measure([a],1,true)
  blocked(/openmontage_voice/)
  const pending=measureVoice(cfg,{segments:[a]},exec.signal,async()=>{
    await approve('v3','v2')
    return {segments:[{id:'a',file:'old.mp3',seconds:1}]}
  })
  await assert.rejects(pending,/脚本已变更/)
  assert.equal(cfg.tracks,undefined)
  blocked(/openmontage_voice/)
  assert.doesNotThrow(()=>requireReceipts({...cfg,voice:false},'checkpoint',{stage:'scene_plan'}))
})

for(const mode of ['全自动制作','人工确认'])test(mode+': block invalid timelines before any storyboard write, allow pauses',()=>{
  const a={id:'a',text:'one',startMs:0,endMs:2000}
  const b={id:'b',text:'two',startMs:2000,endMs:5000}
  const cfg={mode,voice:true,pipeline:'animated-explainer',duration:5,scriptStamp:'stamp',
    stages:{script:{primary:'script'},scene_plan:{primary:'scene_plan'}},done:new Set(['script']),
    tracks:{a:{...a,file:'a.mp3',seconds:2},b:{...b,file:'b.mp3',seconds:1}}}
  const operations=[['save',{artifact:'scene_plan',review:'QA'}],['patch',{artifact:'scene_plan',review:'QA'}],
    ['checkpoint',{stage:'scene_plan',review:'QA'}]]
  for(const [op,args] of operations){
    for(const slots of [[a,b],[a,{...b,startMs:4000}]])
      assert.equal(requireReceipts({...cfg,voiceSlots:slots},op,args),'scene_plan')
    for(const slots of [[{...a,endMs:3000},b],[a,{...b,endMs:6000}],[{...a,startMs:-10},b],
      [b,a],[a,{...b,startMs:2001}],[a,{...b,endMs:NaN}]]){
      assert.throws(()=>requireReceipts({...cfg,voiceSlots:slots},op,args),/时序/)
      assert.equal(requireReceipts({...cfg,voice:false,voiceSlots:slots},op,args),'scene_plan')
    }
  }
  assert.deepEqual([...cfg.done],['script'])
})

for(const mode of ['全自动制作','人工确认'])test(mode+': repair an unmeasurable script only via a reviewed save before dependent work',async()=>{
  const slot={id:'s1',text:'test',startMs:0,endMs:5000}
  const cfg={mode,id:'qa',prepared:true,voice:true,pipeline:'animated-explainer',duration:5,scriptStamp:'before',
    stages:{script:{primary:'script'},scene_plan:{primary:'scene_plan'}},done:new Set(['script'])}
  const saved={saved:true,artifact:'script',revision:'fixed',checkpoint:{stage:'script',status:'revision_required'}}
  const repair=(extra={},result=saved)=>scriptRevision({...cfg,...extra},'script',result)
  for(const bad of [{id:'开场'},{id:'x'.repeat(43)},{text:' '},{text:'x'.repeat(1501)},{endMs:5010}]){
    cfg.voiceSlots=[{...slot,...bad}]
    assert.deepEqual(repair(),{stage:'script',previous:'before',revision:'fixed'})
    assert.equal(repair({voice:false}),undefined)
    assert.equal(repair({done:new Set(['script','scene_plan'])}),undefined)
    assert.equal(repair({},saved.checkpoint),undefined)
  }
  assert.equal(repair({voiceSlots:[slot]}),undefined)
  assert.equal(repair({voiceSlots:[{...slot,id:'x'.repeat(42),text:'x'.repeat(1500)}]}),undefined)
  cfg.voiceSlots=[{...slot,id:'开场'}]
  let asked=0
  const ctx={userQuestions:{ask:async({questions:[{id}]})=>{asked++;return {answers:[{id,selected:['确认并继续']}]}}}}
  const exec={signal:AbortSignal.timeout(2000),concludeTurn(){assert.fail()}}
  const cp=await resolveGate(ctx,cfg,exec,repair(),'QA',async(_,req)=>{
    assert.equal(req.previous,'before')
    assert.equal(req.revision,'fixed')
    if(req.op==='inspect')return {stamp:'review',summary:'QA'}
    if(mode==='人工确认')assert.equal(req.stamp,'review')
    return {stage:'script',status:'completed',written:true,scriptStamp:'approved',voiceSlots:[slot]}
  })
  assert.equal(asked,mode==='人工确认'?1:0)
  recordReceipt(cfg,'script',cp)
  assert.throws(()=>requireReceipts(cfg,'checkpoint',{stage:'scene_plan'}),/openmontage_voice/)
  assert.equal(repair(),undefined)
})

test('declining a corrected ID cannot re-use the previous script approval',async()=>{
  const cfg={id:'qa',mode:'人工确认',prepared:true,voice:true,pipeline:'animated-explainer',duration:5,
    scriptStamp:'old',voiceSlots:[{id:'开场',text:'a',startMs:0,endMs:5000}],
    stages:{script:{primary:'script'},scene_plan:{primary:'scene_plan'}},done:new Set(['script'])}
  const gate=scriptRevision(cfg,'script',{saved:true,artifact:'script',revision:'new',
    checkpoint:{stage:'script',status:'revision_required'}})
  let stopped=false
  const ctx={userQuestions:{ask:async({questions:[{id}]})=>({answers:[{id,selected:['停止本次制作']}]})}}
  const exec={signal:AbortSignal.timeout(2000),concludeTurn(){stopped=true}}
  const reply=await resolveGate(ctx,cfg,exec,gate,'QA',async(_,req)=>{
    assert.equal(req.op,'inspect')
    return {stamp:'fresh',summary:'QA'}
  })
  assert.equal(reply.written,false)
  assert.ok(stopped&&cfg.stopped&&!cfg.done.has('script'))
  assert.throws(()=>requireReceipts(cfg,'checkpoint',{stage:'scene_plan'}),/script/)
})
