import test,{before,after} from 'node:test'
import assert from 'node:assert/strict'
import {registerHooks} from 'node:module'
import {join} from 'node:path'
import {tmpdir} from 'node:os'
import {mkdir,mkdtemp,readFile,realpath,rm,unlink,writeFile} from 'node:fs/promises'
import {measureVoice,requireVoiceFit} from '../plugins/film/dsh-film-engine/timing.js'
import {resolveGate,recordReceipt} from '../plugins/film/dsh-film-engine/approval.js'

// Keep the real queue, disk cache, measurements and approval gates. Only the
// DSH import and ffprobe are stubs: a fixture byte denotes hundredths of a second.
let root,speak,probes=0,project=0
export const defineTool=t=>t
export function execFile(_cmd,args,_opts,done){
  probes++
  readFile(args.at(-1)).then(bytes=>done(null,{stdout:JSON.stringify({
    streams:[{codec_name:'mp3'}],format:{duration:bytes[0]/100}
  })}),done)
}
before(async()=>{
  root=await realpath(await mkdtemp(join(tmpdir(),'film-retake-')))
  const cloud=new URL('../plugins/film/dsh-film-engine/cloud.js',import.meta.url)
  const hook=registerHooks({resolve(id,ctx,next){
    if(ctx.parentURL===cloud.href&&(id==='node:child_process'||id.endsWith('/dsh-tools/lib/index.js')))
      return {url:import.meta.url,shortCircuit:true}
    return next(id,ctx)
  }})
  const prior=process.env.FILM_ENGINE_ROOT
  try{
    process.env.FILM_ENGINE_ROOT=root
    speak=(await import(cloud)).speak
  }finally{
    hook.deregister()
    if(prior===undefined)delete process.env.FILM_ENGINE_ROOT
    else process.env.FILM_ENGINE_ROOT=prior
  }
})
after(async()=>{if(root)await rm(root,{recursive:true,force:true})})

const a={id:'a',text:'fixture'},b={...a,id:'b'},again={...a,retake:true}
async function setup(){
  const id='film-'+String(++project).padStart(12,'0'),dir=join(root,'projects',id)
  await mkdir(dir,{recursive:true})
  await writeFile(join(dir,'.dsh-openmontage'),'fixture')
  let calls=0
  const cfg={id,prepared:true,pipeline:'animated-explainer',voice:true,duration:6,mode:'全自动制作',
    stages:{script:{primary:'script'},scene_plan:{primary:'scene_plan'}},done:new Set(),
    speech:{provider:'test',model:'test',id:'one',synthesize:async()=>Buffer.alloc(100,++calls===1?225:125)}}
  const exec={signal:new AbortController().signal,concludeTurn(){assert.fail()}}
  async function approve(stamp,slots){
    const cp=await resolveGate({},cfg,exec,{stage:'script',previous:cfg.scriptStamp,revision:stamp},'QA',
      async()=>({stage:'script',status:'completed',written:true,scriptStamp:stamp,voiceSlots:slots}))
    recordReceipt(cfg,'script',cp)
    assert.throws(()=>requireVoiceFit(cfg),/openmontage_voice/)
  }
  const measure=(...segments)=>measureVoice(cfg,{segments},exec.signal,speak)
  await approve('v1',[{...a,startMs:0,endMs:1500},{...b,startMs:1500,endMs:6000}])
  return {cfg,measure,approve,calls:()=>calls}
}

test('a retake survives a timing revision but the old measurement does not',async()=>{
  const {cfg,measure,approve,calls}=await setup()
  const initial=await measure(a,b)
  assert.equal(initial.unique,1)
  assert.throws(()=>requireVoiceFit(cfg),/750ms/)
  const [take]=(await measure(again)).segments
  requireVoiceFit(cfg)
  await approve('v2',[{...a,startMs:0,endMs:2000},{...b,startMs:2000,endMs:6000}])
  const before=probes
  const checked=await measure(b,a)
  assert.equal(probes-before,2)
  assert.equal(checked.segments[1].file,take.file)
  assert.equal(checked.segments[0].file,initial.segments[0].file)
  assert.equal(checked.segments[1].status,'cached')
  assert.equal(checked.timing.totalMs,3500)
  assert.equal(calls(),2)
  requireVoiceFit(cfg)
})

test('a missing or replaced take blocks without falling back or buying a replacement',async()=>{
  const {cfg,measure,calls}=await setup()
  await measure(a,b)
  const [take]=(await measure(again)).segments
  const path=join(root,take.file)
  for(const damage of [()=>writeFile(path,Buffer.alloc(100,11)),()=>unlink(path)]){
    await damage()
    const failed=await measure(a)
    assert.equal(failed.blocked,true)
    assert.equal(failed.segments[0].status,'failed')
    assert.throws(()=>requireVoiceFit(cfg),/openmontage_voice/)
    assert.equal(calls(),2)
  }
  const [fresh]=(await measure(again)).segments
  assert.notEqual(fresh.file,take.file)
  assert.equal((await measure(a)).segments[0].file,fresh.file)
  assert.equal(calls(),3)
})

test('a missing take without an original never triggers an implicit synthesis',async()=>{
  const {measure,calls}=await setup()
  const [take]=(await measure(again)).segments
  await unlink(join(root,take.file))
  assert.equal((await measure(a)).blocked,true)
  assert.equal(calls(),1)
})

test('a superseded retake cannot change selection; other text, voices and turns stay independent',async()=>{
  const {cfg,measure,approve}=await setup()
  const [original]=(await measure(a)).segments
  const [take]=(await measure(again)).segments
  const synth=cfg.speech.synthesize
  cfg.speech.synthesize=async()=>{
    await approve('v2',[{...a,startMs:0,endMs:3000}])
    return Buffer.alloc(100,15)
  }
  await assert.rejects(measure(again),/脚本已变更/)
  cfg.speech.synthesize=synth
  assert.equal((await measure(a)).segments[0].file,take.file)
  const other=await measureVoice({...cfg,tracks:undefined},{segments:[a]},undefined,speak)
  assert.equal(other.segments[0].file,original.file)
  cfg.speech.id='two'
  assert.equal((await measure(a)).segments[0].status,'generated')
  cfg.speech.id='one'
  const changed={...a,text:'different'}
  await approve('v3',[{...changed,startMs:0,endMs:3000}])
  assert.equal((await measure(changed)).segments[0].status,'generated')
})
