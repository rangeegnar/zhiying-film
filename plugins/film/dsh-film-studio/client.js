// DSH right-pane extension. Only /film creates a project. Project-scoped
// operations can start another production pass without another slash command.
// No private DOM access, page patch, custom server, or reasoning text.
window.__ModuleLoader__.load({id:'dsh-film-studio',factory:require=>{
  'use strict'
  const R=require('react'),h=R.createElement
  const {Button,Pill,SegmentedControl,Switch,Input,Menu,IconChevronDownOutlineRegular,StateDot,DisclosureRow,Modal,IconPlayOutlineRegular,
    IconDownloadOutlineRegular,IconRefreshOutlineRegular,IconStopFillRegular}=require('@deepseek-ai/dsh-client-ui-primitives/client')
  const ID='dsh-film-studio',KIND='montage-video',ROOT=window.dshDesktopBoot?.filmRoot||'/home/film/mon5',BASE=ROOT+'/projects',LIBRARY=ROOT+'/film-library'
  const MB=1024*1024,MAX=256*MB
  // DSH returns canonical native paths; the desktop boot manifest uses slashes.
  // Do not lower-case paths or collapse components (including .. and symlinks).
  const portable=path=>typeof path==='string'&&/^[a-z]:[\\/]/i.test(ROOT)?path.replaceAll('\\','/'):path
  const validId=x=>typeof x==='string' && /^[a-z0-9][a-z0-9-]{0,63}$/.test(x) && x!=='demos'
  const clock=t=>{const n=Math.max(0,Math.floor(t||0));return Math.floor(n/60)+':'+String(n%60).padStart(2,'0')}
  const style={
    row:{display:'flex',alignItems:'center',gap:8,flexWrap:'wrap'},
    note:{fontSize:'var(--dsh-content-font-size-secondary,13px)',color:'var(--dsw-alias-label-tertiary)',lineHeight:1.6},
    content:{fontSize:'var(--dsh-content-font-size,14px)',color:'var(--dsw-alias-label-secondary)',lineHeight:1.65,overflowWrap:'anywhere'},
    grid:{display:'grid',minWidth:0,gap:12}
  }
  const str=(x,n=380)=>typeof x==='string'?x.slice(0,n):''
  const summary=/^视频制作 · (film-[0-9a-f]{12}) ｜ ([^\n]{1,1300})$/
  const eventTime=e=>e.time>1e12?e.time:Date.now()
  const video=s=>typeof s==='string' && !/^(?:draft(?:[_.-]|$)|temp[_.-]|partial[_.-]|tmp[_.-]|video-only\.)/i.test(s)
    && !/(?:[_.-](?:draft(?:[_.-]v?\d+)?|partial|temp|tmp|part))\.mp4$/i.test(s)
    && /^[\p{L}\p{N}_-][\p{L}\p{N}_. ()-]{0,160}\.mp4$/iu.test(s)
  function ok(r){
    if(!r?.ok)throw new Error(r?.error?.code||'workspace unavailable')
    return r.value
  }
  async function bytes(api,sid,item,offset,length,signal){
    const r=ok(await api.readBytes(sid,{path:item.path},{range:{offset,length}},signal))
    if(portable(r.absolutePath)!==item.path || r.version!==item.version || r.offset!==offset || r.bytes!==item.bytes ||
        !(r.data instanceof Uint8Array) || r.data.length!==length)throw new Error('changed')
    return r.data
  }
  // Probe only top-level ISO BMFF headers. Refuse truncated mdat/moov and incomplete writes.
  async function complete(api,sid,item,signal){
    let pos=0,ftyp=false,moov=false,mdat=false
    for(let i=0;i<64 && pos+8<=item.bytes;i++){
      const buf=await bytes(api,sid,item,pos,Math.min(16,item.bytes-pos),signal)
      const view=new DataView(buf.buffer,buf.byteOffset,buf.byteLength)
      let n=view.getUint32(0),kind=String.fromCharCode(...buf.subarray(4,8)),header=8
      if(n===1){if(buf.length<16)return false; n=Number(view.getBigUint64(8));header=16}
      else if(n===0)n=item.bytes-pos
      if(!Number.isSafeInteger(n)||n<header||n>item.bytes-pos)return false
      if(kind==='ftyp')ftyp=true
      if(kind==='moov'&&n>header)moov=true
      if(kind==='mdat'&&n>header)mdat=true
      pos+=n
    }
    return pos===item.bytes && ftyp && moov && mdat
  }
  async function transfer(feed,item,signal,write,progress){
    const count=item.bytes
    for(let off=0;off<count;){
      signal.throwIfAborted()
      const part=await bytes(feed.api,feed.sid,item,off,Math.min(MB,count-off),signal)
      signal.throwIfAborted()
      await write(part)
      off+=part.length
      progress(Math.floor(off/count*100))
    }
  }

  const keys=['research_brief','proposal_packet','script','scene_plan','asset_manifest','edit_decisions','render_report','final_review']
  // Workspace versions are opaque, not timestamps. Directory listing order is
  // also unspecified. Compare numbered siblings without the .mp4 extension.
  const natural=new Intl.Collator('en',{numeric:true,sensitivity:'base'})
  function versionOf(name){
    const stem=name.replace(/\.mp4$/i,'')
    const suffix=stem.match(/^(.*?)[_. -]v(\d+)$/i)
    return [suffix?.[1]||stem,suffix?Number(suffix[2]):1]
  }
  function outputName(id,path){
    if(typeof path!=='string')return ''
    path=portable(path)
    const name=path.split('/').at(-1),relative='projects/'+id+'/renders/'+name
    const archived='film-library/'+id+'/'+name
    return video(name)&&[relative,ROOT+'/'+relative,archived,ROOT+'/'+archived,name].includes(path)?name:''
  }
  function archiveCut(id,path){
    const name=outputName(id,path)
    return /^cut-v[1-9]\d*\.mp4$/.test(name)&&['film-library/'+id+'/'+name,LIBRARY+'/'+id+'/'+name].includes(portable(path))?name:''
  }
  function delivered(s,item){
    return s.finalApproved&&item?.name===s.output&&item?.path===LIBRARY+'/'+s.id+'/'+s.output
  }
  function preferredMovie(s,{items,preview}=s){
    // Use this scan's preview, even when it has just disappeared. If a
    // reviewed cut is missing, don't silently play a different archive.
    return preview||(s.finalApproved?items.find(m=>delivered(s,m)):items[0])
  }
  function toolArgs(d){
    try{return (typeof d.arguments==='string'?JSON.parse(d.arguments):d.arguments)||{}}catch{return {}}
  }
  // Do not infer intent from chat text. Only bind to an existing task in this
  // session, and only for film work. Ordinary read-only questions stay idle.
  function filmTarget(d,args,history){
    if(/^openmontage_(prepare|voice|draft|render|review)$/.test(d.name)){
      const job=history.get(args.project)
      if(d.name==='openmontage_review'&&job?.status!=='running')return
      return job
    }
    if(d.name==='present'){
      if(!Array.isArray(args.files))return
      return [...history.values()].find(job=>args.files.some(f=>{
        const name=typeof f?.path==='string'&&portable(f.path).includes('/')&&outputName(job.id,f.path)
        return name&&(job.status==='running'||name!==job.output)
      }))
    }
    const shell=d.name==='bash'||d.name==='powershell'
    if(!shell&&!['write','edit'].includes(d.name))return
    const path=portable(shell?args.command:args.path||args.file_path)
    if(typeof path!=='string')return
    const ids=path.matchAll(/(?:^|[\s/'"=])projects\/(film-[a-f0-9]{12})(?=\/|[\s'"]|$)/g)
    for(const [,id] of ids){
      if(!history.has(id))continue
      if(shell?!/(?:\bbuild_hf\w*\.py\b|\bhyperframes\s+render\b|\bffmpeg(?:\.exe)?\b[^\n]*(?:\brenders\/|\bhyperframes\/|\/(?:render|cut)-v\d+)|(?:\b(?:cp|mv|tee|sed\s+-i)\b|>)[^\n]*(?:\bhyperframes\/|\brenders\/|\bartifacts\/))/i.test(path)
              :!/(?:\/hyperframes\/|\/artifacts\/|\/renders\/|\/scripts\/build|\/assets\/)/.test(path))continue
      return history.get(id)
    }
  }
  const stageTitles=new Map(Object.entries({research:'研究分析',proposal:'视觉方案',script:'旁白脚本',scene_plan:'分镜设计',assets:'素材',edit:'剪辑',compose:'合成',publish:'交付'}))
  function retryLabel(data){
    const reason=data.failure?.status===429?'模型限流':data.failure?.code==='TRANSPORT'?'连接中断':'模型请求未完成'
    return reason+'，第 '+(Number.isSafeInteger(data.retry)?data.retry:1)+' 次重试'
  }
  function roundState(start){
    return {start,end:0,status:'running',awaiting:'',retryLabel:'',modelSince:0,steps:{},issues:[],checked:false,finalApproved:false,lastCut:'',activity:[],tool:'',notice:'',output:'',checkedFor:''}
  }
  // Projection from Session events. Never inspect user prompts, assistant chunks or internal traces.
  function connect(ctx,sid,isSelected){
    const api=ctx.remote.workspaceFiles,signalOwner=new AbortController(),signal=signalOwner.signal
    const subs=new Set(),watches=new Map(),blobs=new Map(),history=new Map(),calls=new Map(),docsCache=new Map()
    let state={sid,activity:[],items:[],audio:[],docs:{},versions:[],status:'none',id:'',active:'',pending:''}
    let ended=false,stop,latest=-1,selectedJob='',timer,busy=false,rerun=false,checkLater,stale=0
    let turnStart=0,turnProject='',scanned=false,verifyLater=0,settleUntil=0,playing=''
    const storage='dsh-film-v1:'+sid
    // Per-Session library. Never discover projects by scanning the shared workspace.
    const cards=new Map()
    let source,firstSeen=Infinity,requested=false,loading=false,projecting=false,preferred=''
    function catalog(){
      return [...history.values()].reverse().map(j=>({
        id:j.id,created:j.created||j.start,status:j.status,output:j.output,...cards.get(j.id)
      }))
    }
    const patch=data=>{
      if(ended||projecting)return
      state={...state,...data};for(const fn of subs)fn()
    }
    function schedule(ms=100){
      if(ended)return
      clearTimeout(timer)
      timer=setTimeout(scan,ms)
    }
    function reveal(count=0){
      if(ended||!isSelected())return
      try{ctx.sidebarRight.openTab(KIND,{revealIfOpened:true})}
      catch{if(count<5)setTimeout(()=>reveal(count+1),200)}
    }
    function remember(){
      try{
        // Only a warm-start hint. The authoritative index is the native event log.
        const list=[...history.values()].map(({activity,tool,...saved})=>saved)
        if(list.length)sessionStorage.setItem(storage,JSON.stringify(list))
      }catch{}
    }
    function unwatch(){
      for(const s of watches.values())void s.dispose()
      watches.clear()
    }
    function choose(id){
      const job=history.get(id)
      if(!job)return
      if(id!==selectedJob){
        selectedJob=id;scanned=false;verifyLater=0;settleUntil=0;playing='';stale++;blobs.clear();docsCache.clear();unwatch()
        patch({items:[],audio:[],docs:{},active:'',preview:null,broken:false,started:false,hasSource:false,reading:true})
      }
      patch({revision:0,output:'',checkedFor:'',finalApproved:false,tool:'',notice:'',activity:[],...job,versions:[...history.keys()].reverse(),projects:catalog(),pending:''})
      schedule(15)
    }
    const ongoing=()=>turnProject||[...history.keys()].at(-1)
    function update(job,more){
      Object.assign(job,more)
      if(projecting)return
      if('status' in more||'output' in more)patch({...(job.id===selectedJob?more:{}),projects:catalog()})
      else if(job.id===selectedJob)patch(more)
    }
    function watch(path){
      if(watches.has(path)||ended)return
      const stream=ctx.remote.$stream({name:'film '+path,open:l=>api.changes(sid,{path},l),ended:()=>new Error('film watch ended')})
      watches.set(path,stream)
      ;(async()=>{
        try{
          for await(const x of stream){
            if(ended||watches.get(path)!==stream)break
            if(x.value.kind==='ready')x.accept()
            schedule(115)
          }
        }catch{/* Reconcile on Session events or via a bounded fallback. */}
        finally{
          if(watches.get(path)===stream){
            watches.delete(path)
            if(!ended&&path.endsWith('/renders'))schedule(3500)
          }
          await stream.dispose()
        }
      })().catch(()=>{})
    }
    const inventory=async(source,dir)=>{
      const query=new URLSearchParams({session:sid,source,dir})
      const result=await fetch('/zhiying/film-files?'+query,{signal,cache:'no-store'})
      if(!result.ok)throw Error('project unavailable')
      return (await result.json()).entries
    }
    const list=async path=>{
      const response=await api.list(sid,{path},signal)
      if(response?.ok)return response.value.entries
      // Directory listings are workspace-bound; a Film library can be outside it.
      // The local desktop endpoint returns only this session's project inventory.
      const source=path.startsWith(BASE+'/')?'projects':path.startsWith(LIBRARY+'/')?'film-library':null
      if(!source||location.protocol!=='dsh-app:')return ok(response).entries
      const dir=path.slice((source==='projects'?BASE:LIBRARY).length+1)
      return inventory(source,dir)
    }
    async function stat(path){
      const info=ok(await api.stat(sid,{path},signal))
      if(portable(info.absolutePath)!==path||!Number.isSafeInteger(info.bytes)||info.bytes<1)throw new Error('unreadable')
      return {path,name:path.split('/').at(-1),bytes:info.bytes,version:info.version,key:path+'\n'+info.version}
    }
    async function readDocs(dir,version){
      const docs={},files=await list(dir).catch(()=>[])
      if(version!==stale)return docs
      if(files.length)watch(dir)
      await Promise.all(keys.map(async k=>{
        if(!files.some(e=>e.name===k+'.json'&&e.type==='file'))return
        try{
          const meta=await stat(dir+'/'+k+'.json')
          if(meta.bytes>MB||version!==stale)return
          if(!docsCache.has(meta.key)){
            const data=await bytes(api,sid,meta,0,meta.bytes,signal)
            const value=JSON.parse(new TextDecoder().decode(data))
            if(value&&typeof value==='object'&&version===stale){
              for(const key of docsCache.keys())if(key.startsWith(meta.path+'\n'))docsCache.delete(key)
              docsCache.set(meta.key,value)
            }
          }
          docs[k]=docsCache.get(meta.key)
        }catch{/* A partially written JSON file will be re-read on its next change. */}
      }))
      return docs
    }
    async function media(dir,kind,rev){
      const batch=Date.now()
      const working=kind==='preview'
      const files=await (working?inventory('previews',selectedJob):list(dir)).catch(()=>null)
      if(!files||rev!==stale)return []
      watch(dir)
      const movies=kind!=='audio',arr=[]
      for(const entry of files){
        if(ended||rev!==stale)return []
        if(working?!['','hyperframes','renders'].includes(entry.folder):entry.type!=='file')continue
        if(!(movies?video(entry.name):/^[\w.-]+\.mp3$/i.test(entry.name)))continue
        try{
          const folder=working&&entry.folder?dir+'/'+entry.folder:dir
          const item=await stat(folder+'/'+entry.name)
          let old=blobs.get(item.path)
          if(old?.key!==item.key){
            if(movies){
              if(!await complete(api,sid,item,signal)){
                // Finalization can update just the file contents, not the directory.
                // Retry briefly even after the turn has finished.
                if(rev===stale&&verifyLater<4)verifyLater++
                continue
              }
              await new Promise(done=>setTimeout(done,160))
              if(item.key!==(await stat(item.path)).key){rerun=true;continue}
            }
            if(rev!==stale)break
            old={...item,order:batch};blobs.set(item.path,old)
          }
          arr.push(old)
          if(working)break // single preview; a copied export isn't a new Film version
        }catch{}
      }
      return arr
    }
    async function scan(){
      if(ended||!validId(selectedJob))return
      if(busy){rerun=true;return}
      busy=true
      const id=selectedJob,rev=stale,dir=BASE+'/'+id
      try{
        const vault=LIBRARY+'/'+id
        const [entries,archived]=await Promise.all([list(dir).catch(()=>null),media(vault,'video',rev)])
        if(ended||rev!==stale)return
        if(!entries&&!archived.length)throw Error('project missing')
        if(entries){
          watch(dir)
          for(const folder of ['hyperframes','renders']){
            if(entries.some(e=>e.name===folder&&e.type==='directory'))watch(dir+'/'+folder)
          }
        }
        // An archived film survives even if its editable workspace is lost.
        // Legacy clients still have a renders directory but no library.
        const [docs,items,audio,[preview]]=await Promise.all([readDocs(dir+'/artifacts',rev),
          archived.length?archived:media(dir+'/renders','video',rev),media(dir+'/assets/audio','audio',rev),
          entries&&location.protocol==='dsh-app:'?media(dir,'preview',rev):[]])
        if(ended||rev!==stale)return
        const report=outputName(id,docs.render_report?.outputs?.[0]?.path)
        const known=versionOf(state.output||report)[0]
        items.sort((a,b)=>{
          if(archived.length)return versionOf(b.name)[1]-versionOf(a.name)[1]
          if(a.order!==b.order)return b.order-a.order
          const [an,av]=versionOf(a.name),[bn,bv]=versionOf(b.name)
          if(an===bn&&av!==bv)return bv-av
          return Number(bn===known)-Number(an===known)||
            natural.compare(b.name,a.name)
        })
        const fresh=scanned&&items[0]&&!state.items.some(u=>u.key===items[0].key)?items[0]:null
        const newPreview=preview&&preview.key!==state.preview?.key
        if(fresh||newPreview)verifyLater=0
        const previous=cards.get(id)
        const available=preview?[preview,...items]:items
        // Follow new output unless the viewer selected a version or is watching one.
        const pinned=available.find(v=>v.path===previous?.pinned)?.path
        const keep=available.find(v=>v.key===playing||v.path===state.active)
        const latest=preferredMovie(state,{items,preview})
        const follow=!keep||latest?.key!==previous?.latest
        const active=pinned||(keep&&(!follow||playing===keep.key)?keep.path:latest?.path)||''
        const started=!!entries?.some(e=>['project.json','.dsh-openmontage'].includes(e.name))
        const hasSource=!!entries?.some(e=>e.name==='hyperframes')&&await stat(dir+'/hyperframes/index.html').then(()=>true,()=>false)
        if(ended||rev!==stale)return
        const job=history.get(id)
        scanned=true
        if(fresh&&job&&!job.finalApproved){
          if(job.output!==fresh.name){
            const current=job.checkedFor===fresh.name
            update(job,{output:fresh.name,checked:current&&job.checked,issues:current?job.issues:[],checkedFor:current?fresh.name:''})
          }
          remember()
        }
        const title=str(docs.script?.title||docs.research_brief?.topic,100)
        cards.set(id,{title:title||previous?.title,count:items.length,active,pinned,latest:latest?.key})
        patch({items,active,preview,docs,audio,started,hasSource,broken:false,reading:false,projects:catalog()})
        if((fresh||newPreview)&&state.status==='running'&&id===ongoing())reveal()
      }catch{if(rev===stale)patch({broken:true,reading:false})}
      finally{
        busy=false
        clearTimeout(checkLater)
        if(ended)return
        if(rerun||rev!==stale){rerun=false;schedule(120)}
        else if(state.status==='running')checkLater=setTimeout(scan,state.broken?980:2500)
        else if(Date.now()<settleUntil||verifyLater>0&&verifyLater<4)checkLater=setTimeout(scan,1000)
        // The selected Session survives turn/end. Keep its native watch alive
        // for delayed muxes and follow-up edits; idle fallback only if missing.
        else if(!watches.has(LIBRARY+'/'+selectedJob)&&!watches.has(BASE+'/'+selectedJob+'/renders'))checkLater=setTimeout(scan,8000)
      }
    }
    const stamp=(job,key,t)=>{
      if(!job.steps[key])update(job,{steps:{...job.steps,[key]:t}})
    }
    function take(rows,live){
      let dirty=false,changed=false
      let job=history.get(turnProject)||history.get([...history.keys()].at(-1))
      for(const r of rows){
        const e=r.event
        if(r.type!=='event'||!e||e.seq<=latest)continue
        latest=e.seq
        const d=e.data,t=eventTime(e)
        if(e.type==='turn/start'){turnStart=t;turnProject='';continue}
        if(e.type==='command/run'&&d.name==='film'){
          calls.set(d.commandId,{op:'command',time:t})
          if(live&&Date.now()-t<20000){patch({pending:'正在提交制作任务…'});reveal()}
          continue
        }
        if(e.type==='command/done'){
          const action=calls.get(d.commandId)
          const m=summary.exec(d.text||'')
          if(action?.op!=='command'&&!m)continue
          calls.delete(d.commandId)
          if(!m||d.kind!=='success'){if(live)patch({pending:str(d.text)||'任务未提交'});continue}
          const [,id,detail]=m
          job={id,detail,created:action?.time||t,...roundState(action?.time||t),revision:0,pages:0}
          turnProject=id
          history.set(id,job);changed=dirty=true
          if(live){choose(id);if(Date.now()-t<20000)reveal()}
          continue
        }
        // A pre-upgrade rendering in this exact Session remains accessible, read only.
        if(e.type==='tool/call'&&/^openmontage_(render|review)$/.test(d.name)&&(!job||job.detail==='历史项目')){
          const project=toolArgs(d).project
          if(validId(project)&&!/^film-/.test(project)&&!history.has(project)){
            job={id:project,detail:'历史项目',start:t,end:t,status:'settled',steps:{},issues:[],checked:false,pages:0,activity:[],tool:''}
            history.set(project,job);changed=dirty=true
          }
          continue
        }
        const args=e.type==='tool/call'?(toolArgs(d)||{}):null
        if(args){
          const target=filmTarget(d,args,history)
          if(target&&target.detail!=='历史项目'&&(!turnProject||turnProject===target.id)){
            job=target
            if(job.status!=='running'&&turnStart){
              // Retain older MP4s, not the previous turn's progress or QA.
              update(job,{...roundState(turnStart),revision:(job.revision||0)+1})
              changed=dirty=true
              if(live&&Date.now()-t<20000)reveal()
            }
            turnProject=job.id
          }else if(args.project&&/^openmontage_/.test(d.name)&&args.project!==job?.id)continue
        }
        if(!job||job.status!=='running'){
          if(e.type==='turn/end'){turnStart=0;turnProject=''}
          continue
        }
        if(e.type==='step/start'&&turnProject===job.id)update(job,{modelSince:t})
        if(e.type==='llm/retry'&&turnProject===job.id)update(job,{retryLabel:retryLabel(d)})
        if(job.retryLabel&&['assistant/message','step/end','tool/call','turn/end'].includes(e.type))update(job,{retryLabel:''})
        if(job.modelSince&&['assistant/message','step/end','tool/call','turn/end'].includes(e.type))update(job,{modelSince:0})
        if(e.type==='tool/call'){
          const label={openmontage_draft:'生成动态初稿',openmontage_checkpoint:'记录阶段检查点',openmontage_preview:'检查编排并抽帧',openmontage_assemble:'编排镜头',openmontage_save:'校验并保存产物',openmontage_patch:'局部修正产物',openmontage_stage:'读取阶段规范',openmontage_prepare:'准备项目',openmontage_render:'渲染和技术检查',openmontage_voice:'合成配音',openmontage_review:'检查成片',read_image:'查看画面',read:'读取文件',write:'写入文件',edit:'修改文件',bash:'执行命令',skill:'读取技能',todo_write:'更新计划',job_output:'检查任务结果'}[d.name]
          const activity=[{name:typeof label==='string'?label:'调用工具',id:d.callId,start:t},...job.activity].slice(0,20)
          update(job,{activity})
          if(d.name==='present'&&Array.isArray(args.files)){
            const name=args.files.map(f=>outputName(job.id,f?.path)).find(Boolean)
            if(name)calls.set(d.callId,{op:'present',id:job.id,name})
          }
          if(/^openmontage_(save|patch|checkpoint)$/.test(d.name)){
            calls.set(d.callId,{op:'stageResult',id:job.id,stage:args.stage})
            continue
          }
          if(!/^openmontage_(?:prepare|draft|render|review|voice)$/.test(d.name))continue
          const op=d.name.slice(12)
          calls.set(d.callId,{op,id:job.id,name:outputName(job.id,args.mp4)})
          if(op==='review'||op==='render')update(job,{lastCut:''})
          if(op==='draft'||op==='render'){
            const {render,review,present,...steps}=job.steps
            update(job,{output:'',checked:false,finalApproved:false,checkedFor:'',issues:[],steps})
          }
          update(job,{tool:op,notice:''});dirty=true
        }else if(e.type==='tool/result'){
          const m=d.message,call=calls.get(m?.toolCallId)
          if(job.activity?.some(x=>x.id===m?.toolCallId))update(job,{activity:job.activity.map(a=>a.id===m.toolCallId?{...a,end:t,failed:!!m.isError}:a)})
          if(!call||call.id!==job.id)continue
          calls.delete(m.toolCallId)
          let data={}
          for(const block of m.content||[]){
            if(block.type!=='text')continue
            try{data=JSON.parse(block.text);break}catch{}
          }
          if(call.op==='stageResult'){
            if(m.isError)continue
            const cp=data?.checkpoint??data
            const stage=cp?.stage||call.stage
            if(cp?.status==='awaiting_human')update(job,{awaiting:stageTitles.get(stage)||'当前阶段',notice:str(cp.action,250)||'产物已保存，等待确认后继续。'})
            else if(cp?.status==='completed'){
              // Older checkpoints omitted file. Only use the same turn's
              // successful technical result, never a guess from filenames.
              const cut=cp.stage==='compose'&&cp.written===true&&
                (cp.file===undefined?job.lastCut:archiveCut(job.id,cp.file))
              update(job,{awaiting:'',notice:'',...(cut?{finalApproved:true,output:cut,
                checked:job.lastCut===cut,checkedFor:job.lastCut===cut?cut:'',issues:[]}:{})})
            }
            else if(cp?.status==='revision_required')update(job,{awaiting:stageTitles.get(stage)||'当前阶段',notice:'已保存修订，旧检查点不再匹配。需要复审。'})
            else if(cp?.reason&&cp?.written===false)update(job,{notice:'产物已保存，阶段检查未通过。'})
            else if(data?.draft&&data?.saved===false)update(job,{notice:'暂存为草稿，等待模型修正。'})
            dirty=true
            continue
          }
          update(job,{tool:'',notice:m.isError?'工具执行未通过，等待后续处理。':data.blocked?'部分配音未完成。':''})
          if(!m.isError){
            const name=outputName(job.id,data?.file)||call.name
            if(name&&!job.finalApproved&&(call.op==='draft'||call.op==='render'||call.op==='present')){
              if(job.checkedFor!==name)update(job,{checked:false,checkedFor:'',issues:[]})
              update(job,{output:name,notice:''})
            }
            if(call.op==='prepare')update(job,{pages:Number(data.paper?.pages)||job.pages})
            if(['draft','render','review'].includes(call.op)){
              if(call.op!=='draft'&&data.technical_pass===true)update(job,{lastCut:archiveCut(job.id,data.file)})
              if(name&&(!job.output||job.output===name)){
                update(job,{checkedFor:name,checked:data.technical_pass===true,issues:Array.isArray(data.issues)?data.issues.slice(0,8).map(v=>str(v,100)):[]})
              }
            }
            stamp(job,call.op,t)
          }
          dirty=true
        }else if(e.type==='turn/end'){
          turnStart=0;turnProject=''
          if(live&&job.id===selectedJob)settleUntil=Date.now()+10000
          const kind=d.reason?.kind
          update(job,{end:t,tool:'',status:kind==='aborted'?'cancelled':kind==='completed'?'settled':'stopped'})
          dirty=true
        }
      }
      if(projecting)return
      if(live&&changed)preferred=''
      if(changed&&job&&job.id!==selectedJob)choose(job.id)
      if(dirty){remember();schedule(45)}
    }
    // DSH only publishes a tail window initially. Replay older pages in event
    // order, without navigating chat, invoking tools, or creating more Sessions.
    const firstSeq=rows=>rows.find(r=>r.type==='event'&&Number.isSafeInteger(r.event?.seq))?.event.seq
    function historyPage(rows){
      const page=[]
      for(const r of rows){
        if(r.type!=='event')continue
        const {type,data:d,seq,time}=r.event
        if(type==='turn/start'||type==='turn/end'||(type==='command/done'&&summary.test(d.text||''))){
          page.push(r)
          continue
        }
        if(type==='command/run'&&d.name==='film'){
          page.push({type:'event',event:{seq,time,type,data:{name:'film',commandId:d.commandId}}})
        }else if(type==='tool/call'){
          if(!/^(openmontage_(stage|prepare|save|patch|checkpoint|draft|render|review|voice)|present|bash|powershell|write|edit)$/.test(d.name))continue
          const a=toolArgs(d)||{}
          const args={project:a.project,mp4:a.mp4,stage:a.stage}
          if(d.name==='present'&&Array.isArray(a.files))args.files=a.files.map(f=>({path:f?.path}))
          if(['bash','powershell','write','edit'].includes(d.name)){
            const shell=d.name==='bash'||d.name==='powershell'
            const path=shell?a.command:a.path||a.file_path
            if(typeof path!=='string'||!portable(path).includes('projects/film-'))continue
            args[shell?'command':'path']=path
          }
          page.push({type:'event',event:{seq,time,type,data:{name:d.name,callId:d.callId,arguments:args}}})
        }else if(type==='tool/result'&&d.message?.toolCallId){
          // Keep completion IDs across page boundaries, not general tool transcripts.
          const {toolCallId,isError,content}=d.message
          const message={toolCallId,isError,content:[]}
          if(!isError&&Array.isArray(content)){
            for(const block of content){
              if(block?.type!=='text'||typeof block.text!=='string'||!block.text.startsWith('{'))continue
              if(!/"(file|technical_pass|paper|issues|blocked|checkpoint|written|saved)"\s*:/.test(block.text))continue
              try{
                const raw=JSON.parse(block.text)
                const {file,technical_pass,paper,issues,blocked}=raw
                const cp=raw.checkpoint??raw
                if(cp.written!==undefined||raw.saved===false){
                  const {stage,status,written}=cp
                  message.content.push({type:'text',text:JSON.stringify({stage,status,written,file:cp.file,reason:!!cp.reason,saved:raw.saved,draft:raw.draft})})
                  break
                }
                message.content.push({type:'text',text:JSON.stringify({file,technical_pass,paper:{pages:paper?.pages},
                  issues:Array.isArray(issues)?issues.slice(0,8).map(x=>str(x,100)):[],blocked})})
                break
              }catch{}
            }
          }
          page.push({type:'event',event:{seq,time,type,data:{message}}})
        }
      }
      return page
    }
    function replay(pages){
      latest=-1;turnStart=0;turnProject=''
      history.clear();calls.clear()
      projecting=true
      try{for(const rows of pages)take(rows,false)}
      finally{projecting=false}
      const jobs=[...history.values()]
      const recent=jobs.reduce((a,b)=>!a||b.start>=a.start?b:a,null)
      if(recent){
        choose(history.has(preferred)?preferred:recent.id)
        remember()
      }else if(selectedJob){
        selectedJob='';stale++;unwatch();blobs.clear();docsCache.clear()
        patch({id:'',items:[],preview:null,audio:[],docs:{},versions:[],projects:[],active:'',status:'none',reading:false})
      }
    }
    async function earlier(){
      const window=source?.getSnapshot()
      if(!requested||ended||loading||!window?.hasMore||firstSeen===0)return
      let before=firstSeq(window.entries)
      if(!before)return
      const boundary=before,pages=[]
      loading=true
      patch({indexing:true,indexError:false})
      try{
        const child=ctx.sessions.subagentAddress?.(sid)
        const address=child?{kind:'subagent',...child}:{kind:'session',sessionId:sid}
        do{
          const page=ok(await ctx.remote.session.events({address,throughSeq:boundary-1,beforeSeq:before,maxMessages:128},signal))
          if(ended||!isSelected()||firstSeen===0)return
          const next=firstSeq(page.records)
          if(next===undefined||next>=before)throw Error('history cursor')
          // Retain only production-related event types until the projection is rebuilt.
          pages.push(historyPage(page.records))
          before=next
          if(!page.hasMore)break
        }while(before>0)
        const tail=source.getSnapshot().entries
        // Re-read the live tail so a concurrent render or submission is not lost.
        if(!(firstSeq(tail)<=boundary))throw Error('session window changed')
        replay([...pages.reverse(),tail])
        firstSeen=0
      }catch{
        if(!ended&&firstSeen!==0)patch({indexError:true})
      }finally{
        loading=false
        if(!ended)patch({indexing:false})
      }
    }
    function receive(window){
      const start=firstSeq(window.entries)
      if(start===undefined)return
      if(firstSeen!==Infinity&&start<firstSeen)replay([window.entries])
      else take(window.entries,false)
      firstSeen=window.hasMore?Math.min(firstSeen,start):0
      if(!firstSeen&&state.indexError)patch({indexError:false})
      if(requested)void earlier()
    }
    function attach(){
      if(stop||ended)return
      const b=ctx.sessions.binding(sid)
      if(!b)return
      const events=source=b.eventSource
      receive(events.getSnapshot())
      if(!history.size&&firstSeen!==0){
        try{
          for(const j of JSON.parse(sessionStorage.getItem(storage)||'[]')){
            // Old cache entries can pair a different output with the approval flag.
            if(validId(j?.id)&&typeof j.detail==='string')history.set(j.id,{...roundState(j.start),...j,activity:[],tool:'',finalApproved:false,lastCut:''})
          }
          const old=[...history.values()].at(-1)
          if(old){
            if(old.status==='running'&&!b.session.getSnapshot().running)old.status='settled'
            choose(old.id)
          }
        }catch{}
      }
      stop=events.subscribe(()=>{
        const s=events.getSnapshot()
        if(s.change.kind==='append')take(s.change.entries,true)
        else if(s.change.kind==='replace'||s.change.kind==='prepend')receive(s)
      })

    }
    attach()
    const retry=stop?null:setInterval(()=>{attach();if(stop)clearInterval(retry)},600)
    return {api,sid,subscribe:fn=>{subs.add(fn);return()=>subs.delete(fn)},snapshot:()=>state,
      openLibrary(){requested=true;void earlier()},
      choose:id=>{if(history.has(id)){preferred=id;choose(id)}},
      playback(key,on){
        if(on)playing=key
        else if(playing===key)playing=''
      },
      select(path){
        if(!state.items.some(x=>x.path===path)&&state.preview?.path!==path)return
        const card=cards.get(selectedJob)
        if(card)card.pinned=path===preferredMovie(state)?.path?'':path
        playing=''
        preferred=selectedJob
        patch({active:path})
      },
      refresh(){requested=true;void earlier();schedule(0)},
      canCancel:()=>state.status==='running'&&selectedJob===ongoing(),
      async cancel(){
        if(state.status!=='running'||!isSelected()||selectedJob!==ongoing())return
        const r=await ctx.sessions.binding(sid)?.session.cancel()
        if(!r?.ok)patch({notice:'停止请求未确认，请使用输入框的停止按钮。'})
      },
      stop(){ended=true;stale++;clearTimeout(timer);clearTimeout(checkLater);clearInterval(retry)
        stop?.();signalOwner.abort();unwatch();subs.clear();blobs.clear();docsCache.clear()}
    }
  }
  const note=(msg,key)=>h('div',{key,style:style.note},msg)
  const icon=C=>h(C,{size:16})
  function Asset({feed,item,audio=false}){
    const [url,ready]=R.useState(''),[err,fail]=R.useState(''),[pct,tick]=R.useState(0),[label,meta]=R.useState('')
    const [retry,again]=R.useReducer(i=>i+1,0)
    const large=item.bytes>MAX,op=R.useRef(null),link=R.useRef(null)
    R.useEffect(()=>{
      let obj
      const controller=new AbortController();op.current=controller
      const signal=controller.signal,parts=[]
      ready('');fail('');tick(0)
      if(!large)transfer(feed,item,signal,part=>parts.push(part),tick).then(()=>{
        if(signal.aborted)return
        obj=URL.createObjectURL(new Blob(parts,{type:audio?'audio/mpeg':'video/mp4'}))
        parts.length=0;ready(obj)
      }).catch(()=>{if(!signal.aborted)fail('文件已改变或暂时不可读取。')})
      return ()=>{controller.abort();if(!audio)feed.playback(item.key,false);if(obj)URL.revokeObjectURL(obj)}
    },[feed,item.key,retry])
    async function save(){
      if(!large){link.current?.click();return}
      const signal=op.current.signal
      let writer
      try{
        const file=await window.showSaveFilePicker({suggestedName:item.name})
        writer=await file.createWritable()
        await transfer(feed,item,signal,b=>writer.write(b),tick)
        await writer.close();meta('已保存')
      }catch(e){await writer?.abort().catch(()=>{});if(e.name!=='AbortError')fail('未能保存文件。')}
    }
    return h('div',{style:style.grid},
      url?h(audio?'audio':'video',{key:url,src:url,controls:true,playsInline:true,preload:'auto','aria-label':item.name,
        onPlay:()=>{if(!audio)feed.playback(item.key,true)},
        onPause:()=>{if(!audio)feed.playback(item.key,false)},
        style:{display:'block',width:'100%',maxHeight:'46vh',borderRadius:audio?undefined:10},
        onLoadedMetadata:e=>{const v=e.currentTarget;meta(clock(v.duration)+(audio?'':' · '+v.videoWidth+' × '+v.videoHeight))},
        onError:()=>fail('浏览器不支持该编码，请下载原文件。')})
        :note(large?'文件大于 256 MB，请下载后播放。':err||'正在读取 · '+pct+'%'),
      !audio?h('div',{style:{...style.row,justifyContent:'space-between'}},
        h('div',{style:{minWidth:0,flex:'1 1 150px'}},h('strong',{style:{fontWeight:500,overflowWrap:'anywhere'}},item.name),
          note([label,(item.bytes/MB).toFixed(1)+' MB'].filter(Boolean).join(' · '))),
        url?h('a',{ref:link,href:url,download:item.name,hidden:true}):null,
        url||large&&window.showSaveFilePicker?h(Button,{size:'sm',variant:'outline',icon:icon(IconDownloadOutlineRegular),onClick:save},'下载视频'):null):null,
      err?h('div',{style:style.row},note(err),h(Button,{size:'sm',onClick:again},'重试')):null)
  }
  function AudioList({feed,list}){
    const [name,set]=R.useState('')
    const item=list.find(a=>a.name===name)||list[0]
    return item?h('div',{style:style.grid},
      h('div',{style:style.row},...list.slice(0,40).map((a,i)=>h(Pill,{key:a.key,active:a===item,onClick:()=>set(a.name),title:a.name},'音频 '+(i+1)))),
      h(Asset,{feed,key:item.key,item,audio:true})):null
  }
  function Step({title,detail,body,status,openByDefault=false}){
    const [open,toggle]=R.useState(openByDefault)
    return h(DisclosureRow,{title,open:!!body&&open,expandable:!!body,expandOnRowClick:true,onToggle:()=>toggle(x=>!x),
      icon:h(StateDot,{state:status,size:15,appearance:'step'}),running:status==='ongoing',
      headerAccessory:detail?h('span',{style:style.note},detail):null},
      body?h('div',{style:{...style.content,padding:'4px 4px 12px 24px',whiteSpace:'pre-wrap'}},body):null)
  }
  function currentMovie(s){
    // A working file carries no archive identity, technical result or approval.
    if(s.preview)return
    if(s.finalApproved)return preferredMovie(s)
    return s.output?s.items.find(x=>x.name===s.output):(!s.revision&&s.tool!=='render'?s.items[0]:undefined)
  }
  function Steps({state:s,feed}){
    const d=s.docs,script=d.script,plan=d.scene_plan,report=d.final_review,proposal=d.proposal_packet
    const selected=proposal?.concept_options?.find?.(a=>a?.id===proposal.selected_concept?.concept_id)||proposal?.concept_options?.[0]
    const scenes=Array.isArray(plan?.scenes)?plan.scenes:[],parts=Array.isArray(script?.sections)?script.sections:[]
    const current=currentMovie(s),hasMedia=!!current,voice=s.detail==='历史项目'?s.audio.length>0:s.detail.split(' · ')[6]!=='无配音'
    const preview=arr=>arr.slice(0,60).map((a,n)=>h('div',{key:n,style:{marginBottom:10}},note([Number.isFinite(a?.start_seconds)?clock(a.start_seconds):n+1,str(a?.label||a?.id,50)].filter(Boolean).join('  ')),str(a?.text||a?.description,420)))
    const forMovie=hasMedia&&(report?.output_path?outputName(s.id,report.output_path)===current.name:!s.revision&&s.items.length===1)
    const needsFinal=productionModes.includes(s.detail?.split(' · ').at(-1))
    const reviewed=delivered(s,current)||(!needsFinal&&forMovie&&report?.status==='pass')
    const checked=hasMedia&&(reviewed||(!needsFinal&&s.checked&&(!s.checkedFor||s.checkedFor===current.name)))
    const issues=[...(hasMedia&&s.checkedFor===current.name?s.issues:[]),...(forMovie&&Array.isArray(report?.issues_found)?report.issues_found.map(a=>str(a?.description||a,180)).filter(Boolean):[])]
    const live=s.status==='running'
    const review=['质量检查',checked||(!needsFinal&&issues.length),s.preview?'待归档和审片':checked?(reviewed?'审片通过':'技术检查通过'):issues.length?'请核对':s.checked?'技术检查通过，待终审':'',issues.join('\n'),'review']
    const rendering=['视频渲染',hasMedia,s.preview?'仅工作预览':hasMedia?s.items.length+' 个版本':'',null,'render']
    const rows=s.revision?[
      ['接收修改',true,'第 '+s.revision+' 轮修改'],
      ['更新编排',hasMedia||s.tool==='render'||s.steps.render,'',null,'edit'],
      ...(s.tool==='voice'||s.steps.voice?[['语音合成',s.steps.voice,'',null,'voice']]:[]),
      rendering,review
    ]:[
      ['接收素材',s.id,s.detail==='历史项目'?'历史任务':Number(s.detail.split(' · ')[9])>0?s.detail.split(' · ')[9]+' 个附件':'文字需求'],
      ['准备项目',s.started||s.steps.prepare,s.pages?s.pages+' 页 PDF':s.started?'已建项目':'',null,'prepare'],
      ['研究分析',d.research_brief,'',str(d.research_brief?.research_summary,850)||str(d.research_brief?.topic)],
      ['视觉方案',proposal,'',[str(selected?.title),str(selected?.visual_approach),str(proposal?.production_plan?.playbook)].filter(Boolean).join('\n')],
      ['旁白脚本',script,parts.length?parts.length+' 段':'',parts.length?preview(parts):str(script?.title)],
      ['分镜设计',plan,scenes.length?scenes.length+' 个场景':'',scenes.length?preview(scenes):null],
      ...(voice?[['语音合成',s.steps.voice||s.audio.length,s.audio.length?s.audio.length+' 个音频':'',s.audio.length?h(AudioList,{feed,list:s.audio}):null,'voice']]:[]),
      ['素材与编排',d.edit_decisions||d.asset_manifest||s.hasSource,s.hasSource?'已有动画源文件':'',str(d.edit_decisions?.render_runtime)],
      rendering,review
    ]
    if(s.awaiting){
      const row=rows.find(([title])=>title===s.awaiting||title==='素材与编排'&&['素材','剪辑'].includes(s.awaiting))
      if(row){row[1]=false;row[2]='待确认'}
    }
    const count=rows.filter(r=>r[1]).length
    const activeOp=s.tool==='render'&&hasMedia?'review':s.tool||(s.revision&&!hasMedia?'edit':'')
    return h('div',{style:{...style.grid,gap:9}},
      h('div',{style:style.row},h('progress',{'aria-label':'本轮制作进度',max:rows.length,value:count,
        style:{flex:'1 1 96px',minWidth:60,height:7,accentColor:'var(--dsw-alias-state-business-primary)'}}),
        note(count+' / '+rows.length+' 项')),
      ...rows.map(([title,done,detail,body,op],i)=>{
      const active=live&&op&&activeOp===op&&!done
      const status=i===rows.length-1&&issues.length&&!checked?'warning':done?'done':active?'ongoing':'idle'
      return h(Step,{key:title,title,status,detail:detail||(active?'进行中':done?'已记录':''),body})
    }))
  }
  const defaults=['60s','16:9','自动主题','自动配色','无配音','自动推理']
  const productionModes=['全自动制作','人工确认']
  const themes=['自动主题','极简图解','扁平动效','清爽专业','杂志极简','手绘叙事','光谱科普']
  const palette=['自动配色','浅色','深色','暖色','冷色','高对比']
  const row={display:'flex',alignItems:'center',flexWrap:'wrap',gap:8}
  const minor={fontSize:'var(--dsh-content-font-size-secondary,13px)',color:'var(--dsw-alias-label-tertiary)'}
  function read(text){
    const tag=text.match(/^\/film\s*【视频：([^】\n]+)】\s*/u)
    const data=tag?.[1].split(' · ')
    const findFigures=data?.length>6&&data.at(-1)==='论文找图'
    if(findFigures)data.pop()
    if(data?.length===7&&productionModes.includes(data[6]))data.splice(6,0,'')
    const valid=!data||data.length===6||data.length===7||(data.length===8&&productionModes.includes(data[7]))
    return {tag:tag?.[0]||text.match(/^\/film\s*/u)?.[0]||'',values:data&&valid?data:defaults,valid,findFigures:valid&&findFigures}
  }
  const {IconChevronRightOutlineRegular,IconChevronLeftOutlineRegular,IconNewChatOutlineRegular,IconSpeakerOutlineRegular,IconChevronUpOutlineRegular,IconSlidersTwoOutlineRegular}=require('@deepseek-ai/dsh-client-ui-primitives/client')
  const primary='var(--dsw-alias-label-primary)'
  const hair='1px solid var(--dsw-alias-border-l3,rgba(127,127,127,.2))'
  const align={...row,justifyContent:'space-between'}
  const truncate={whiteSpace:'nowrap',overflow:'hidden',textOverflow:'ellipsis'}
  const group={...style.grid,gap:15,padding:'20px 0',borderTop:hair}
  const modelGrid={...style.grid,gridTemplateColumns:'repeat(auto-fit,minmax(min(195px,100%),1fr))'}
  const caption=t=>h('strong',{style:{fontWeight:560,fontSize:'var(--dsh-content-font-size,14px)',color:primary}},t)
  const field=(t,body)=>h('div',{style:{...style.grid,gap:8}},h('span',{style:{fontSize:'var(--dsh-content-font-size-secondary,13px)',color:'var(--dsw-alias-label-secondary)'}},t),body)
  function modelCard(title,value,Icon,expanded,disabled,onClick){
    return h(Button,{variant:'outline','aria-label':title+'：'+value,'aria-expanded':expanded,disabled,onClick,
      style:{display:'flex',width:'100%',minWidth:0,height:70,padding:'0 14px',gap:11,justifyContent:'flex-start',textAlign:'left'}},
      h('span',{style:{borderRadius:9,display:'grid',placeItems:'center',flex:'0 0 34px',height:34,background:'var(--dsw-alias-interactive-bg-hover)'}},h(Icon,{size:19})),
      h('span',{style:{display:'grid',minWidth:0,flex:1,gap:2}},caption(title),
        h('span',{style:{...style.note,...truncate},title:value},value)),
      h(expanded?IconChevronUpOutlineRegular:IconChevronDownOutlineRegular,{size:15}))
  }
  function Choice({label,values,index,active,put}){
    const [open,set]=R.useState(false)
    return field(label,h(Menu,{open,portal:true,align:'start',selection:'check',selectedId:active,minWidthFromAnchor:true,
      anchor:h(Button,{variant:'outline',style:{width:'100%',justifyContent:'space-between',padding:'0 12px'},'aria-label':label+'：'+active,'aria-expanded':open,onClick:()=>set(!open)},
        h('span',{style:truncate},active),h(IconChevronDownOutlineRegular,{size:14})),
      items:values.map(id=>({id,label:id})),onSelect:id=>{set(false);put(index,id)},onClose:()=>set(false)}))
  }
// Both host and UI use the same locally saved model and voice IDs.
const speechNs='film-command-v13'
const cleanId=s=>typeof s==='string'&&s.length>0&&s.length<=160&&s.trim()===s&&!/[\x00-\x1f\x7f】]/.test(s)&&!s.includes(' · ')
const routeKey=(p,m)=>JSON.stringify([p,m])
function validSpeech(list){
 const seen=new Set()
 return Array.isArray(list)&&list.length<=100&&list.every(s=>{
  if(!s||!cleanId(s.provider)||!cleanId(s.model)||!Array.isArray(s.voices)||!s.voices.length||s.voices.length>600)return false
  const k=routeKey(s.provider,s.model)
  if(seen.has(k))return false
  seen.add(k)
  return s.voices.every(v=>v&&cleanId(v.id)&&cleanId(v.name))&&new Set(s.voices.map(v=>v.id)).size===s.voices.length
 })
}
// DSH's general model schema has no TTS output modality. Explicit speech
// settings win; use model ID / display name only to classify untagged rows.
function isSpeech(id,name=''){
 const match=s=>/(?:^|[-_/.:\s])(?:tts\d*|text[-_. ]?to[-_. ]?speech|speech(?:[-_. ]?synthesis)?|voice[-_. ]?synthesis)(?:$|[-_/.:\s])|语音合成|文字转语音/i.test(s)
 return match(id)||match(name)
}
function forText(p,m,speech,name=''){
 if(speech.some(x=>x.provider===p&&x.model===m)||isSpeech(m,name))return false
 return !/(?:^|[-_/.:\s])(?:asr|stt|embedding[s]?|embed|re-?rank(?:er)?|whisper|image|music|dall-e)(?:$|[-_/.:\s])/i.test(m)
}
function joinModels(groups,profiles,saved){
 const available=new Map(groups.map(g=>[g.id,g]))
 const voices=new Map(),texts=[]
 const ids=new Set([...available.keys(),...Object.keys(profiles)])
 for(const row of saved){
  if(ids.has(row.provider)&&validSpeech([row]))voices.set(routeKey(row.provider,row.model),row)
 }
 for(const provider of ids){
  const g=available.get(provider)
  const config=Object.hasOwn(profiles,provider)?profiles[provider]:null
  const providerName=config?.displayName||g?.name||provider
  const native=new Map((g?.models||[]).map(m=>[m.id,m]))
  // A saved explicit list replaces the provider defaults. Do not resurrect
  // deleted entries from the previous session catalog while it reloads.
  const models=config?.models?.length?config.models:[...native.values()]
  for(const m of models){
   if(!cleanId(m?.id))continue
   const model=m.id,name=m.name||native.get(model)?.name||model
   const key=routeKey(provider,model)
   const row={provider,providerName,model,name}
   if(voices.has(key)||isSpeech(model,name)){
    voices.set(key,{...row,voices:voices.get(key)?.voices||[]})
   }else if(forText(provider,model,[],name)){
    texts.push({...row,disabled:!native.has(model),reasoning:native.get(model)?.reasoning})
   }
  }
 }
 return {texts,speech:[...voices.values()]}
}
function resolveSpeech(models,value){
 if(value==='无配音')return {valid:true}
 let parts
 try{parts=value.split('/').map(decodeURIComponent)}catch{return {valid:false}}
 if(parts.length!==3&&parts.length!==2)return {valid:false}
 const [provider,model,id]=parts.length===3?parts:[null,...parts]
 const matches=models.filter(s=>s.model===model&&(provider===null||s.provider===provider))
 const active=matches.length===1?matches[0]:null
 const voice=active?.voices.find(v=>v.id===id)
 return {active,voice,id,valid:!!active&&cleanId(id)&&(!active.voices.length||!!voice)}
}
// Keep the menu, draft and host on DSH's level IDs. The adapter owns wire values.
function effortPlan(reasoning,mode,current){
 const levels=new Map()
 for(const item of reasoning?.efforts||[]){
  if(!cleanId(item?.id))continue
  const id=item.id
  const label=id==='off'?'关闭':cleanId(item.name)?item.name:id
  levels.set(id,{id:'推理/'+encodeURIComponent(id),label,level:id})
 }
 const enabled=id=>id!=='off'&&levels.has(id)
 const auto=[current,reasoning?.defaultEffort,...levels.keys()].find(enabled)
 const options=[...levels.values()]
 const items=auto?[{id:'自动推理',label:'自动开启（'+levels.get(auto).label+'）',level:auto},...options]:options
 // Older drafts used the unchecked switch to request session inheritance.
 if(mode==='跟随会话'){
  const inherited=levels.has(current)?current:reasoning?.defaultEffort
  items.push({id:mode,label:'跟随会话',level:levels.has(inherited)?inherited:undefined})
 }
 const selected=items.find(row=>row.id===mode)
 const valid=!!selected||(!auto&&mode==='自动推理')
 const effective=selected?.level
 return {items,valid,effective,enabled:!!auto,
  label:selected?.label||(valid?'模型未提供推理等级':'请重新选择推理等级'),
  display:levels.get(effective)?.label||'模型默认'}
}
// A Film-only preference. An explicit route always wins, including 'session'.
// Do not substitute a different provider when the preferred model disappears.
function filmTextChoice(value,preference){
 const route=value||preference
 if(!route||route==='session')return null
 if(typeof route!=='string')throw Error('Invalid Film model')
 const parts=route.split('/')
 if(parts.length!==2||parts.some(x=>!x||x.length>768))throw Error('Invalid Film model')
 const [provider,model]=parts.map(decodeURIComponent)
 if(!cleanId(provider)||!cleanId(model))throw Error('Invalid Film model')
 return {provider,model}
}
  const savedModels=view=>view?.namespaces.find(x=>x.ns===speechNs)?.value?.speechModels??[]
  const configured=view=>view?.namespaces.find(x=>x.ns==='llm-pi-ai')?.value?.providers??{}
  function Speech({value,put,children,locked,models,refresh}){
    const {active,voice,id}=resolveSpeech(models,value)
    const [open,toggle]=R.useState(''),[query,search]=R.useState('')
    const key=(...parts)=>parts.map(encodeURIComponent).join('/')
    const label=s=>(s.name||s.model)+(models.some(x=>x!==s&&(x.name||x.model)===(s.name||s.model))?' · '+s.provider:'')
    const close=()=>{toggle('');search('')}
    const choose=(s,v)=>{if(!locked)put(4,s?key(s.provider,s.model,v?.id||''):'无配音');close()}
    const expand=kind=>{if(open!==kind)refresh();toggle(open===kind?'':kind)}
    const list=[{id:'none',label:'无配音'},...models.map(s=>({id:key(s.provider,s.model),label:label(s)}))]
    if(!models.length)list.push({id:'empty',disabled:true,label:'请在「设置 → 模型」添加语音模型'})
    const voices=(active?.voices||[]).filter(v=>(v.name+' '+v.id).toLowerCase().includes(query.trim().toLowerCase()))
    return h(R.Fragment,null,
      h('div',{style:modelGrid},children,
       h('div',{'aria-label':'语音模型设置',style:{display:'grid',minWidth:0}},
        h(Menu,{open:open==='model',portal:true,align:'end',minWidthFromAnchor:true,selection:'check',selectedId:active?key(active.provider,active.model):value==='无配音'?'none':undefined,
          items:list,maxVisibleRows:9,onClose:close,onSelect:k=>{
           if(k==='none')return choose()
           const s=models.find(x=>key(x.provider,x.model)===k)
           if(s)choose(s,s===active&&voice?voice:s.voices[0])
          },anchor:modelCard('语音模型',active?label(active):value==='无配音'?'无配音':'请重新选择',IconSpeakerOutlineRegular,open==='model',locked,()=>expand('model'))}))),
      active&&!active.voices.length?field('音色 ID',h('input',{className:C.input,disabled:locked,'aria-label':'音色 ID',
        value:id||'',maxLength:160,placeholder:'填写服务商音色 ID，或在「设置 → 模型」配置音色',
        onChange:e=>{const v=e.target.value;if(!v||cleanId(v))put(4,key(active.provider,active.model,v))}})):
      active?field('音色',h(Menu,{open:open==='voice',portal:true,align:'start',minWidthFromAnchor:true,selection:'check',selectedId:voice?.id,
        items:voices.map(v=>({id:v.id,label:v.name})),maxVisibleRows:9,onClose:close,onSelect:k=>{
         const v=active.voices.find(v=>v.id===k)
         if(v)choose(active,v)
        },search:active.voices.length>8?{label:'搜索音色',value:query,onChange:search,emptyMessage:'无匹配音色'}:undefined,
        anchor:h(Button,{variant:'outline',disabled:locked,style:{width:'100%',justifyContent:'space-between',padding:'0 12px'},'aria-label':'音色：'+(voice?.name||'请重选'),'aria-expanded':open==='voice',onClick:()=>expand('voice')},voice?.name||'请重新选择',h(IconChevronDownOutlineRegular,{size:14}))})):null)
  }
  // Mounted in DSH Settings > Models, not inside the Film panel.
  const C={"rowCardOpen": "zGbnIq_rowCardOpen", "rowCard": "zGbnIq_rowCard", "rowIdentity": "zGbnIq_rowIdentity", "addButton": "zGbnIq_addButton", "input": "zGbnIq_input", "rowActions": "zGbnIq_rowActions", "rowHead": "zGbnIq_rowHead", "rowTag": "zGbnIq_rowTag", "primaryButton": "zGbnIq_primaryButton", "rows": "zGbnIq_rows", "intro": "zGbnIq_intro", "rowName": "zGbnIq_rowName", "secondaryButton": "zGbnIq_secondaryButton", "notice": "zGbnIq_notice", "title": "zGbnIq_title"}
  function SpeechSettings({face,save,registry}){
    const view=useNative(face).view
    const ns=view?.namespaces.find(x=>x.ns===speechNs)
    const groups=useNative(registry.catalogState).value?.groups||[]
    const providers={...Object.fromEntries(groups.map(g=>[g.id,{displayName:g.name}])),...configured(view)}
    const data=savedModels(view)
    const suggestions=joinModels(groups,configured(view),[]).speech
    const [draft,edit]=R.useState(null),[busy,wait]=R.useState(false),[err,fail]=R.useState('')
    if(!ns)return null
    const button=(text,onClick,disabled=false,primary=false)=>h('button',{className:primary?C.primaryButton:C.secondaryButton,type:'button',disabled:busy||disabled,onClick},text)
    const start=i=>{
      const x=data[i]
      fail('')
      edit({i,revision:ns.revision,provider:x?.provider||Object.keys(providers)[0]||'',model:x?.model||'',
        voices:(x?.voices??[]).map(v=>v.id+(v.name===v.id?'':' '+v.name)).join('\n')})
    }
    const change=k=>e=>{edit({...draft,[k]:e.target.value});fail('')}
    async function commit(remove){
      if(!draft||busy||!view.writable)return
      if(ns.revision!==draft.revision)return fail('配置已更新，请取消后重试。')
      const list=data.slice(),provider=draft.provider,model=draft.model.trim()
      if(remove)list.splice(draft.i,1)
      else{
        if(!Object.hasOwn(providers,provider))return fail('请先配置模型提供商。')
        const voices=draft.voices.trim().split(/\n/).map(s=>s.trim()).filter(Boolean).map(line=>{
          const [id,...tail]=line.split(/\s+/)
          return {id,name:tail.join(' ')||id}
        })
        if(!model||!voices.length)return fail('请填写模型 ID 和至少一个音色 ID。')
        list[draft.i]={provider,model,voices}
        if(!validSpeech(list))return fail('请检查模型或音色 ID 是否重复、过长或含有特殊字符。')
      }
      wait(true)
      try{
        const r=await save(list,draft.revision)
        if(!r.ok){fail('未能保存，请确认配置后重试。');return}
        if(face.getSnapshot().view?.namespaces.find(x=>x.ns===speechNs)?.revision===draft.revision)face.acceptView(r.value)
        edit(null);fail('')
      }catch{fail('暂时无法保存。')}finally{wait(false)}
    }
    const form=()=>h('div',{className:C.rowCard+' '+C.rowCardOpen},
      field('模型提供商',h('select',{className:C.input,'aria-label':'语音模型提供商',value:draft.provider,onChange:change('provider'),disabled:busy},
       !Object.hasOwn(providers,draft.provider)?h('option',{value:draft.provider},'请选择已配置的提供商'):null,
       Object.entries(providers).map(([id,p])=>h('option',{key:id,value:id},p.displayName||id)))),
      field('语音模型 ID',h('input',{className:C.input,'aria-label':'语音模型 ID',list:'film-speech-candidates',value:draft.model,placeholder:'选择已配置的模型或输入 ID',onChange:change('model'),disabled:busy})),
      h('datalist',{id:'film-speech-candidates'},suggestions.filter(s=>s.provider===draft.provider).map(s=>h('option',{key:s.model,value:s.model},s.name))),
      field('音色（每行一个 ID，空格后可填显示名称）',h('textarea',{className:C.input,'aria-label':'音色列表',value:draft.voices,rows:5,style:{height:112,padding:'6px 10px',resize:'vertical'},placeholder:'音色 ID 显示名称',onChange:change('voices'),disabled:busy})),
      err?h('p',{role:'alert',className:C.notice},err):null,
      h('div',{className:C.rowHead},
       draft.i<data.length?button('移除语音模型',()=>commit(true)):null,
       h('div',{className:C.rowActions},button('取消',()=>edit(null)),button('保存',()=>commit(false),false,true))))
    return h('section',{'aria-label':'语音模型',className:C.rows},
     h('h3',{className:C.title},'语音模型'),
     h('p',{className:C.intro},'复用上方提供商的地址和密钥。仅用于视频配音，不加入文本模型列表。'),
     data.map((s,i)=>h(R.Fragment,{key:routeKey(s.provider,s.model)},draft?.i===i?form():
       h('div',{className:C.rowCard},h('div',{className:C.rowHead},
         h('div',{className:C.rowIdentity},h('span',{className:C.rowName},s.model),h('span',{className:C.rowTag},providers[s.provider]?.displayName||s.provider),h('span',{className:C.rowTag},s.voices.length+' 个音色')),
         h('div',{className:C.rowActions},button('编辑',()=>start(i),!!draft||!view.writable)))))),
     draft?.i===data.length?form():!draft?h('button',{className:C.addButton,type:'button',disabled:!view.writable||!Object.keys(providers).length,onClick:()=>start(data.length)},'添加语音模型'):null)
  }
  const modelKey=(provider,model)=>[provider,model].map(encodeURIComponent).join('/')
  function TextModel({entries,selection:s,locked,value,onChange,refresh}){
    const [open,toggle]=R.useState(false)
    const current=s.pending||s.current
    const selected=entries.find(e=>e.id===(value||(current&&modelKey(current.provider,current.model))))
    const choose=id=>{
      toggle(false)
      if(locked)return
      if(id==='retry'){refresh();return}
      if(id==='auto'||entries.some(e=>!e.disabled&&e.id===id))onChange(id==='auto'?'':id)
    }
    const follow=entries.find(e=>!e.disabled&&current&&e.provider===current.provider&&e.model===current.model)
    const multiple=new Set(entries.map(e=>e.provider)).size>1
    const items=[{id:'auto',label:follow?'跟随会话 · '+follow.name:'跟随会话（当前不可用）',disabled:!follow},
      ...entries.map(e=>({id:e.id,label:e.name+(multiple?' · '+e.providerName:'')+(e.disabled?'（不可用）':''),disabled:e.disabled}))]
    if(!entries.length||s.failures?.length||s.error)items.push({id:'retry',label:s.status==='loading'?'正在读取模型…':'重新读取模型',disabled:s.status==='loading'})
    const label=selected?.name||(value?'请重选模型':s.status==='loading'?'正在读取…':'选择模型')
    return h('div',{'aria-label':'文本模型',style:{minWidth:0,display:'grid'}},
      h(Menu,{open,onClose:()=>toggle(false),items,maxVisibleRows:10,portal:true,align:'end',selection:'check',selectedId:value||'auto',onSelect:choose,
        anchor:modelCard('文本模型',label,IconNewChatOutlineRegular,open,locked,()=>{if(!open)refresh();toggle(!open)})}))
  }
  function EffortPicker({plan,value,locked,refresh,put}){
    const [open,toggle]=R.useState(false)
    const disabled=locked||!plan.enabled
    const close=()=>toggle(false)
    return field('推理等级',h(Menu,{open:open&&!disabled,onClose:close,items:plan.items,portal:true,align:'start',
      selection:'check',selectedId:value,minWidthFromAnchor:true,maxVisibleRows:9,
      onSelect:id=>{
        close()
        if(!disabled&&plan.items.some(item=>item.id===id))put(5,id)
      },
      anchor:h(Button,{variant:'outline',disabled,style:{width:'100%',justifyContent:'space-between',padding:'0 12px'},
        'aria-label':'推理等级：'+plan.label,'aria-expanded':open&&!disabled,
        onClick:()=>{if(!open)refresh();toggle(!open)}},
        h('span',{style:truncate},plan.label),h(IconChevronDownOutlineRegular,{size:14}))}))
  }
  const filming=d=>/^\/film(?:\s|$)/u.test(d.draft)
  function useNative(store){
    return R.useSyncExternalStore(f=>store.subscribe(f),()=>store.getSnapshot())
  }
  let mirror,registry
  function watchModelReads(update){
    let generation=0
    const refresh=()=>load('refresh')
    function load(reason){
      const id=++generation
      const current=()=>id===generation
      const finish=failed=>{if(current())update({current,refresh,failed})}
      update({pending:true,refresh})
      const force=reason==='refresh',opening=reason==='open'
      const {status,value}=registry.catalogState.getSnapshot()
      const retry=opening&&(status==='error'||(status==='ready'&&value?.failures?.length))
      Promise.all([
        mirror.ensure({refresh:force||(opening&&!!mirror.getSnapshot().error)}),
        force||retry?registry.refreshCatalog():registry.readCatalog()
      ]).then(()=>finish(false),()=>finish(true))
    }
    load('open')
    // Settings changes and reconnects also reload the catalog. Its response
    // can arrive before ensure() resolves while the previous view says ready.
    const off=registry.catalogState.subscribe(()=>{
      if(registry.catalogState.getSnapshot().status==='ready')load('live')
    })
    return ()=>{generation++;off()}
  }
  function Options({shell,directory,pending,draft}){
    const snapshot=useNative(mirror),view=snapshot.view
    const selection=useNative(directory.store)
    const [reads,update]=R.useState(null)
    R.useEffect(()=>watchModelReads(update),[directory])
    const refresh=()=>reads?.refresh()
    const {texts,speech:models}=joinModels(selection.groups,configured(view),savedModels(view))
    const entries=texts.map(e=>({...e,id:modelKey(e.provider,e.model)}))
    const {values:v,valid:validHeader,findFigures}=read(draft.draft)
    const mode=v[7]??productionModes[0]
    const current=selection.pending||selection.current
    const activeId=current&&modelKey(current.provider,current.model)
    const preference=view?.namespaces.find(x=>x.ns===speechNs)?.value?.preferredText
    const route=v[6]||preference
    const target=!route||route==='session'?activeId:route
    const selected=entries.find(e=>!e.disabled&&e.id===target)
    const effort=effortPlan(selected?.reasoning,v[5],target===activeId?current?.reasoningEffort:undefined)
    const voiceOK=resolveSpeech(models,v[4]).valid
    const waiting=!reads||reads.pending||snapshot.status==='loading'||selection.status==='loading'
    const issue=!validHeader?'制作参数无效，请恢复默认后重选。':reads?.failed||snapshot.error||selection.error?'模型设置读取失败，请重新打开下拉框。':
      !selected?'请在设置中启用文本模型并重新选择。':
      !effort.valid?'推理等级已变更，请重新选择或恢复默认。':!voiceOK?'请重新选择语音模型和音色，或选择无配音。':''
    const canSubmit=!waiting&&!issue&&!!view
    const [entry,typing]=R.useState(null)
    const duration=entry??v[0].slice(0,-1)
    const valid=/^(?:[5-9]|[1-9]\d|[12]\d\d|300)$/.test(duration)
    const locked=!['plain','claimed'].includes(draft.phase)
    const busy=locked||!!selection.pending
    function sync(next,find){
      const old=shell.draftSnapshot,parsed=read(old.text)
      if(!filming(shell.state.getSnapshot())||locked||!parsed.tag)return
      const encoded=next.filter((x,i)=>i!==6||x)
      if(find??parsed.findFigures)encoded.push('论文找图')
      const mark=encoded.join('|')===defaults.join('|')?'':'【视频：'+encoded.join(' · ')+'】 '
      const lead='/film '+mark,delta=lead.length-parsed.tag.length
      const shift=items=>(items||[]).map(item=>({...item,offset:item.offset+delta}))
      const text=lead+old.text.slice(parsed.tag.length)
      if(text===old.text)return
      shell.setDraft({...old,text,references:shift(old.references),quotes:shift(old.quotes)})
    }
    function put(i,x){
      const next=read(shell.draftSnapshot.text).values.slice()
      if(i===7&&next.length===6)next.push('')
      next[i]=i===6&&!x?'session':x
      if(i===6){
        const id=x||activeId
        const model=entries.find(e=>e.id===id&&!e.disabled)
        if(!effortPlan(model?.reasoning,next[5]).valid)next[5]=defaults[5]
      }
      if(i===0)typing(null)
      sync(next)
    }
    const fmt={'16:9':'1920 × 1080','9:16':'1080 × 1920','1:1':'1920 × 1920'}[v[1]]
    const hasContent=!!draft.draft.slice(read(draft.draft).tag.length).trim()||!!draft.attachmentIds?.length
    const submit=async()=>{
      if(!canSubmit||busy||!hasContent||!valid||!reads.current())return
      // A settings-only reload may not have published any snapshot yet.
      // If anything changed, require a new click on the updated selection.
      await mirror.ensure()
      if(!reads.current()||mirror.getSnapshot()!==snapshot||directory.store.getSnapshot()!==selection||shell.state.getSnapshot()!==draft)return
      if(filming(draft))shell.submit('queue','click')
    }
    const headline={...align,padding:'17px 20px 13px',borderBottom:hair}
    return h('section',{'aria-label':'视频参数',style:{...style.content,boxSizing:'border-box',width:'100%',height:'100%',display:'flex',flexDirection:'column',minWidth:0,
      '--dsw-alias-brand-primary':primary,'--dsw-alias-state-business-primary':primary}},
      h('div',{style:headline},
        h('strong',{style:{fontSize:17,fontWeight:600,color:primary}},'视频参数'),
        h(Button,{size:'sm',variant:'ghost',icon:icon(IconRefreshOutlineRegular),disabled:locked,onClick:()=>{typing(null);sync(defaults,false)}},'恢复默认')),
      h('div',{style:{overflow:'auto',flex:'1 1 auto',minHeight:0,padding:'0 20px'}},
        h('div',{inert:locked?true:undefined},
          h('div',{style:{...group,borderTop:0}},
            field('制作模式',h(R.Fragment,null,
              h(SegmentedControl,{id:'film-mode',label:'制作模式',value:mode,
                options:productionModes.map(t=>({value:t,label:t})),onChange:t=>put(7,t)}),
              note(mode==='人工确认'?'关键节点由你确认后继续，保留完整审片。':'提交即授权本次制作自动推进，保留完整审片。'))),
            h('div',{style:align},caption('论文找图'),
              h(Switch,{label:'论文找图',title:'从 PDF 提取图表，供本次制作选用',checked:findFigures,disabled:busy,
                onChange:checked=>sync(read(shell.draftSnapshot.text).values,checked)}))),
          h('div',{style:group},
            h('div',{style:align},caption('模型配置'),
              h(Button,{variant:'ghost',size:'sm',title:'从设置刷新模型','aria-label':'从设置刷新模型',
                disabled:waiting||locked,icon:icon(IconRefreshOutlineRegular),onClick:refresh})),
            h(Speech,{models,value:v[4],put,locked:busy,refresh},
              h(TextModel,{entries,selection,refresh,locked:busy,value:route==='session'?'':route,onChange:x=>put(6,x)})),
            h(EffortPicker,{key:target,plan:effort,value:v[5],locked:busy,refresh,put})),
          h('div',{style:group},
            caption('画面规格'),
            field('视频时长',h('div',{style:{...row,gap:10}},
              h('div',{style:{flex:'1 1 224px',minWidth:0,display:'grid'}},
                h(SegmentedControl,{id:'film-duration',label:'视频时长',value:v[0],options:['15s','30s','60s','90s'].map(t=>({value:t,label:t})),onChange:t=>put(0,t)})),
              h('div',{style:{...row,flexWrap:'nowrap'}},
                h('span',{style:{width:78}},h(Input,{type:'number',min:5,max:300,'aria-label':'自定义时长（秒）',value:duration,
                  onChange:e=>{const x=e.target.value;if(/^(?:[5-9]|[1-9]\d|[12]\d\d|300)$/.test(x))put(0,x+'s');else typing(x)},
                  onBlur:()=>{if(!valid)typing(null)}})),h('span',{style:minor},'秒')),
              !valid?note('请输入 5–300 之间的整数'):null)),
            field('画面宽高比',h(R.Fragment,null,h(SegmentedControl,{id:'film-ratio',label:'画面宽高比',value:v[1],options:['16:9','9:16','1:1'].map((t,i)=>({value:t,label:['横屏 16:9','竖屏 9:16','方形 1:1'][i]})),onChange:x=>put(1,x)}),
              note('输出分辨率 '+fmt+' px · 30 fps · MP4')))),
          h('div',{style:group},caption('视觉风格'),
            h('div',{style:modelGrid},h(Choice,{label:'视觉主题',values:themes,index:2,active:v[2],put}),
              h(Choice,{label:'配色方案',values:palette,index:3,active:v[3],put}))))),
      h('div',{style:{...style.grid,borderTop:hair,padding:'14px 20px 16px',gap:8}},
        pending?h('div',{role:'status'},pending):!waiting&&issue?note(issue):null,
        h('div',{style:align},note(draft.attachmentIds?.length?draft.attachmentIds.length+' 个附件':hasContent?'已填写制作要求':'请在对话框填写要求或添加附件'),
          h(Button,{variant:'primary',disabled:busy||!hasContent||!valid||!canSubmit,onClick:submit},locked?'正在提交…':'提交制作'))))
  }
  function ParameterRecord({info}){
    const [open,toggle]=R.useState(false)
    const voice=info[6]==='无配音'?'':info[11]||info[6]
    const effort=info[8]
    const fields=[['文本模型',info[7]],['推理',effort],['视频时长',info[0]],['画面宽高比',info[1]],['输出分辨率',info[2]+' px · '+info[3]+' · MP4'],['视觉主题',info[4]],['配色方案',info[5]],['语音模型',voice?[info[12],info[10],voice].filter(Boolean).join(' · '):info[6]]]
    const hasPaper=info.length===(voice?15:12)&&['论文找图：开','论文找图：关'].includes(info.at(-2))
    const mode=(hasPaper||info.length===(voice?14:11))&&productionModes.includes(info.at(-1))?info.at(-1):''
    if(hasPaper)fields.unshift(['论文找图',info.at(-2).slice(-1)])
    if(mode)fields.unshift(['制作模式',mode])
    return h(DisclosureRow,{title:'视频参数',open,expandable:true,expandOnRowClick:true,onToggle:()=>toggle(x=>!x),
      headerAccessory:h('span',{style:style.note},[info[0],info[1],mode||info[7]].join(' · '))},
      h('div',{'aria-label':'本次制作参数',style:{...style.grid,gap:6,padding:'8px 2px 10px 12px'}},...fields.map(([key,value])=>
        h('div',{key,style:{...style.row,justifyContent:'space-between'}},h('span',{style:style.note},key),h('span',null,value)))))
  }
  function Surface({feed,shell,directory,navigation}){
    const draft=useNative(shell.state)
    const state=R.useSyncExternalStore(feed.subscribe,feed.snapshot,feed.snapshot)
    const [choice,select]=R.useState(null)
    if(!filming(draft))return h(Board,{feed})
    // A manual reopen should show the board even with an unsent /film draft.
    // A new native navigation (including typing /film) supersedes the last switch.
    const revision=navigation.revision
    const view=choice?.revision===revision?choice.view:navigation.params?.view==='board'?'board':'options'
    return h('div',{style:{height:'100%',display:'flex',flexDirection:'column',minWidth:0}},
      h('div',{style:{padding:'12px 20px 0'}},
        h(SegmentedControl,{id:'film-view',label:'视频制作视图',value:view,
          options:[{value:'options',label:'制作参数'},{value:'board',label:'制作看板'}],
          onChange:view=>select({view,revision})})),
      h('div',{style:{flex:'1 1 auto',minHeight:0}},
        view==='board'?h(Board,{feed}):h(Options,{shell,directory,pending:state.pending,draft})))
  }
  const createdAt=new Intl.DateTimeFormat('zh-CN',{month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hour12:false})
  function FilmLibrary({feed,state:s}){
    const projects=s.projects||[]
    if(!projects.length&&!s.indexing&&!s.indexError)return null
    return h('section',{'aria-label':'本会话视频',style:{...style.grid,gap:7}},
      h('div',{style:{...style.row,justifyContent:'space-between'}},
        h('strong',{style:{fontWeight:550,color:primary}},'本会话视频'),
        s.indexing?h('span',{role:'status',style:minor},'正在加载历史项目…'):note(projects.length+' 个项目')),
      s.indexError?h('div',{style:style.row},note('部分历史项目未加载。'),h(Button,{size:'sm',onClick:feed.refresh},'重试')):null,
      projects.length>1?h('div',{style:{...style.grid,gap:5,maxHeight:172,overflowY:'auto',padding:2}},
        ...projects.map((p,i)=>{
          const chosen=p.id===s.id
          const label=p.title||p.output||p.id
          const date=Number.isFinite(p.created)?createdAt.format(p.created):''
          const status=p.status==='running'?'制作中':p.count?p.count+' 个版本':p.status==='cancelled'?'已停止':p.status==='stopped'?'已中断':p.output?'已导出':'查看项目'
          return h('button',{key:p.id,type:'button',title:label+' · '+p.id,'aria-pressed':chosen,
            onClick:()=>feed.choose(p.id),style:{display:'grid',gap:2,minWidth:0,width:'100%',textAlign:'left',
              cursor:'pointer',color:primary,font:'inherit',borderRadius:9,padding:'7px 10px',
              border:chosen?'1px solid var(--dsw-alias-state-business-primary, #5274ce)':hair,
              background:chosen?'var(--dsw-alias-bg-layer-2, rgba(100,130,200,.09))':'transparent'}},
            h('span',{style:{fontWeight:chosen?600:450,whiteSpace:'nowrap',overflow:'hidden',textOverflow:'ellipsis'}},label),
            h('span',{style:minor},['项目 '+(projects.length-i),date,status].filter(Boolean).join(' · ')))
        })):null)
  }
  function MovieVersions({feed,state:s,item}){
    if(!s.items.length&&!s.preview)return null
    const numbered=s.items.map(m=>versionOf(m.name)[1])
    const unique=new Set(numbered).size===numbered.length
    const legacy=!s.finalApproved&&!productionModes.includes(s.detail?.split(' · ').at(-1))
    return h('div',{'aria-label':'当前项目的成片版本',style:style.row},
      s.preview?h(Pill,{key:s.preview.key,title:s.preview.name,active:item===s.preview,
        onClick:()=>feed.select(s.preview.path)},'工作预览'):null,
      s.items.length?note(s.items[0].path.startsWith(LIBRARY+'/')?'只读版本':'历史版本'):null,
      ...s.items.map((m,i)=>h(Pill,{key:m.key,title:m.name,active:m===item,
        onClick:()=>feed.select(m.path)},'V'+(unique?numbered[i]:s.items.length-i)+(/^rough-v/.test(m.name)?' 初稿':delivered(s,m)||legacy&&s.docs.final_review?.status==='pass'&&outputName(s.id,s.docs.final_review.output_path)===m.name?' 审片通过':''))))
  }
  function Board({feed}){
    R.useEffect(()=>{feed.openLibrary()},[feed])
    const s=R.useSyncExternalStore(feed.subscribe,feed.snapshot,feed.snapshot)
    const [now,tick]=R.useState(Date.now),[confirm,ask]=R.useState(false)
    R.useEffect(()=>{ask(false)},[s.id,s.start])
    const live=s.status==='running',item=s.preview?.path===s.active?s.preview:s.items.find(x=>x.path===s.active)
    R.useEffect(()=>{if(live){tick(Date.now());const t=setInterval(()=>tick(Date.now()),1000);return()=>clearInterval(t)}},[live,s.id,s.start])
    const title=s.docs.script?.title||s.docs.research_brief?.topic
    const act=s.activity||[],current=act.find(a=>!a.end)
    const modelWait=live&&s.modelSince&&!current?(s.retryLabel||'等待模型完成本轮')+' · '+clock(Math.max(0,now-s.modelSince)/1000):''
    const lastActivity=act[0]
    const log=act.length?h('div',{style:style.grid},...act.map(a=>h('div',{key:a.id,style:style.row},
      h(StateDot,{state:a.failed?'error':a.end?'done':live?'ongoing':'idle',size:12}),
      h('span',null,a.name),h('span',{style:style.note},clock((a.start-s.start)/1000)+' · '+(a.end?((a.end-a.start)/1000).toFixed(1)+' s':live?'进行中 '+clock(Math.max(0,now-a.start)/1000):'已停止'))))):null
    const currentVersion=currentMovie(s)
    const task=s.tool==='draft'?'正在生成动态初稿':s.tool==='render'?(currentVersion?'正在检查视频':'正在渲染'):({prepare:'正在准备项目',review:'正在检查视频',voice:'正在合成配音'})[s.tool]
    const label=s.reading&&!live?'正在读取项目…':s.broken&&!live?'项目暂时不可用':live?(task||current?.name||modelWait||(s.revision?'修改中':'制作中')):s.status==='cancelled'?'已停止':s.status==='stopped'?'任务中断':s.awaiting?s.awaiting+'待确认':s.preview?'工作预览已就绪，未归档':currentVersion?(currentVersion.name.startsWith('rough-v')?'初稿已导出':'已导出'):'本轮结束，尚未出片'
    const info=s.detail?.split(' · ')||[]
    return h('section',{'aria-label':'视频制作看板',style:{...style.content,boxSizing:'border-box',width:'100%',height:'100%',overflow:'auto',padding:'16px 20px 30px'}},
      h('div',{style:{...style.grid,gap:18}},
        h('div',{style:style.row},h('strong',{style:{fontSize:'var(--dsh-content-font-size,15px)',color:'var(--dsw-alias-label-primary)',fontWeight:550}},'视频制作'),
          h('span',{style:{flex:1}}),
          live&&feed.canCancel()?h(Button,{size:'sm',icon:icon(IconStopFillRegular),onClick:()=>ask(true)},'停止制作'):null,
          s.id?h(Button,{'aria-label':'刷新制作进度',title:'刷新',size:'sm',icon:icon(IconRefreshOutlineRegular),onClick:feed.refresh}):null),
        s.pending?h('div',{role:'status'},s.pending):null,
        h(FilmLibrary,{feed,state:s}),
        !s.id&&!s.pending&&!s.indexing&&!s.indexError?note('本会话暂无视频。在对话框输入 /film 创建项目。'):null,
        s.id?h(R.Fragment,null,
          h('div',{style:{...style.grid,gap:6}},h('div',{style:style.row,role:'status'},
            h(StateDot,{state:live?'ongoing':s.status==='settled'&&currentVersion&&!s.preview?'done':'warning',size:15,appearance:'step'}),
            h('span',null,label),s.detail==='历史项目'?null:h('span',{style:style.note},clock(((s.end||now)-s.start)/1000))),
            title?h('strong',{style:{fontWeight:550,color:'var(--dsw-alias-label-primary)'}},str(title,100)):null,
            s.detail==='历史项目'?note('历史项目 · '+s.id):null),
          s.detail!=='历史项目'?h(ParameterRecord,{key:s.id,info}):null,
          s.notice?note(s.notice):null,
          s.broken&&live?note('等待项目目录就绪…'):null,
          item&&item===s.preview?note('这是项目工作文件，尚未归档或完成审片，不会替换只读版本。'):
            item&&!s.preview&&s.revision>0&&!currentVersion?note(live?'正在修改，以下仍为上一版。':'本轮未生成新版本，以下为上一版。'):null,
          s.broken&&!live?note('无法读取原项目目录，请确认文件仍在，然后刷新。'):null,
          !s.reading&&!s.broken&&!live&&!item&&s.output?note('未找到可播放的成片，请刷新成片库。'):null,
          h(MovieVersions,{feed,state:s,item}),
          item?.name.startsWith('rough-v')?note(live?'动态初稿已可播放，精修期间仍可查看。':'动态初稿 · 未完成终审'):null,
          item&&item!==preferredMovie(s)?note(s.finalApproved&&!s.preview?'终审版本为 '+s.output+'，当前播放保持不变。':'新版已就绪，当前播放保持不变。'):null,
          item?h(Asset,{feed,key:item.key,item}):null,
          h('div',{style:style.grid},h('strong',{style:{fontWeight:500}},'制作过程'),h(Steps,{key:s.id+':'+s.start,feed,state:s}),log?h(Step,{title:'工具记录',status:live&&current?'ongoing':'idle',detail:lastActivity?.name,body:log}):null),
          note(item?item.path.slice(ROOT.length+1,-item.name.length):'projects/'+s.id+'/renders/'),
          h(Modal,{open:confirm&&live,onClose:()=>ask(false),title:'停止制作？',description:'将停止当前对话正在执行的任务，已写入的素材和视频会保留。',
            footer:h(R.Fragment,null,h(Button,{onClick:()=>ask(false)},'继续制作'),h(Button,{variant:'primary',onClick:()=>{ask(false);void feed.cancel()}},'确认停止'))})):null))
  }
  return {inject:['slots','sessions','conversation','modelDirectories','uiSession','sidebarRight','sidebarRightTabs','remote','remote:session','remote:workspaceFiles','configForms','remote:settings'],apply(ctx){
    registry=ctx.modelDirectories
    mirror=ctx.configForms.describe()
    const save=(value,rev)=>ctx.remote.settings.mutate(speechNs,[{op:'set',path:['speechModels'],value}],rev)
    ctx.slots.inject('settings.models.footer',()=>ctx.slots.register({name:'settings.models.footer',id:'film-speech',order:32,inject:()=>({face:mirror,save,registry:ctx.modelDirectories})},SpeechSettings))
    const current=ctx.uiSession.adapter.current,subs=new Set()
    let active
    function sync(){
      const sid=current.getSnapshot().key
      if(active?.sid===sid)return
      active?.stop()
      active=sid?connect(ctx,sid,()=>current.getSnapshot().key===sid):null
      for(const fn of subs)fn()
    }
    function listen(fn){subs.add(fn);return()=>subs.delete(fn)}
    const get=()=>active
    function Body({sid,useTabInfo}){
      const {tab}=useTabInfo()
      const feed=R.useSyncExternalStore(listen,get,get)
      if(feed?.sid!==sid)return null
      const scope=ctx.sessions.scope(sid),shell=scope?.get('conversation')?.input.for(scope)
      return shell?h(Surface,{key:sid,feed,shell,navigation:tab.navigation,directory:ctx.modelDirectories.directoryFor(sid)}):h(Board,{key:sid,feed})
    }
    // This launcher belongs to the session, not the tab, job or draft.
    const launcher=sid=>({open:()=>{
      if(current.getSnapshot().key!==sid)return
      ctx.sidebarRight.openTab(KIND,{revealIfOpened:true,params:{view:'board'}})
      if(active?.sid===sid&&active.snapshot().id)active.refresh()
    }})
    function Shortcut({open}){
      return h(Button,{title:'打开视频制作看板','aria-label':'视频制作看板',size:'sm',icon:icon(IconPlayOutlineRegular),onClick:open},'制作看板')
    }
    function BlankShortcut({useSession,open}){
      // DSH omits header utilities on the blank-session welcome screen.
      return useSession(s=>s.blank)?h(Shortcut,{open}):null
    }
    ctx.effect(()=>ctx.sidebarRightTabs.register({id:ID,kind:KIND,priority:'extension',multiple:false,
      title:()=>'视频制作',guide:[{id:'shelf',order:14,title:()=>'视频制作',description:()=>'查看制作过程和成片',icon:IconPlayOutlineRegular}]}),'film: native right tab')
    const seat='sidebar.right.pane.tab',head='conversation.session.header.utilities'
    ctx.effect(()=>ctx.slots.inject(seat,()=>ctx.slots.register({name:seat,key:ID,inject:sid=>({sid})},Body)),'film: tab body')
    ctx.effect(()=>ctx.slots.inject(head,()=>ctx.slots.register({name:head,id:ID,order:29,inject:launcher},Shortcut)),'film: persistent board shortcut')
    const input='conversation.input.left'
    ctx.effect(()=>ctx.slots.inject(input,()=>ctx.slots.register({name:input,id:ID,order:29,inject:launcher},BlankShortcut)),'film: blank session shortcut')
    ctx.effect(()=>{const off=current.subscribe(sync);sync();return()=>{off();active?.stop();subs.clear()}},'film: selected session')
  }}
}})
