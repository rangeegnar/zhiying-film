window.__ModuleLoader__.load({
  id:'dsh-ecnu-design',
  factory(require) {
    const R=require('react'),h=R.createElement
    const art=/* ART */ null
    const css=/* SHEET */ null
    /* PALETTE */
    /* RIVER */
    const prefKey='ecnu-design.v1'
    const options={school:'校徽与校名',motto:'校训题字',river:'丽娃河插画',motion:'校园微动效',serif:'思源宋体',adapters:'插件视觉适配'}
    const read=()=>{
      let saved={}
      try{saved=JSON.parse(localStorage.getItem(prefKey)||'{}')||{}}catch{}
      return Object.fromEntries(Object.keys(options).map(k=>[k,saved[k]!==false]))
    }
    const tokens=p=>Object.keys(options).filter(k=>p[k]).join(' ')
    function Options(){
      const [value,setValue]=R.useState(read)
      const save=next=>{
        const p=Object.fromEntries(Object.keys(options).map(k=>[k,next[k]!==false]))
        document.body.dataset.ecnuDesign=tokens(p)
        try{localStorage.setItem(prefKey,JSON.stringify(p))}catch{}
        setValue(p)
      }
      return h('details',{className:'ec-options'},h('summary',null,'知映外观'),
        h('div',null,...Object.entries(options).map(([k,label])=>h('label',{key:k},
          h('input',{type:'checkbox',checked:value[k],onChange:e=>save({...value,[k]:e.target.checked})}),label))),
        h('button',{type:'button',onClick:()=>save({})},'恢复默认'))
    }
    function Frame({hero,children}){
      return h(R.Fragment,null,children,hero&&h('div',{className:'ec-mast'},
        h('span',{className:'ec-school'},h('img',{className:'ec-sun',alt:'华东师范大学',src:art['ecnu-red.svg'],draggable:false}),
          h('img',{className:'ec-moon',alt:'华东师范大学',src:art['ecnu-white.svg'],draggable:false})),
        h('span',{className:'ec-divider','aria-hidden':true}),
        h('img',{className:'ec-motto',alt:'求實創造　為人師表',src:art['motto.svg'],draggable:false})))
    }
    // RunningStatus owns the clock and the accessible live region. Keep its
    // original text nodes, including the inert copy used for the highlights.
    function runningCopy(body){
      if(typeof MutationObserver!=='function')return ()=>{}
      const rows=new Map()
      const label=value=>{
        if(value==='深度求索中')return '正在思考'
        const match=/^深度求索中[，,]\s*用时\s*([\d小时分秒\s]+?)[\s·.…]*$/u.exec(value)
        if(!match)return value
        const time=match[1].trim().replace(/\s+/g,'').replace(/(\d+)(小时|分|秒)/g,'$1 $2 ').trim()
        return '正在思考 · '+time
      }
      function attach(row){
        if(rows.has(row)||!row.isConnected)return
        const saved=new Map()
        function render(){
          for(const [node] of saved)if(!row.contains(node))saved.delete(node)
          for(const elem of row.querySelectorAll(':scope > [role=status], [class*="_runningText"] span')){
            const attr=elem.hasAttribute('data-shimmer-text')
            const node=attr?elem:elem.firstChild
            if(!node||(!attr&&node.nodeType!==3))continue
            const get=()=>attr?elem.getAttribute('data-shimmer-text'):node.data
            const set=v=>{if(attr)elem.setAttribute('data-shimmer-text',v);else node.data=v}
            const old=get(),now=label(old)
            if(now!==old){
              saved.set(node,()=>{if(get()===now)set(old)})
              set(now)
            }
          }
        }
        const ticks=new MutationObserver(render)
        ticks.observe(row,{subtree:true,childList:true,characterData:true,attributeFilter:['data-shimmer-text']})
        rows.set(row,()=>{ticks.disconnect();for(const restore of saved.values())restore()})
        render()
      }
      const root='[data-chat-running]'
      function scan(n){
        if(n.nodeType!==1)return
        if(n.matches(root))attach(n)
        else if(n.firstElementChild)for(const row of n.querySelectorAll(root))attach(row)
      }
      const discover=new MutationObserver(records=>{
        for(const [row,stop] of rows)if(!row.isConnected){stop();rows.delete(row)}
        for(const r of records)for(const n of r.addedNodes)scan(n)
      })
      discover.observe(body,{subtree:true,childList:true})
      scan(body)
      return ()=>{discover.disconnect();for(const stop of rows.values())stop();rows.clear()}
    }
    function mount(){
      const b=document.body
      const tag=document.createElement('style')
      tag.dataset.ecnuDesign='styles'
      tag.textContent=css
      document.head.appendChild(tag)
      b.dataset.ecnuDesign=tokens(read())
      const stop=runningCopy(b)
      return ()=>{stop();tag.remove();b.removeAttribute('data-ecnu-design')}
    }
    return {inject:['theme','slots'],apply(ctx){
      ctx.effect(()=>ctx.theme.overrideTokens('ecnu:paper',palette),'ECNU: theme')
      const seat=(name,options,component)=>ctx.slots.inject(name,()=>ctx.slots.register({name,...options},component))
      seat('sidebar.brand.name',{priority:-37},()=>h('b',{className:'ec-title'},'知映'))
      seat('sidebar.brand.mark',{priority:-37},({size=24})=>h('img',{src:art['mark.svg'],className:'ec-mark',width:size,height:size,alt:'',draggable:false}))
      seat('settings.general.item',{order:12,id:'ecnu-design-options'},Options)
      seat('conversation.hero.frame',{order:70,id:'ecnu-imprint'},Frame)
      seat('conversation.hero.brand.mark',{priority:-37},RiverPlate)
      ctx.effect(mount,'ECNU: decorative CSS and appearance preferences')
    }}
  }
})
