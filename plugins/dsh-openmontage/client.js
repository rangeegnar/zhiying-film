// Native DSH Web client module. No DOM patching and no auto-submit.
window.__ModuleLoader__.load({id:'dsh-openmontage',factory:require=>{
  const React=require('react'),h=React.createElement
  const styles=['自由创作','极简图解','扁平动效','清爽专业','杂志极简','手绘叙事','光谱科普']
  const keys=['','minimalist-diagram','flat-motion-graphics','clean-professional','premium-minimalist','anime-ghibli','sky-spectrum']
  const accent='var(--dsw-alias-state-business-primary,#2563eb)'
  const control={display:'inline-flex',alignItems:'center',justifyContent:'center',gap:6,borderRadius:9,border:'1px solid color-mix(in srgb,currentColor 14%,transparent)',font:'inherit',fontSize:13,cursor:'pointer',padding:'7px 11px',background:'transparent',color:'inherit',lineHeight:'18px'}
  function mark(){
    return h('svg',{width:17,height:17,viewBox:'0 0 24 24',fill:'none','aria-hidden':'true'},
      h('rect',{x:1.5,y:2.5,width:21,height:19,rx:5,fill:accent}),
      h('path',{d:'M9 7.7L16.3 12 9 16.3Z',fill:'white'}))
  }
  function Studio(props){
    const [open,show]=React.useState(false),[style,s]=React.useState('自由创作')
    const [seconds,d]=React.useState('60'),[ratio,r]=React.useState('横屏 16:9'),[voice,v]=React.useState('中文配音')
    const [note,setNote]=React.useState('')
    function add(){
      const key=keys[styles.indexOf(style)]
      const text='请用 OpenMontage 制作'+seconds+'秒动态视频，'+ratio+'，'+(key?style+'（'+key+'）':'自由创作，不套固定模板')+'，'+voice+'，仅在本地导出 1080p / 30fps MP4，不配乐、不发布。请优先调用 openmontage_prepare，若附有 PDF 请完整阅读且不修改原件。'+(voice==='中文配音'?'配音用 openmontage_voice 批量生成，限额用尽时不要等待重试。':'无需合成语音。')+'如选用 HyperFrames，使用 openmontage_render 并检查抽帧；其他引擎导出后用 openmontage_review。保留创意、事实核对与成片审查。若没有主题或素材请先询问。'
      if(props.append(text)){show(false);setNote('')}else setNote('输入框暂不可写，或已添加制作要求。')
    }
    function select(label,values,value,set){
      return h('label',{style:{display:'flex',flex:'1 1 112px',minWidth:0,flexDirection:'column',gap:5}},
        h('span',{style:{opacity:.7,fontSize:12}},label),
        h('select',{value,onChange:e=>set(e.target.value),style:{...control,display:'block',width:'100%',background:'var(--dsw-alias-bg-layer-1,Canvas)'}},
          ...values.map(item=>h('option',{key:item,value:item},item))))
    }
    return h('div',{style:{fontSize:13,width:'100%',margin:'2px 0 9px',boxSizing:'border-box'}},
      h('button',{type:'button',style:{...control,fontWeight:550,padding:'6px 10px',borderRadius:18},onClick:()=>{show(!open);setNote('')},'aria-expanded':open,title:'OpenMontage 视频制作 · 本地工作流'},mark(),'OpenMontage',h('span',{style:{fontWeight:400,opacity:.8}},'视频制作'),h('span',{style:{fontSize:11,opacity:.65}},open?'▴':'▾')),
      open?h('section',{'aria-label':'OpenMontage 制作选项',style:{border:'1px solid color-mix(in srgb,currentColor 12%,transparent)',padding:14,borderRadius:14,marginTop:8,background:'color-mix(in srgb,'+accent+' 4%,transparent)',maxHeight:'48vh',overflow:'auto'}},
        h('div',{style:{display:'flex',gap:10,flexWrap:'wrap'}},
          select('视觉风格',styles,style,s),select('时长（秒）',['30','60','90','120','180'],seconds,d),
          select('画面',['横屏 16:9','竖屏 9:16'],ratio,r),select('声音',['中文配音','无配音'],voice,v)),
        h('div',{style:{display:'flex',gap:10,alignItems:'center',marginTop:13,flexWrap:'wrap'}},
          h('span',{style:{flex:'1 1 200px',opacity:.75,lineHeight:1.5}},note||'添加要求后，输入主题或附上论文，再按发送。'),
          h('button',{type:'button',style:{...control,background:accent,color:'white',fontWeight:550,border:'none'},onClick:add},'添加到对话框'))):null)
  }
  return {inject:['slots','sessions','conversation'],apply(ctx){
    ctx.slots.inject('conversation.input.dock',()=>ctx.slots.register({
      name:'conversation.input.dock',id:'openmontage-studio',order:31,
      inject:sessionId=>({append:text=>{
        const b=ctx.sessions.binding(sessionId),actx=ctx.sessions.scope(sessionId)
        if(!b||!actx)return false
        const input=actx.get('conversation').input,editor=input.for(actx)
        const draft=editor.state.getSnapshot?.()?.draft
        if(typeof draft==='string' && draft.includes(text))return false
        const ok=input.requestDraftInitialization(b,{prompt:text,whenDraftExists:'append'})==='applied'
        if(ok)requestAnimationFrame(()=>editor.focus())
        return ok
      }})
    },Studio))
  }}
}})
