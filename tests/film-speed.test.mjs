import test from 'node:test'
import assert from 'node:assert/strict'
import {join} from 'node:path'
import {rememberGuide,rememberScriptHandoff,reuseGuide} from '../plugins/film/dsh-film-engine/guides.js'
import {voiceTiming,slotReport,draftTracks,measureVoice,requireVoiceFit} from '../plugins/film/dsh-film-engine/timing.js'
import {profile} from '../tools/film-trace.mjs'
import {filmTextChoice} from '../plugins/film/dsh-film-command/saved.js'

test('Film preference, explicit choice and native session stay independent',()=>{
  assert.deepEqual(filmTextChoice(null,'demo/my%2Fplus'),{provider:'demo',model:'my/plus'})
  assert.equal(filmTextChoice('session','a/b'),null)
  assert.equal(filmTextChoice('',''),null)
  assert.equal(filmTextChoice('two/m','one/m').provider,'two')
  for(const v of ['one/','a/%FF','a/b/c','a/%00'])assert.throws(()=>filmTextChoice(v))
})
test('trace measures waits, finds errors even with exit 0 and never prints inputs',()=>{
  const rows=[]
  const push=(type,time,data)=>rows.push({type,time,data})
  push('turn/start',1)
  push('command/done',3,{text:'视频制作 · film-0123456789ab ｜ secret'})
  push('step/start',5)
  push('assistant/message',55,{usage:{totalTokens:100}})
  push('tool/call',60,{callId:'x',name:'bash',arguments:'secret'})
  push('tool/call',65,{callId:'y',name:'other'})
  push('tool/result',70,{message:{toolCallId:'x',content:[{type:'text',text:'jsonschema.exceptions.ValidationError: secret'}]}})
  push('tool/result',72,{message:{toolCallId:'y'}})
  push('step/start',80)
  const [t]=profile(rows,300)
  assert.equal(t.validation,1);assert.equal(t.modelMs,50);assert.equal(t.toolMs,12)
  assert.equal(t.pending.ms,220);assert(!JSON.stringify(t).includes('secret'))
  push('turn/end',310)
  assert(!profile(rows)[0].pending)
})

test('measured timings keep every cue, including repeated audio, and expose overruns',()=>{
  const a={id:'a',seconds:0.551},b={id:'b',seconds:0.551}
  const {timing}=voiceTiming([a,b],1)
  assert.equal(timing.remainingMs,-102)
  assert.deepEqual(timing.cues[1],{id:'b',startMs:551,endMs:1102})
  assert.deepEqual(voiceTiming([a,{id:'c'}],10),{})
})

test('approved narration cues reserve whole centiseconds without changing measured audio',async()=>{
  const slot={id:'a',text:'fixture',startMs:0,endMs:1500}
  const cfg={pipeline:'animated-explainer',duration:5,scriptStamp:'stamp',
    voiceSlots:[slot,{...slot,id:'b',startMs:1500,endMs:5000}]}
  const results=Object.freeze([Object.freeze({id:'b',seconds:2.616,file:'b.mp3'}),
    Object.freeze({id:'a',seconds:1.504,file:'a.mp3'})])
  const reply=await measureVoice(cfg,{segments:[cfg.voiceSlots[1],slot]},undefined,
    async()=>({segments:results,...voiceTiming(results,5)}))
  assert.equal(reply.segments[1].seconds,1.504)
  assert.deepEqual(reply.timing.cues,[
    {id:'a',startMs:0,endMs:1510,minSlotMs:1510},
    {id:'b',startMs:1510,endMs:4130,minSlotMs:2620}])
  assert.equal(reply.timing.remainingMs,870)
  assert.equal(reply.slotCheck.conflicts[0].overMs,10)
  assert.throws(()=>requireVoiceFit(cfg),/10ms/)
  assert.equal(cfg.voiceSlots[1].startMs,1500)
})

test('exact centisecond tracks fit a full minute but a real extra millisecond does not',()=>{
  const durations=[4440,7920,7920,7920,7920,7920,7920,8040]
  const segments=durations.map((ms,i)=>({id:'s'+i,seconds:ms/1000}))
  let endMs=0
  const slots=segments.map(({id},i)=>{
    const startMs=endMs
    endMs+=durations[i]
    return {id,startMs,endMs}
  })
  assert.equal(voiceTiming(segments,60,true).timing.remainingMs,0)
  assert.deepEqual(slotReport(segments,slots).slotCheck.conflicts,[])
  segments[0].seconds=4.441
  assert.equal(voiceTiming(segments,60,true).timing.remainingMs,-10)
  assert.equal(slotReport(segments,slots).slotCheck.conflicts[0].overMs,10)
})

test('voice batches never report a partial timeline as the whole script',async()=>{
  const slots=Array.from({length:25},(_,i)=>({id:'v'+i,text:'fixture',startMs:i*2000,endMs:i*2000+2000}))
  const cfg={voiceSlots:slots,pipeline:'animated-explainer',duration:50,scriptStamp:'current'}
  let calls=0
  const measure=(batch,seconds,blocked=false)=>measureVoice(cfg,{segments:batch},undefined,async()=>{
    calls++
    const segments=batch.map(({id})=>blocked?{id,status:'failed'}:{id,seconds,file:id+'.mp3',status:'cached'})
    return {segments,blocked,...voiceTiming(segments,50)}
  })
  await assert.rejects(measure(slots,1),/24/)
  assert.equal(calls,0)
  const last=await measure(slots.slice(-1),2.001)
  assert.equal(last.timing,undefined)
  assert.deepEqual(last.slotCheck.pending,slots.slice(0,24).map(s=>s.id))
  assert.throws(()=>requireVoiceFit(cfg),/openmontage_voice/)
  const full=await measure(slots.slice(0,24),1.999)
  assert.deepEqual(full.slotCheck.pending,[])
  assert.deepEqual(full.slotCheck.notMeasuredThisCall,['v24'])
  assert.equal(full.timing.cues.length,25)
  assert.equal(full.timing.remainingMs,-10)
  assert.equal(full.slotCheck.conflicts[0].id,'v24')
  assert.throws(()=>requireVoiceFit(cfg),/10ms/)
  const repaired=await measure(slots.slice(-1),2)
  assert.equal(repaired.timing.remainingMs,0)
  assert.doesNotThrow(()=>requireVoiceFit(cfg))
  const failed=await measure([slots[2]],0,true)
  assert.deepEqual(failed.slotCheck.pending,['v2'])
  assert.equal(failed.timing,undefined)
  assert.throws(()=>requireVoiceFit(cfg),/v2/)
})

test('64 approved segments fit three serial batches without losing earlier overruns or claims',async()=>{
  const slots=Array.from({length:64},(_,i)=>({id:'p'+i,text:'same',startMs:i*1000,endMs:i*1000+1000}))
  const cfg={voiceSlots:slots,pipeline:'animated-explainer',duration:64,scriptStamp:'first'}
  let reply
  for(const start of [0,24,48]){
    const segments=slots.slice(start,start+24)
    reply=await measureVoice(cfg,{segments},undefined,async()=>({segments:segments.map(({id})=>
      ({id,file:'shared.mp3',seconds:id==='p1'?1.001:0.999,status:'cached'}))}))
    assert.equal(reply.slotCheck.pending.length,Math.max(0,64-(start+24)))
    assert.deepEqual(reply.slotCheck.conflicts.map(c=>c.id),['p1'])
  }
  assert.equal(reply.timing.totalMs,64010)
  assert.equal(reply.timing.cues.length,64)
  assert.throws(()=>requireVoiceFit(cfg),/p1/)
})

test('trace separates draft validation, successful field patches and visual review',()=>{
  const rows=[]
  const push=(type,data={})=>rows.push({type,time:rows.length,data})
  push('turn/start')
  push('command/done',{text:'视频制作 · film-0123456789ab'})
  for(const [name,result] of [['openmontage_save',{saved:false,draft:true,issues:[{}]}],
                             ['openmontage_patch',{saved:true,validated:true}],['read_image',{}]]){
    push('tool/call',{name,callId:name})
    push('tool/result',{message:{toolCallId:name,content:[{type:'text',text:JSON.stringify(result)}]}})
  }
  const [t]=profile(rows)
  assert.equal(t.validation,1)
  assert.equal(t.patchesSaved,1)
  assert.equal(t.tools.read_image,1)
})

test('Film counts retries, spill files and failed checkpoint writes without leaking the payload',()=>{
  const rows=[]
  const push=(type,data={})=>rows.push({type,time:rows.length,data})
  push('turn/start')
  push('command/done',{text:'视频制作 · film-0123456789ab'})
  for(const failure of [{code:'TRANSPORT',message:'private'},{status:429,message:'private'}]){
    push('llm/retry',{failure});push('llm/retry-started')
  }
  for(const text of ['… /tmp/dsh-spill-private. Use read with offset/limit',
                      JSON.stringify({saved:true,checkpoint:{written:false,reason:'private'}}),
                      JSON.stringify({status:'awaiting_human'})])
    push('tool/result',{message:{content:[{type:'text',text}]}})
  push('turn/end')
  const [x]=profile(rows)
  assert.deepEqual([x.retries,x.limited,x.transport,x.spills,x.stageErrors,x.errors],[2,1,1,1,1,1])
  assert.equal(x.awaitingApproval,true)
  assert(!JSON.stringify(x).includes('private'))
})

test('preview trace separates an unchanged failed retry from a fresh review, without exposing content',()=>{
  const project='film-0123456789ab',revision='a'.repeat(64)
  const rows=[],emit=(type,time,data={})=>rows.push({type,time,data})
  let time=0
  const start=()=>{
    emit('turn/start',time++)
    emit('command/done',time++,{text:'视频制作 · '+project+' ｜ private'})
  }
  function call(name,args,body,error=false,delay=10){
    const callId='private'+time
    emit('tool/call',time,{callId,name,arguments:args})
    emit('tool/result',time+=delay,{message:{toolCallId:callId,isError:error,
      content:[{type:'text',text:typeof body==='string'?body:JSON.stringify(body)}]}})
  }
  const publish=(published=revision,draft=false)=>call('openmontage_assemble',{project,blocks:['private']},{draft,published})
  const preview=(times=[1,2],message='private error',delay=10,duration=30)=>call('openmontage_preview',
    JSON.stringify({project,times,duration}),message,!!message,delay)
  start()
  publish()
  preview()
  call('read_image',{},'private')
  preview([1,2],'private error',45)
  emit('turn/end',time++)
  assert.deepEqual(profile(rows)[0].preview,
    {serial:2,failures:2,failedMs:55,linkedFailures:2,repeatedFailures:1,repeatedMs:45})

  start()
  preview()
  preview()
  publish()
  preview()
  publish('b'.repeat(64))
  preview()
  preview([1,2],'private error',10,60)
  preview([2])
  preview([2],'another private error')
  preview([2],'')
  preview([2],'another private error')
  call('edit',{},'private')
  preview([2],'another private error')
  publish(revision,true)
  preview()
  preview()
  emit('turn/end',time++)
  const report=profile(rows)
  assert.deepEqual(report[1].preview,
    {serial:12,failures:11,failedMs:110,linkedFailures:6,repeatedFailures:0,repeatedMs:0})
  for(const secret of ['private',project,revision])assert(!JSON.stringify(report).includes(secret))
})

test('overlap, mismatched projects and orphan results break preview retry attribution',()=>{
  const project='film-0123456789ab',rows=[]
  const emit=(type,data={})=>rows.push({type,time:rows.length,data})
  const request=(callId,name,id=project)=>emit('tool/call',{callId,name,arguments:{project:id,times:[1]}})
  const finish=(toolCallId,body)=>emit('tool/result',{message:{toolCallId,isError:!body,
    content:[{type:'text',text:body?JSON.stringify(body):'same failure'}]}})
  emit('turn/start')
  emit('command/done',{text:'视频制作 · '+project})
  request('a','openmontage_assemble')
  finish('a',{draft:false,published:'a'.repeat(64)})
  request('b','openmontage_preview')
  finish('b')
  request('c','openmontage_preview')
  request('d','edit')
  finish('d',{})
  finish('c')
  request('e','openmontage_preview')
  finish('e')
  request('f','openmontage_preview','film-ffffffffffff')
  finish('f')
  request('g','openmontage_preview')
  const [t]=profile(rows,20)
  assert.equal(t.preview.serial,2)
  assert.equal(t.preview.linkedFailures,1)
  assert.equal(t.preview.repeatedFailures,0)
  assert.equal(t.pending.kind,'tool')
  assert.equal(t.toolMs,7)

  emit('turn/end')
  emit('turn/start')
  emit('command/done',{text:'视频制作 · '+project})
  const failed=id=>{request(id,'openmontage_preview');finish(id)}
  const published=key=>({draft:false,published:key.repeat(64)})
  request('first','openmontage_assemble')
  finish('first',published('a'))
  failed('p1')
  finish('orphan',published('b'))
  failed('p2')
  assert.equal(profile(rows)[1].preview.repeatedFailures,0)
  request('pending','openmontage_assemble')
  finish('orphan2',published('c'))
  finish('pending',published('d'))
  failed('p3')
  failed('p4')
  request('fresh','openmontage_assemble')
  finish('fresh',published('e'))
  failed('p5')
  failed('p6')
  const after=profile(rows)[1]
  assert.equal(after.toolMs,10)
  assert.deepEqual(after.preview,
    {serial:6,failures:6,failedMs:6,linkedFailures:3,repeatedFailures:1,repeatedMs:1})
})

test('trace separates rough, cut and review, excludes paper titles and missing usage',()=>{
  const rows=[]
  function push(type,time,data={}){rows.push({type,time,data})}
  function result(time,body){
    push('tool/result',time,{message:{content:[{type:'text',text:JSON.stringify(body)}]}})
  }
  push('turn/start',10)
  push('command/done',11,{text:'视频制作 · film-0123456789ab'})
  result(12,{paper:{figures:{count:2,cached:false,elapsed_ms:17,index:'private',limit:'private'}}})
  push('step/start',13)
  push('assistant/message',15,{usage:{inputTokens:9,outputTokens:4,cacheReadTokens:6}})
  result(16,{protected:true,version:1,technical_pass:true,rough:true})
  push('step/start',18)
  push('assistant/message',20,{usage:{inputTokens:11,outputTokens:8}})
  result(24,{protected:true,version:2,technical_pass:true,rough:false})
  push('step/start',25)
  push('assistant/message',26,{})
  result(27,{checkpoint:{stage:'compose',status:'awaiting_human'}})
  assert.equal(profile(rows)[0].reviewedMs,undefined)
  result(30,{checkpoint:{stage:'compose',status:'completed',written:true}})
  push('turn/end',31)
  const [t]=profile(rows)
  assert.deepEqual([t.firstRoughMs,t.firstRefinedMs,t.reviewedMs],[6,14,20])
  assert.deepEqual(t.paperFigures,{count:2,cached:false,elapsedMs:17})
  assert.deepEqual(t.tokensToRough,{inputTokens:9,outputTokens:4,cacheReadTokens:6})
  assert.deepEqual(t.tokensToCut,{inputTokens:20,outputTokens:12,cacheReadTokens:6})
  assert.equal(t.usageMissing,1)
  assert(!JSON.stringify(t).includes('private'))
})

test('overall spare time does not conceal a single slot overrun or mutate inputs',()=>{
  const input=Object.freeze([Object.freeze({id:'a',seconds:1.001}),Object.freeze({id:'b',seconds:.5})])
  const windows=[{id:'a',startMs:0,endMs:1000},{id:'b',startMs:1000,endMs:3000}]
  assert.ok(voiceTiming(input,3).timing.remainingMs>0)
  assert.deepEqual(slotReport(input,windows).slotCheck.conflicts,
    [{id:'a',reason:'overrun',overMs:10,measuredMs:1010,startMs:0,endMs:1000}])
  assert.deepEqual(slotReport(input.slice(1),windows).slotCheck.notMeasuredThisCall,['a'])
  assert.deepEqual(slotReport(input,undefined),{})
})
test('draft distinguishes a restarted turn from blocked speech without altering shots',()=>{
  const tracks=Object.create(null)
  assert.throws(()=>draftTracks({voice:'enabled'}),/openmontage_voice.*缓存/)
  assert.throws(()=>draftTracks({voice:'enabled',tracks}),/不自动重试/)
  tracks.a={file:'audio.mp3',seconds:1}
  assert.equal(draftTracks({voice:'enabled',tracks}),tracks)
  assert.equal(draftTracks({voice:'',tracks}),null)
})


test('automatic handoff reuses only the exact director text delivered this turn',()=>{
  const skill='skills/director.md',path=join('/engine',skill)
  const packet={skill,guide:'导演要求\n\nCheck sources.\n',required_fields:{brief:['sources']},
    contracts:{brief:{type:'object'}},human_approval_default:true,review_focus:['evidence']}
  const lines=packet.guide.trimEnd().split('\n').map((text,i)=>({number:i+1,text}))
  const read={value:{path,lines,offset:1,totalLines:3},content:[{type:'text',text:'1: 导演要求\n2: \n3: Check sources.'}]}
  const fresh=()=>new Map([[path,null]])
  const handoff=(reads,source=packet)=>{
    const out=structuredClone(source)
    reuseGuide(reads,'/engine',out)
    return out
  }
  for(const result of [
    {...read,isError:true},{...read,content:[{type:'text',text:'spill'}]},
    ...[{path:'/foreign/director.md'},{offset:2},{totalLines:4},{lines:lines.slice(1)},
        {lines:[lines[0],lines[2],lines[1]]}].map(patch=>({...read,value:{...read.value,...patch}}))
  ]){
    const reads=fresh()
    rememberGuide(reads,result)
    assert.deepEqual(handoff(reads),packet)
  }
  const reads=fresh()
  rememberGuide(reads,read)
  const {guide,...rest}=packet
  assert.deepEqual(handoff(reads),{...rest,guide_loaded:true})
  assert.equal(handoff(reads,{...packet,guide:guide+'updated'}).guide,guide+'updated')
  assert.equal(handoff(reads,{...packet,skill:'skills/other.md'}).guide,guide)
  assert.deepEqual(handoff(reads,{skill,read_skill:skill}),{skill,read_skill:skill})
  assert.deepEqual(handoff(fresh()),packet)
  reads.clear()
  assert.deepEqual(handoff(reads),packet)
})

test('script revisions only reuse an intact scene guide, never the previous approval or contract',()=>{
  const root='/engine',skill='skills/scenes.md',path=join(root,skill)
  const stage={name:'scene_plan',skill,guide:'Check axes.\n',contracts:{scene_plan:{version:1}}}
  const cp={stage:'script',status:'completed',written:true,next_stage:stage}
  const save={saved:true,checkpoint:cp}
  const show=value=>({value,content:[{type:'text',text:JSON.stringify(value)}]})
  const repeat=(op,result,updated={},parent)=>{
    const reads=new Map([[path,null]])
    rememberScriptHandoff(reads,root,{name:'openmontage_'+op,parent},result)
    const next={...stage,...updated}
    reuseGuide(reads,root,next)
    return next
  }
  for(const [op,value] of [['save',save],['patch',save],['checkpoint',cp]]){
    const changed={contracts:{scene_plan:{version:2}},required_fields:['new requirement']}
    assert.deepEqual(repeat(op,show(value),changed),{name:stage.name,skill,...changed,guide_loaded:true})
    assert.equal(repeat(op,show(value),{guide:'New rules.'}).guide,'New rules.')
    assert.deepEqual(repeat(op,show(value),{},{token:Symbol()}),stage)
  }
  for(const result of [
    {...show(save),isError:true},{...show(save),content:[{type:'text',text:'truncated'}]},
    {...show(save),content:[...show(save).content,{type:'text',text:'partial'}]},
    {...show(save),content:show(cp).content},show({...save,saved:false}),
    ...[{written:false},{status:'awaiting_human'},{stage:'proposal'},
        {next_stage:{...stage,skill:'skills/other.md'}},{next_stage:{...stage,name:'edit'}}]
      .map(change=>show({...save,checkpoint:{...cp,...change}}))
  ])assert.deepEqual(repeat('save',result),stage)
  assert.deepEqual(repeat('stage',show(save)),stage)
  const reads=new Map([[path,null]])
  rememberScriptHandoff(reads,root,{name:'openmontage_save'},show(save))
  assert.match(reads.get(path),/^[a-f0-9]{64}$/)
  reads.clear()
  const fresh={...stage}
  reuseGuide(reads,root,fresh)
  assert.deepEqual(fresh,stage)
})
