// DSH right-pane extension. Only a durable /film command starts a task.
// No private DOM access, page patch, custom server, or reasoning text.
window.__ModuleLoader__.load({id:'dsh-film-studio',factory:require=>{
  'use strict'
  const R=require('react'),h=R.createElement
  const {Button,Pill,SegmentedControl,Input,Menu,IconChevronDownOutlineRegular,StateDot,DisclosureRow,Modal,IconPlayOutlineRegular,
    IconDownloadOutlineRegular,IconRefreshOutlineRegular,IconStopFillRegular}=require('@deepseek-ai/dsh-client-ui-primitives/client')
  const ID='dsh-film-studio',KIND='montage-video',ROOT='/home/film/mon5',BASE=ROOT+'/projects'
  const MB=1024*1024,MAX=256*MB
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
    if(r.absolutePath!==item.path || r.version!==item.version || r.offset!==offset || r.bytes!==item.bytes ||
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
  // Projection from Session events. Never inspect user prompts, assistant chunks or internal traces.
  function connect(ctx,sid,isSelected){
    const api=ctx.remote.workspaceFiles,signalOwner=new AbortController(),signal=signalOwner.signal
    const subs=new Set(),watches=new Map(),blobs=new Map(),history=new Map(),calls=new Map(),docsCache=new Map()
    let state={sid,activity:[],items:[],audio:[],docs:{},versions:[],status:'none',id:'',active:'',pending:''}
    let ended=false,stop,latest=-1,selectedJob='',timer,busy=false,rerun=false,checkLater,stale=0
    const storage='dsh-film-v1:'+sid
    const patch=data=>{
      if(ended)return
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
        const list=[...history.values()].slice(-16).map(({id,detail,start,end,status,pages,steps,issues,checked})=>({id,detail,start,end,status,pages,steps,issues,checked}))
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
        selectedJob=id;stale++;blobs.clear();docsCache.clear();unwatch()
        patch({items:[],audio:[],docs:{},active:'',preview:'',broken:false,started:false})
      }
      patch({...job,versions:[...history.keys()].reverse(),pending:''})
      schedule(15)
    }
    function update(job,more){
      Object.assign(job,more)
      if(job.id===selectedJob)patch(more)
    }
    function watch(path){
      if(watches.has(path)||ended)return
      const stream=ctx.remote.$stream({name:'film '+path,open:l=>api.changes(sid,{path},l),ended:()=>new Error('film watch ended')})
      watches.set(path,stream)
      ;(async()=>{
        try{
          for await(const x of stream){
            if(ended)break
            if(x.value.kind==='ready')x.accept()
            schedule(115)
          }
        }catch{/* Reconcile on Session events or via a bounded fallback. */}
        finally{if(watches.get(path)===stream)watches.delete(path);await stream.dispose()}
      })().catch(()=>{})
    }
    const list=async path=>ok(await api.list(sid,{path},signal)).entries
    async function stat(path){
      const info=ok(await api.stat(sid,{path},signal))
      if(info.absolutePath!==path||!Number.isSafeInteger(info.bytes)||info.bytes<1)throw new Error('unreadable')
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
      const files=await list(dir).catch(()=>null)
      if(!files||rev!==stale)return []
      watch(dir)
      const movies=kind==='video',arr=[]
      for(const entry of files){
        if(ended||rev!==stale)return []
        if(entry.type!=='file'||!(movies?video(entry.name):/^[\w.-]+\.mp3$/i.test(entry.name)))continue
        try{
          const item=await stat(dir+'/'+entry.name)
          let old=blobs.get(item.path)
          if(old?.key!==item.key){
            if(movies){
              if(!await complete(api,sid,item,signal))continue
              await new Promise(done=>setTimeout(done,160))
              if(item.key!==(await stat(item.path)).key){rerun=true;continue}
            }
            if(rev!==stale)break
            old={...item,order:Date.now()};blobs.set(item.path,old)
          }
          arr.push(old)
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
        const entries=await list(dir)
        if(ended||rev!==stale)return
        watch(dir)
        const [docs,items,audio]=await Promise.all([readDocs(dir+'/artifacts',rev),media(dir+'/renders','video',rev),media(dir+'/assets/audio','audio',rev)])
        if(ended||rev!==stale)return
        items.sort((a,b)=>b.order-a.order)
        const fresh=items.find(v=>!state.items.some(u=>u.key===v.key))
        const active=fresh?.path||items.find(v=>v.path===state.active)?.path||items[0]?.path||''
        const started=entries.some(e=>['project.json','.dsh-openmontage'].includes(e.name))
        const hasSource=entries.some(e=>e.name==='hyperframes')&&await stat(dir+'/hyperframes/index.html').then(()=>true,()=>false)
        if(ended||rev!==stale)return
        patch({items,active,docs,audio,started,hasSource,broken:false})
        if(fresh&&state.status==='running'&&id===[...history.keys()].at(-1))reveal()
      }catch{if(rev===stale)patch({broken:true})}
      finally{
        busy=false
        clearTimeout(checkLater)
        if(ended)return
        if(rerun||rev!==stale){rerun=false;schedule(120)}
        else if(state.status==='running')checkLater=setTimeout(scan,state.broken?980:3500)
        else unwatch()
      }
    }
    const stamp=(job,key,t)=>{
      if(!job.steps[key])update(job,{steps:{...job.steps,[key]:t}})
    }
    function take(rows,live){
      let dirty=false,changed=false
      let job=history.get([...history.keys()].at(-1))
      for(const r of rows){
        const e=r.event
        if(r.type!=='event'||!e||e.seq<=latest)continue
        latest=e.seq
        const d=e.data,t=eventTime(e)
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
          job={id,detail,start:action?.time||t,end:0,status:'running',steps:{},issues:[],checked:false,pages:0,activity:[],tool:''}
          history.set(id,job);changed=dirty=true
          if(live){choose(id);if(Date.now()-t<20000)reveal()}
          continue
        }
        // A pre-upgrade rendering in this exact Session remains accessible, read only.
        if(!job&&e.type==='tool/call'&&/^openmontage_(render|review)$/.test(d.name)){
          let project
          try{project=JSON.parse(d.arguments).project}catch{}
          if(validId(project)&&!/^film-/.test(project)){
            job={id:project,detail:'历史项目',start:t,end:t,status:'settled',steps:{},issues:[],checked:false,pages:0,activity:[],tool:''}
            history.set(project,job);changed=dirty=true
          }
          continue
        }
        if(!job||job.status!=='running')continue
        if(e.type==='tool/call'){
          const label={openmontage_prepare:'准备项目',openmontage_render:'渲染和技术检查',openmontage_voice:'合成配音',openmontage_review:'检查成片',read_image:'查看画面',read:'读取文件',write:'写入文件',edit:'修改文件',bash:'执行命令',skill:'读取技能',todo_write:'更新计划',job_output:'检查任务结果'}[d.name]
          const activity=[{name:typeof label==='string'?label:'调用工具',id:d.callId,start:t},...job.activity].slice(0,20)
          update(job,{activity})
          if(!/^openmontage_(?:prepare|render|review|voice)$/.test(d.name))continue
          const op=d.name.slice(12)
          calls.set(d.callId,{op,id:job.id})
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
          update(job,{tool:'',notice:m.isError?'工具执行未通过，等待后续处理。':data.blocked?'部分配音未完成。':''})
          if(!m.isError){
            if(call.op==='prepare')update(job,{pages:Number(data.paper?.pages)||job.pages})
            if(['render','review'].includes(call.op)){
              update(job,{checked:data.technical_pass===true,issues:Array.isArray(data.issues)?data.issues.slice(0,8).map(v=>str(v,100)):[]})
            }
            stamp(job,call.op,t)
          }
          dirty=true
        }else if(e.type==='turn/end'){
          const kind=d.reason?.kind
          update(job,{end:t,tool:'',status:kind==='aborted'?'cancelled':kind==='completed'?'settled':'stopped'})
          dirty=true
        }
      }
      if(changed&&job&&job.id!==selectedJob)choose(job.id)
      if(dirty){remember();schedule(45)}
    }
    function attach(){
      if(stop||ended)return
      const b=ctx.sessions.binding(sid)
      if(!b)return
      const events=b.eventSource
      take(events.getSnapshot().entries,false)
      if(!history.size){
        try{
          for(const j of JSON.parse(sessionStorage.getItem(storage)||'[]')){
            if(validId(j?.id)&&typeof j.detail==='string')history.set(j.id,j)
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
        else if(s.change.kind==='replace')take(s.entries,true)
      })

    }
    attach()
    const retry=stop?null:setInterval(()=>{attach();if(stop)clearInterval(retry)},600)
    return {api,sid,subscribe:fn=>{subs.add(fn);return()=>subs.delete(fn)},snapshot:()=>state,
      choose,select:path=>patch({active:path}),refresh:()=>schedule(0),
      async cancel(){
        if(state.status!=='running'||!isSelected()||selectedJob!==[...history.keys()].at(-1))return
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
      return ()=>{controller.abort();if(obj)URL.revokeObjectURL(obj)}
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
  function Steps({state:s,feed}){
    const d=s.docs,script=d.script,plan=d.scene_plan,report=d.final_review,proposal=d.proposal_packet
    const selected=proposal?.concept_options?.find?.(a=>a?.id===proposal.selected_concept?.concept_id)||proposal?.concept_options?.[0]
    const scenes=Array.isArray(plan?.scenes)?plan.scenes:[],parts=Array.isArray(script?.sections)?script.sections:[]
    const hasMedia=s.items.length>0,voice=s.detail==='历史项目'?s.audio.length>0:s.detail.split(' · ')[6]!=='无配音'
    const preview=arr=>arr.slice(0,60).map((a,n)=>h('div',{key:n,style:{marginBottom:10}},note([Number.isFinite(a?.start_seconds)?clock(a.start_seconds):n+1,str(a?.label||a?.id,50)].filter(Boolean).join('  ')),str(a?.text||a?.description,420)))
    const checked=report?.status==='pass'||s.checked
    const issues=[...s.issues,...(Array.isArray(report?.issues_found)?report.issues_found.map(a=>str(a?.description||a,180)).filter(Boolean):[])]
    const rows=[
      ['接收素材',s.id,s.detail==='历史项目'?'历史任务':Number(s.detail.split(' · ')[9])>0?s.detail.split(' · ')[9]+' 个附件':'文字需求'],
      ['准备项目',s.started||s.steps.prepare,s.pages?s.pages+' 页 PDF':s.started?'已建项目':'',null,'prepare'],
      ['研究分析',d.research_brief,'',str(d.research_brief?.research_summary,850)||str(d.research_brief?.topic)],
      ['视觉方案',proposal,'',[str(selected?.title),str(selected?.visual_approach),str(proposal?.production_plan?.playbook)].filter(Boolean).join('\n')],
      ['旁白脚本',script,parts.length?parts.length+' 段':'',parts.length?preview(parts):str(script?.title)],
      ['分镜设计',plan,scenes.length?scenes.length+' 个场景':'',scenes.length?preview(scenes):null],
      ...(voice?[['语音合成',s.steps.voice||s.audio.length,s.audio.length?s.audio.length+' 个音频':'',s.audio.length?h(AudioList,{feed,list:s.audio}):null,'voice']]:[]),
      ['素材与编排',d.edit_decisions||d.asset_manifest||s.hasSource,s.hasSource?'已有动画源文件':'',str(d.edit_decisions?.render_runtime)],
      ['视频渲染',hasMedia,hasMedia?s.items.length+' 个版本':'',null,'render'],
      ['质量检查',checked||issues.length,issues.length?'请核对':report?.status==='pass'?'审片通过':s.checked?'技术检查通过':'',issues.join('\n'),'review']
    ]
    return h('div',{style:{...style.grid,gap:9}},...rows.map(([title,done,detail,body,op],i)=>{
      const active=s.status==='running'&&op&&(s.tool===op||(s.tool==='render'&&op==='review'&&hasMedia))&&!done
      const status=i===rows.length-1&&issues.length?'warning':done?'done':active?'ongoing':'idle'
      return h(Step,{key:title,title,status,detail:detail||(active?'进行中':done?'已记录':''),body})
    }))
  }
  const defaults=['60s','16:9','自动主题','自动配色','无配音','自动推理']
  const themes=['自动主题','极简图解','扁平动效','清爽专业','杂志极简','手绘叙事','光谱科普']
  const palette=['自动配色','浅色','深色','暖色','冷色','高对比']
  const row={display:'flex',alignItems:'center',flexWrap:'wrap',gap:8}
  const minor={fontSize:'var(--dsh-content-font-size-secondary,13px)',color:'var(--dsw-alias-label-tertiary)'}
  function read(text){
    const tag=text.match(/^\/film\s*【视频：([^】\n]+)】\s*/u)
    const data=tag?.[1].split(' · ')
    return {tag:tag?.[0]||text.match(/^\/film\s*/u)?.[0]||'',values:data&&(data.length===6||data.length===7)?data:defaults}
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
  function Options({shell,directory,pending,draft}){
    const snapshot=useNative(mirror),view=snapshot.view
    const selection=useNative(directory.store)
    const [failure,warn]=R.useState(false)
    const refresh=R.useCallback(()=>{
      warn(false)
      Promise.all([mirror.ensure({refresh:true}),registry.refreshCatalog()]).catch(()=>warn(true))
    },[])
    R.useEffect(refresh,[directory,refresh])
    const {texts,speech:models}=joinModels(selection.groups,configured(view),savedModels(view))
    const entries=texts.map(e=>({...e,id:modelKey(e.provider,e.model)}))
    const v=read(draft.draft).values
    const current=selection.pending||selection.current
    const activeId=current&&modelKey(current.provider,current.model)
    const target=v[6]||activeId
    const selected=entries.find(e=>!e.disabled&&e.id===target)
    const effort=effortPlan(selected?.reasoning,v[5],target===activeId?current?.reasoningEffort:undefined)
    const voiceOK=resolveSpeech(models,v[4]).valid
    const waiting=snapshot.status==='loading'||selection.status==='loading'
    const issue=failure||snapshot.error||selection.error?'模型设置读取失败，请重新打开下拉框。':
      !selected?'请在设置中启用文本模型并重新选择。':
      !effort.valid?'推理等级已变更，请重新选择或恢复默认。':!voiceOK?'请重新选择语音模型和音色，或选择无配音。':''
    const canSubmit=!waiting&&!issue&&!!view
    const [entry,typing]=R.useState(null)
    const duration=entry??v[0].slice(0,-1)
    const valid=/^(?:[5-9]|[1-9]\d|[12]\d\d|300)$/.test(duration)
    const locked=!['plain','claimed'].includes(draft.phase)
    const busy=locked||!!selection.pending
    function sync(next){
      const old=shell.draftSnapshot,parsed=read(old.text)
      if(!filming(shell.state.getSnapshot())||locked||!parsed.tag)return
      const mark=next.join('|')===defaults.join('|')?'':'【视频：'+next.join(' · ')+'】 '
      const lead='/film '+mark,delta=lead.length-parsed.tag.length
      const shift=items=>(items||[]).map(item=>({...item,offset:item.offset+delta}))
      const text=lead+old.text.slice(parsed.tag.length)
      if(text===old.text)return
      shell.setDraft({...old,text,references:shift(old.references),quotes:shift(old.quotes)})
    }
    function put(i,x){
      const next=read(shell.draftSnapshot.text).values.slice()
      if(i===6&&!x)next.length=6;else next[i]=x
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
    const submit=()=>{
      if(canSubmit&&!busy&&hasContent&&valid&&filming(shell.state.getSnapshot()))shell.submit('queue','click')
    }
    const headline={...align,padding:'17px 20px 13px',borderBottom:hair}
    return h('section',{'aria-label':'视频参数',style:{...style.content,boxSizing:'border-box',width:'100%',height:'100%',display:'flex',flexDirection:'column',minWidth:0,
      '--dsw-alias-brand-primary':primary,'--dsw-alias-state-business-primary':primary}},
      h('div',{style:headline},
        h('strong',{style:{fontSize:17,fontWeight:600,color:primary}},'视频参数'),
        h(Button,{size:'sm',variant:'ghost',icon:icon(IconRefreshOutlineRegular),disabled:locked,onClick:()=>{typing(null);sync(defaults)}},'恢复默认')),
      h('div',{style:{overflow:'auto',flex:'1 1 auto',minHeight:0,padding:'0 20px'}},
        h('div',{inert:locked?true:undefined},
          h('div',{style:{...group,borderTop:0}},
            h('div',{style:align},caption('模型配置'),
              h(Button,{variant:'ghost',size:'sm',title:'从设置刷新模型','aria-label':'从设置刷新模型',
                disabled:waiting||locked,icon:icon(IconRefreshOutlineRegular),onClick:refresh})),
            h(Speech,{models,value:v[4],put,locked:busy,refresh},
              h(TextModel,{entries,selection,refresh,locked:busy,value:v[6],onChange:x=>put(6,x)})),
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
    return h(DisclosureRow,{title:'视频参数',open,expandable:true,expandOnRowClick:true,onToggle:()=>toggle(x=>!x),
      headerAccessory:h('span',{style:style.note},[info[0],info[1],info[7]].join(' · '))},
      h('div',{'aria-label':'本次制作参数',style:{...style.grid,gap:6,padding:'8px 2px 10px 12px'}},...fields.map(([key,value])=>
        h('div',{key,style:{...style.row,justifyContent:'space-between'}},h('span',{style:style.note},key),h('span',null,value)))))
  }
  function Surface({feed,shell,directory}){
    const draft=useNative(shell.state)
    const state=R.useSyncExternalStore(feed.subscribe,feed.snapshot,feed.snapshot)
    if(filming(draft))return h(Options,{shell,directory,pending:state.pending,draft})
    return h(Board,{feed})
  }
  function Board({feed}){
    const s=R.useSyncExternalStore(feed.subscribe,feed.snapshot,feed.snapshot)
    const [now,tick]=R.useState(Date.now),[confirm,ask]=R.useState(false)
    const live=s.status==='running',item=s.items.find(x=>x.path===s.active)
    R.useEffect(()=>{if(live){tick(Date.now());const t=setInterval(()=>tick(Date.now()),1000);return()=>clearInterval(t)}},[live,s.id])
    const title=s.docs.script?.title||s.docs.research_brief?.topic
    const act=s.activity||[],current=act.find(a=>!a.end)
    const lastActivity=act[0]
    const log=act.length?h('div',{style:style.grid},...act.map(a=>h('div',{key:a.id,style:style.row},
      h(StateDot,{state:a.failed?'error':a.end?'done':live?'ongoing':'idle',size:12}),
      h('span',null,a.name),h('span',{style:style.note},clock((a.start-s.start)/1000)+' · '+(a.end?((a.end-a.start)/1000).toFixed(1)+' s':live?'进行中':'已停止'))))):null
    const task=s.tool==='render'?(item?'正在检查视频':'正在渲染'):({prepare:'正在准备项目',review:'正在检查视频',voice:'正在合成配音'})[s.tool]
    const label=live?(task||current?.name||'制作中'):s.status==='cancelled'?'已停止':s.status==='stopped'?'任务中断':item?'已导出':'本轮结束，尚未出片'
    const info=s.detail?.split(' · ')||[]
    return h('section',{'aria-label':'视频制作看板',style:{...style.content,boxSizing:'border-box',width:'100%',height:'100%',overflow:'auto',padding:'16px 20px 30px'}},
      h('div',{style:{...style.grid,gap:18}},
        h('div',{style:style.row},h('strong',{style:{fontSize:'var(--dsh-content-font-size,15px)',color:'var(--dsw-alias-label-primary)',fontWeight:550}},'视频制作'),
          h('span',{style:{flex:1}}),
          live&&s.id===s.versions[0]?h(Button,{size:'sm',icon:icon(IconStopFillRegular),onClick:()=>ask(true)},'停止制作'):null,
          s.id?h(Button,{'aria-label':'刷新制作进度',title:'刷新',size:'sm',icon:icon(IconRefreshOutlineRegular),onClick:feed.refresh}):null),
        s.pending?h('div',{role:'status'},s.pending):null,
        !s.id&&!s.pending?note('在对话框输入 /film，添加制作要求或附件后发送。'):null,
        s.id?h(R.Fragment,null,
          s.versions.length>1?h('div',{style:style.row},...s.versions.map((v,i)=>h(Pill,{key:v,active:v===s.id,title:v,onClick:()=>feed.choose(v)},'任务 '+(s.versions.length-i)))):null,
          h('div',{style:{...style.grid,gap:6}},h('div',{style:style.row,role:'status'},
            h(StateDot,{state:live?'ongoing':s.status==='settled'&&item?'done':'warning',size:15,appearance:'step'}),
            h('span',null,label),s.detail==='历史项目'?null:h('span',{style:style.note},clock(((s.end||now)-s.start)/1000))),
            title?h('strong',{style:{fontWeight:550,color:'var(--dsw-alias-label-primary)'}},str(title,100)):null,
            s.detail==='历史项目'?note('历史项目 · '+s.id):null),
          s.detail!=='历史项目'?h(ParameterRecord,{key:s.id,info}):null,
          s.notice?note(s.notice):null,
          s.broken&&live?note('等待项目目录就绪…'):null,
          item?h(Asset,{feed,key:item.key,item}):null,
          s.items.length>1?h('div',{style:style.row},...s.items.map((m,i)=>h(Pill,{key:m.key,title:m.name,active:m===item,onClick:()=>feed.select(m.path)},'版本 '+(s.items.length-i)))):null,
          h('div',{style:style.grid},h('strong',{style:{fontWeight:500}},'制作过程'),h(Steps,{feed,state:s}),log?h(Step,{title:'工具记录',status:live&&current?'ongoing':'idle',detail:lastActivity?.name,body:log}):null),
          note('projects/'+s.id+'/renders/'),
          h(Modal,{open:confirm&&live,onClose:()=>ask(false),title:'停止制作？',description:'将停止当前对话正在执行的任务，已写入的素材和视频会保留。',
            footer:h(R.Fragment,null,h(Button,{onClick:()=>ask(false)},'继续制作'),h(Button,{variant:'primary',onClick:()=>{ask(false);void feed.cancel()}},'确认停止'))})):null))
  }
  return {inject:['slots','sessions','conversation','modelDirectories','uiSession','sidebarRight','sidebarRightTabs','remote','remote:workspaceFiles','configForms','remote:settings'],apply(ctx){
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
    function Body({sid}){
      const feed=R.useSyncExternalStore(listen,get,get)
      if(feed?.sid!==sid)return null
      const scope=ctx.sessions.scope(sid),shell=scope?.get('conversation')?.input.for(scope)
      return shell?h(Surface,{key:sid,feed,shell,directory:ctx.modelDirectories.directoryFor(sid)}):h(Board,{key:sid,feed})
    }
    function Shortcut({feed,open,shell}){
      const draft=useNative(shell.state)
      const s=R.useSyncExternalStore(feed.subscribe,feed.snapshot,feed.snapshot)
      return s.id||filming(draft)?h(Button,{title:'视频制作看板','aria-label':'视频制作看板',size:'sm',icon:icon(IconPlayOutlineRegular),onClick:open},'制作看板'):null
    }
    function Header({sid,open}){
      const feed=R.useSyncExternalStore(listen,get,get)
      const scope=ctx.sessions.scope(sid),shell=scope?.get('conversation')?.input.for(scope)
      return shell&&feed?.sid===sid?h(Shortcut,{feed,open,shell}):null
    }
    ctx.effect(()=>ctx.sidebarRightTabs.register({id:ID,kind:KIND,priority:'extension',multiple:false,
      title:()=>'视频制作',guide:[{id:'shelf',order:14,title:()=>'视频制作',description:()=>'查看制作过程和成片',icon:IconPlayOutlineRegular}]}),'film: native right tab')
    const seat='sidebar.right.pane.tab',head='conversation.session.header.utilities'
    ctx.effect(()=>ctx.slots.inject(seat,()=>ctx.slots.register({name:seat,key:ID,inject:sid=>({sid})},Body)),'film: tab body')
    ctx.effect(()=>ctx.slots.inject(head,()=>ctx.slots.register({name:head,id:ID,order:29,inject:sid=>({sid,open:()=>ctx.sidebarRight.openTab(KIND,{revealIfOpened:true})})},Header)),'film: task shortcut')
    ctx.effect(()=>{const off=current.subscribe(sync);sync();return()=>{off();active?.stop();subs.clear()}},'film: selected session')
  }}
}})
