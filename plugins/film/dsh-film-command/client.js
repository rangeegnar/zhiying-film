// Observe DSH's SessionInput, including its transient submit phases. No editor DOM listeners.
window.__ModuleLoader__.load({id:'dsh-film-command',factory:require=>{
  const React=require('react'),kind='montage-video'
  const matches=s=>/^\/film(?:\s|$)/u.test(s.draft)
  function Observer({sid,get,right}){
    const shell=get()
    React.useEffect(()=>{
      if(!shell)return
      let editing=false,submitting=false,collapsed=false,timer,owned
      const current=()=>right.mounted.getSnapshot()===sid
      function reveal(tries=0){
        if(!editing)return
        try{
          if(!current())throw Error()
          collapsed=!right.isExpanded()
          right.openTab(kind,{revealIfOpened:true})
          const tab=right.active()
          owned=tab?.kind===kind?tab.id:undefined
        }catch{if(tries<6)timer=setTimeout(()=>reveal(tries+1),90)}
      }
      function observe(){
        const s=shell.state.getSnapshot()
        if(matches(s)){
          if(!editing){
            editing=true
            reveal()
          }
          submitting=['submitting','adjudicating','sending'].includes(s.phase)
        }else if(editing){
          editing=false;clearTimeout(timer)
          const sent=submitting||['submitting','adjudicating','sending'].includes(s.phase)
          submitting=false
          // Clearing a successful transaction is not a user edit. Only dismiss our tab.
          if(!sent&&current()){
            const tab=right.active()
            if(tab?.kind===kind&&(!owned||tab.id===owned)){
              if(collapsed && right.isExpanded())right.hide(tab.id)
              right.close(tab.id)
            }
          }
          owned=undefined
        }
      }
      const stop=shell.state.subscribe(observe)
      observe()
      return ()=>{clearTimeout(timer);stop()}
    },[sid,shell,right])
    return null
  }
  return {inject:['sessions','conversation','slots','sidebarRight'],apply(ctx){
    const seat='conversation.input.dock'
    ctx.effect(()=>ctx.slots.inject(seat,()=>ctx.slots.register({name:seat,id:'film-draft-listener',order:31,
      inject:sid=>({sid,right:ctx.sidebarRight,get:()=>{const scope=ctx.sessions.scope(sid);return scope?.get('conversation')?.input.for(scope)}})},Observer)),'film: native draft lifecycle')
  }}
}})
