// DSH 0.4 Web has no per-button disable slot. Bind to one live composer via its overlay
// seat; never toggle DSH's own disabled flags (uploads, permissions, pending requests).
window.__ModuleLoader__.load({id:'dsh-film-guard',factory:require=>{
  const R=require('react'),isFilm=s=>/^\/film(?:\s|$)/u.test(s.draft)
  function protect(card,shell){
    const locks=new Map()
    const buttons=()=>{
      const set=new Set()
      // Anchor at the file picker's toolbar, away from upload chips (also aria-busy).
      const tools=card.querySelector('input[type="file"][multiple]')?.parentElement
      const trailing=tools?.nextElementSibling
      if(!trailing)return set
      for(const b of trailing.querySelectorAll('button[aria-busy]')){
        if(b.closest('[data-composer-card]')!==card)continue
        if(b.matches('[aria-haspopup="menu"]')&&b.style.getPropertyValue('--dsh-model-anchor'))set.add(b)
        // Only the send arrow, never Stop, upload, permission or interrupt.
        if(!b.hasAttribute('aria-haspopup')&&b.querySelector(':scope > svg > path')&&
            b===b.parentElement.lastElementChild)set.add(b)
      }
      return set
    }
    function lock(b){
      if(locks.has(b))return
      const wasInert=b.inert,aria=b.getAttribute('aria-disabled')
      const oldOpacity=b.style.opacity,oldFilter=b.style.filter
      if(b.getAttribute('aria-expanded')==='true'&&b.hasAttribute('aria-haspopup'))b.click()
      b.inert=true
      b.setAttribute('aria-disabled','true')
      b.style.filter='grayscale(1)'
      b.style.opacity='0.4'
      locks.set(b,()=>{
        if(!wasInert)b.inert=false
        if(b.getAttribute('aria-disabled')==='true'){
          if(aria===null)b.removeAttribute('aria-disabled')
          else b.setAttribute('aria-disabled',aria)
        }
        if(b.style.opacity==='0.4')b.style.opacity=oldOpacity
        if(b.style.filter==='grayscale(1)')b.style.filter=oldFilter
      })
    }
    function sync(){
      const now=buttons()
      for(const [b,undo] of locks)if(!now.has(b)){undo();locks.delete(b)}
      for(const b of now)lock(b)
    }
    function block(e){
      if(!locks.has(e.target.closest?.('button')))return
      e.preventDefault();e.stopImmediatePropagation()
    }
    function enter(e){
      if(e.key!=='Enter'||e.keyCode===229||e.isComposing||e.shiftKey&&!e.ctrlKey&&!e.metaKey)return
      const state=shell.state.getSnapshot()
      if(!isFilm(state)||!e.target.closest?.('[contenteditable="true"]'))return
      // Skip the Enter-to-send keymap, but let the real editor receive the browser's
      // normal beforeinput / insertParagraph transaction, selection and undo history.
      e.stopPropagation()
      if(e.repeat||e.altKey||e.ctrlKey||e.metaKey||!['plain','claimed'].includes(state.phase)){
        e.preventDefault();return
      }
      if(state.draft.includes('@')&&shell.arbitrate?.('enter',false)!=='pass')e.preventDefault()
    }
    const on={click:block,keydown:enter}
    for(const [k,fn] of Object.entries(on))card.addEventListener(k,fn,true)
    const watcher=new MutationObserver(sync)
    watcher.observe(card,{subtree:true,childList:true,attributes:true,attributeFilter:['aria-busy','aria-haspopup']})
    sync()
    return ()=>{
      watcher.disconnect()
      for(const [k,fn] of Object.entries(on))card.removeEventListener(k,fn,true)
      for(const restore of locks.values())restore()
      locks.clear()
    }
  }
  function Guard({sid,get}){
    const anchor=R.useRef(null),shell=get()
    R.useLayoutEffect(()=>{
      const card=anchor.current?.closest('[data-composer-card]')
      if(!shell||!card||card.getAttribute('data-composer-session')!==String(sid))return
      let release
      function sync(){
        if(isFilm(shell.state.getSnapshot())){
          if(!release)release=protect(card,shell)
        }else if(release){release();release=null}
      }
      const off=shell.state.subscribe(sync)
      sync()
      return ()=>{off();release?.()}
    },[sid,shell])
    return R.createElement('span',{ref:anchor,hidden:true,'aria-hidden':true})
  }
  return {inject:['sessions','conversation','slots'],apply(ctx){
    const slot='conversation.input.overlay'
    ctx.effect(()=>ctx.slots.inject(slot,()=>ctx.slots.register({name:slot,id:'film-composer-guard',order:37,
      inject:sid=>({sid,get:()=>{const scope=ctx.sessions.scope(sid);return scope?.get('conversation')?.input.for(scope)}})},Guard)),'film: per-composer controls')
  }}
}})
