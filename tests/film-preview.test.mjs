import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {mkdtemp,mkdir,writeFile,realpath,rm,utimes} from 'node:fs/promises'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {createHash} from 'node:crypto'
import vm from 'node:vm'
import {setTimeout as delay} from 'node:timers/promises'
import {inventory} from '../host/library.mjs'

const sid='film-qa',id='film-001122334455'
const code=readFileSync(new URL('../plugins/film/dsh-film-studio/client.js',import.meta.url),'utf8')
const bytes=Buffer.concat(['ftyp','mdat','moov'].map(type=>{
  const box=Buffer.alloc(44);box.writeUInt32BE(44);box.write(type,4);return box
}))

test('only the bound session sees newer, named work exports, never assets or temporary files',async t=>{
  const root=await realpath(await mkdtemp(join(tmpdir(),'film-work-')))
  t.after(()=>rm(root,{recursive:true,force:true}))
  const p=join(root,'projects',id),vault=join(root,'film-library',id)
  for(const dir of [vault,join(p,'hyperframes'),join(p,'renders')])await mkdir(dir,{recursive:true})
  await writeFile(join(p,'.film-session'),createHash('sha256').update(sid).digest('hex'))
  const put=async(file,time)=>{await writeFile(file,bytes);await utimes(file,time,time)}
  await put(join(vault,'cut-v2.mp4'),200)
  await put(join(p,'renders','previous.mp4'),100)
  for(const name of ['renders/draft-a.mp4','hyperframes/asset.mp4','input.mp4','hyperframes/render-v9.partial.mp4'])
    await put(join(p,name),400)
  const list=async()=> (await inventory(root,id,sid,'previews')).entries.map(e=>e.name)
  await assert.rejects(inventory(root,id,'another','previews'),/session/)
  await assert.rejects(inventory(root,id+'/renders',sid,'previews'),/scope/)
  assert.deepEqual(await list(),[])
  await put(join(p,'hyperframes/render-v3.mp4'),300)
  assert.deepEqual(await list(),['render-v3.mp4'])
  await put(join(p,'cut-v3-refined.mp4'),310)
  assert.equal((await list())[0],'cut-v3-refined.mp4')
  await put(join(p,'renders','delivery.mp4'),320)
  assert.equal((await list())[0],'delivery.mp4')
  await put(join(vault,'cut-v3.mp4'),330)
  assert.deepEqual(await list(),[])
})

// Execute the real projection and watch loop, including its MP4 probe, in a mock DSH session.
function board(t,win=false){
  const root=win?'C:/QA/studio':'/home/film/mon5'
  const native=s=>win?s.replaceAll('/','\\'):s
  const dir=root+'/projects/'+id,vault=root+'/film-library/'+id
  const files=new Map(),watches=new Map()
  let count=0,listener,studio,seq=0
  const put=(path,data=bytes)=>files.set(path,{data,version:'opaque-'+ ++count})
  put(vault+'/rough-v1.mp4');put(vault+'/cut-v2.mp4')
  const rows=[],send=(type,data={})=>{
    const row={type:'event',event:{seq:++seq,type,data,time:Date.now()}}
    rows.push(row);listener?.()
  }
  send('command/done',{kind:'success',text:'视频制作 · '+id+' ｜ QA'})
  send('turn/end',{reason:{kind:'completed'}})
  const eventSource={getSnapshot:()=>({entries:rows,change:{kind:'append',entries:rows.slice(-1)},hasMore:false}),
    subscribe:fn=>{listener=fn;return()=>{}}}
  const api={
    list:async(_,{path})=>({ok:true,value:{entries:path===dir?[{name:'hyperframes',type:'directory'}]:
      [...files.keys()].filter(k=>k.startsWith(path+'/')&&!k.slice(path.length+1).includes('/'))
        .map(k=>({name:k.split('/').at(-1),type:'file'}))}}),
    stat:async(_,{path})=>{
      const f=files.get(path)
      return f?{ok:true,value:{absolutePath:native(path),version:f.version,bytes:f.data.length}}:{ok:false}
    },
    readBytes:async(_,{path},{range:{offset,length}})=>{
      const r=await api.stat(null,{path})
      return {ok:true,value:{...r.value,offset,data:files.get(path).data.subarray(offset,offset+length)}}
    }
  }
  const ctx={sessions:{binding:()=>({eventSource})},sidebarRight:{openTab(){}},
    remote:{workspaceFiles:api,$stream:({name})=>{
      let wake,done=false
      return {dispose(){done=true;wake?.()},async *[Symbol.asyncIterator](){
        while(!done){await new Promise(resolve=>{wake=resolve;watches.set(name,resolve)})
          if(!done)yield {value:{kind:'change'}}
        }
      }}
    }}}
  const window={dshDesktopBoot:{filmRoot:root},__ModuleLoader__:{load:({factory})=>{studio=factory(()=>({}))}}}
  const fetch=async url=>{
    const q=new URL(url,'https://fixture.invalid/').searchParams
    assert.deepEqual([q.get('source'),q.get('dir'),q.get('session')],['previews',id,sid])
    const entries=[...files.keys()].filter(k=>k.startsWith(dir+'/')).map(path=>{
      const name=path.split('/').at(-1)
      return {name,folder:path.slice(dir.length+1,-name.length).replace(/\/$/,'')}
    })
    return {ok:true,json:async()=>({entries})}
  }
  const hook="  return {inject:['slots'"
  vm.runInNewContext(code.replace(hook,'  return {connect,currentMovie,outputName}\n'+hook),
    {window,fetch,location:{protocol:'dsh-app:'},URLSearchParams,AbortController,Uint8Array,TextDecoder,
      setTimeout,clearTimeout,setInterval,clearInterval})
  const feed=studio.connect(ctx,sid,()=>true)
  t.after(()=>feed.stop())
  const wait=async(fn,reason)=>{
    const end=Date.now()+3500
    while(!fn(feed.snapshot())){if(Date.now()>end)assert.fail(reason);await delay(20)}
  }
  const changed=path=>watches.get('film '+path)?.()
  return {dir,vault,put,send,changed,wait,feed,studio,files,native}
}

for(const win of [false,true])test('V2 → working V3 → protected V3, including a late mux ('+(win?'Windows':'POSIX')+')',async t=>{
  const {dir,vault,feed,studio,put,changed,wait,send,files,native}=board(t,win)
  const work=dir+'/hyperframes/render-v3.mp4',final=vault+'/cut-v3.mp4'
  await wait(s=>s.active===vault+'/cut-v2.mp4','missing previous archive')
  send('turn/start')
  send('tool/call',{name:win?'powershell':'bash',callId:'b',arguments:{command:'hyperframes render --output '+native(work)}})
  put(work,bytes.subarray(0,100))
  send('turn/end',{reason:{kind:'completed'}})
  await delay(440)
  assert.equal(feed.snapshot().revision,1)
  assert.equal(feed.snapshot().active,vault+'/cut-v2.mp4')
  put(work) // No directory event: final bytes can arrive after turn/end.
  await wait(s=>s.active===work,'working export must appear without a manual refresh')
  const s=feed.snapshot()
  assert.equal(s.items.length,2)
  assert.equal(studio.currentMovie(s),undefined)
  assert.equal(s.checked,false)
  assert.equal(s.finalApproved,false)
  assert.equal(s.output,'')
  const previous=s.preview.key
  put(work)
  changed(dir+'/hyperframes')
  await wait(s=>s.preview?.key!==previous&&s.active===work,'same-name replacement must reload')
  files.delete(work);put(final);changed(vault)
  await wait(s=>s.active===final&&s.items.length===3,'archive should supersede working preview')
  assert.equal(studio.currentMovie(feed.snapshot()).name,'cut-v3.mp4')
  assert.equal(studio.outputName(id,native(final)),'cut-v3.mp4')
  assert.equal(studio.outputName(id,native(work)),'')
})

test('a pinned older version survives new arrivals and a cold start discovers a work copy',async t=>{
  const {dir,vault,feed,wait,put,changed,studio}=board(t)
  const work=dir+'/cut-v3-refined.mp4',v1=vault+'/rough-v1.mp4'
  put(work)
  await wait(s=>s.active===work,'recover work preview on reopen')
  assert.equal(studio.currentMovie(feed.snapshot()),undefined)
  feed.select(v1)
  put(vault+'/cut-v3.mp4');changed(vault)
  await wait(s=>s.items.length===3,'new version listed')
  assert.equal(feed.snapshot().active,v1)
})

test('auto-follow does not interrupt playback of a protected version',async t=>{
  const {vault,feed,wait,put,changed}=board(t)
  await wait(s=>s.active===vault+'/cut-v2.mp4','missing previous archive')
  const item=feed.snapshot().items[0]
  feed.playback(item.key,true)
  put(vault+'/cut-v3.mp4');changed(vault)
  await wait(s=>s.items.length===3,'new protected version not listed')
  assert.equal(feed.snapshot().active,item.path)
  feed.playback(item.key,false)
  put(vault+'/cut-v4.mp4');changed(vault)
  await wait(s=>s.active===vault+'/cut-v4.mp4','idle player did not advance')
})
