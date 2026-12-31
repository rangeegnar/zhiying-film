import test from 'node:test'
import assert from 'node:assert/strict'
import {join} from 'node:path'
import {rememberGuide,reuseGuide} from '../plugins/film/dsh-film-engine/guides.js'
import {voiceTiming,slotReport,draftTracks} from '../plugins/film/dsh-film-engine/timing.js'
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
