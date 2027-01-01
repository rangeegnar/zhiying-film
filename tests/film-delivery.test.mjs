import {test} from 'node:test'
import assert from 'node:assert/strict'
import {registerHooks} from 'node:module'

// Capture worker requests at the real Film registry boundary, without a DSH
// installation. Non-gated fixture saves produce the receipts for this turn.
export const defineTool=tool=>tool
export class AgentToolRegistry extends Map {
  register(tool){this.set(tool.name,tool)}
}
export function apply(ctx){
  for(const op of ['save','assemble','preview','render']){
    ctx.tools.register({name:'openmontage_'+op,parameters:{properties:{}},
      execute:args=>op==='save'?{checkpoint:{stage:args.artifact,written:true,status:'completed'}}:args})
  }
}

test('Film supplies the same non-authorable media intent to both workers',async()=>{
  const before=process.env.FILM_ENGINE_ROOT
  const hook=registerHooks({resolve(id,ctx,next){
    if(id.includes('/@deepseek-ai/dsh-tools/')||id.endsWith('/dsh-openmontage/index.js'))
      return {url:import.meta.url,shortCircuit:true}
    return next(id,ctx)
  }})
  let tools,engine
  try{
    process.env.FILM_ENGINE_ROOT=process.cwd()
    const film=await import('../plugins/film/dsh-film-engine/index.js')
    film.apply({on(){},effect:f=>f(),tools:{guard(){},include:r=>{tools=r}},
                reflect:{provide:(_,e)=>{engine=e}}})
  }finally{
    hook.deregister()
    if(before===undefined)delete process.env.FILM_ENGINE_ROOT
    else process.env.FILM_ENGINE_ROOT=before
  }
  for(const voice of [false,true]){
    const agent={ctx:{systemPrompt:{section:()=>()=>{}}}}
    const track={id:'a',text:'line',file:'projects/test/assets/audio/take.mp3',seconds:1,sha256:'verified'}
    engine.start(agent,{id:'test',voice,mode:'全自动制作',duration:5,format:'1920×1080',prepared:true,
      pipeline:'animated-explainer',stages:{scene_plan:{primary:'scene_plan'},edit:{primary:'edit'}},
      scriptStamp:'approved',voiceSlots:[{id:'a',text:'line',startMs:0,endMs:2000}],tracks:{a:track}})
    const call=(op,args)=>tools.get('openmontage_'+op).execute(args,{agent})
    for(const artifact of ['scene_plan','edit'])await call('save',{artifact,review:'QA'})
    const forged={needsAudio:!voice,duration:99,format:'other',voiceHashes:{bad:'unverified'}}
    const params=await call('preview',forged)
    assert.deepEqual(params,JSON.parse(JSON.stringify(params)))
    assert.deepEqual(params,await call('render',forged))
    assert.equal(params.needsAudio,voice)
    assert.equal(params.duration,5)
    assert.equal(params.format,'1920×1080')
    assert.deepEqual(params.voiceHashes,voice?{'take.mp3':'verified'}:undefined)
    const slot={voiceBlock:'sound',tracks:{a:'user-provided'}}
    if(voice){
      assert.deepEqual((await call('assemble',slot)).tracks,{a:track})
      await assert.rejects(call('assemble',{...slot,fromRough:'rough-v1.mp4'}))
    }else await assert.rejects(call('assemble',slot))
    engine.finish(agent)
  }
})
