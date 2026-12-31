/** Read a single exported or on-disk session. No prompts, paths or tool args in output. */
import fs from 'node:fs'
import {zstdDecompressSync} from 'node:zlib'
import {pathToFileURL} from 'node:url'
export function profile(rows,now=Date.now()){
  const turns=[]
  let t,step,call
  for(const {type,time,data:d={}} of rows){
    if(type==='turn/start'){t={start:time,steps:0,modelMs:0,toolMs:0,errors:0,validation:0,retries:0,limited:0,transport:0,spills:0,stageErrors:0,tools:{},slow:[],patchesSaved:0};step=call=null}
    if(!t)continue
    if(type==='command/done'&&/^视频制作 · film-[0-9a-f]{12}/.test(d.text||''))turns.push(t)
    if(type==='llm/retry'){
      t.retries++
      if(d.failure?.status===429)t.limited++
      else if(d.failure?.code==='TRANSPORT')t.transport++
    }
    if(type==='step/start'){step=time;t.steps++}
    if(type==='assistant/message'&&step!=null){
      const ms=time-step
      t.modelMs+=ms
      if(ms>=30000)t.slow.push({step:t.steps,ms,output:d.usage?.outputTokens})
      // Sum only reported counts, never infer a bill from context length.
      const fields=['inputTokens','outputTokens','cacheReadTokens','cacheWriteTokens']
      const valid=k=>Number.isSafeInteger(d.usage?.[k])&&d.usage[k]>=0
      if(!valid('inputTokens')||!valid('outputTokens'))t.usageMissing=(t.usageMissing||0)+1
      for(const k of fields)if(valid(k)){
        t.tokens??={}
        t.tokens[k]=(t.tokens[k]||0)+d.usage[k]
      }
      t.lastContext=d.usage?.totalTokens
      t.cacheRead=d.usage?.cacheReadTokens
      step=null
    }
    if(type==='tool/call'){
      // Count time with any tool pending once, even if tools overlap.
      call??={start:time,ids:new Set()}
      call.ids.add(d.callId)
      if(d.name==='openmontage_patch')(call.patches??=new Set()).add(d.callId)
      const name=/^(openmontage_(?:prepare|stage|save|patch|checkpoint|assemble|draft|preview|review|render|voice)|bash|write|edit|read|read_image|web_fetch)$/.test(d.name)?d.name:'other'
      t.tools[name]=(t.tools[name]||0)+1
    }
    if(type==='tool/result'){
      const msg=d.message||{}
      const text=Array.isArray(msg.content)?msg.content.filter(c=>c.type==='text').map(c=>c.text).join('\n'):''
      if(text.includes('/tmp/dsh-spill-')&&text.includes('Use read with offset/limit'))t.spills++
      let result
      if(/^\s*\{/.test(text))try{result=JSON.parse(text)}catch{}
      const figures=result?.paper?.figures
      if(!t.paperFigures&&Number.isSafeInteger(figures?.count)&&Number.isSafeInteger(figures?.elapsed_ms))
        t.paperFigures={count:figures.count,cached:figures.cached===true,elapsedMs:figures.elapsed_ms}
      if(result?.protected===true&&Number.isSafeInteger(result.version)&&result.technical_pass===true){
        if(t.firstPlayableMs==null)t.firstPlayableMs=time-t.start
        if(result.rough===true&&t.firstRoughMs==null){
          t.firstRoughMs=time-t.start
          if(t.tokens)t.tokensToRough={...t.tokens}
        }
        if(result.rough===false&&t.firstRefinedMs==null){
          t.firstRefinedMs=time-t.start
          if(t.tokens)t.tokensToCut={...t.tokens}
        }
      }
      if(result?.saved===true&&result.validated===true&&call?.patches?.has(msg.toolCallId))t.patchesSaved++
      const validation=(result?.draft===true&&Array.isArray(result.issues))||/jsonschema\.exceptions\.ValidationError:|"status"\s*:\s*"needs_patch"/.test(text)
      const cp=result?.checkpoint??result
      if(cp?.status==='awaiting_human')t.awaitingApproval=true
      if(cp?.status==='completed')t.awaitingApproval=false
      if(cp?.stage==='compose'&&cp.written===true&&cp.status==='completed'&&t.firstRefinedMs!=null)
        t.reviewedMs??=time-t.start
      const failedStage=cp?.written===false && !!cp.reason
      if(failedStage)t.stageErrors++
      if(validation)t.validation++
      if(validation||failedStage||msg.isError||text.includes('Traceback (most recent call last):'))t.errors++
      if(call?.ids.delete(msg.toolCallId)&&!call.ids.size){t.toolMs+=time-call.start;call=null}
    }
    if(type==='turn/end'){t.elapsedMs=time-t.start;t=null}
  }
  if(t){
    t.elapsedMs=now-t.start
    if(step!=null||call)t.pending={kind:call?'tool':'model',ms:now-(call?.start??step)}
  }
  return turns
}

if(process.argv[1]&&import.meta.url===pathToFileURL(process.argv[1]).href){
  const file=process.argv[2]
  if(!file)throw Error('Pass one session.jsonl[.zstd] file')
  let previous
  const show=()=>{
    const buf=fs.readFileSync(file)
    const data=(file.endsWith('.zstd')?zstdDecompressSync(buf):buf).toString()
    const rows=data.split('\n').filter(Boolean).map(line=>JSON.parse(line))
    const report=JSON.stringify(profile(rows).at(-1)??{film:false})
    if(report!==previous)console.log(report)
    previous=report
  }
  if(process.argv.includes('--follow')){
    const sample=()=>{try{show()}catch{console.error('Session snapshot unavailable; retrying.')}}
    sample()
    setInterval(sample,10000)
  }else{
    try{show()}catch{console.error('Cannot read this session snapshot.');process.exitCode=1}
  }
}
