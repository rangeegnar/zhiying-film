import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import vm from 'node:vm'
import {setImmediate as flush} from 'node:timers/promises'

const code=readFileSync(new URL('../plugins/film/dsh-film-studio/client.js',import.meta.url),'utf8')

// Render the actual panel. DSH keeps the previous settings view "ready"
// during a reload; ensure() is the public signal for its completion.
function panel(status='ready',failures=[]){
  const calls=[],pending={},cells=[]
  const model=id=>({id,name:id})
  const selection={status,current:{provider:'demo',model:'old'},groups:[{id:'demo',models:['old','new'].map(model)}]}
  const view=preferredText=>({namespaces:[{ns:'film-command-v13',value:{preferredText}}]})
  let settings={status:'ready',view:view('demo/old')}
  const prefer=value=>{settings={...settings,view:view(value)}}
  let listener,mount,Options,cursor,submits=0
  const draft={phase:'plain',draft:'/film Example'}
  const shell={state:{getSnapshot:()=>draft},submit:()=>{submits++}}
  const directory={store:{getSnapshot:()=>selection}}
  const mirror={getSnapshot:()=>settings,ensure:options=>{
    calls.push(options?.refresh?'reload settings':'ensure')
    return pending.settings?.promise??Promise.resolve()
  }}
  function catalog(status){selection.status=status;listener?.()}
  const registry={
    catalogState:{
      getSnapshot:()=>({status:selection.status,value:{failures}}),
      subscribe:fn=>{listener=fn;return ()=>{listener=null}}
    },
    readCatalog:()=>{calls.push('read');return pending.catalog?.promise??Promise.resolve()},
    refreshCatalog:()=>{calls.push('reload catalog');catalog('loading');return pending.catalog?.promise??Promise.resolve()}
  }
  const react={
    createElement:(type,props,...children)=>({type,props,children}),
    useCallback:fn=>fn,
    useState(value){
      const i=cursor++
      if(!(i in cells))cells[i]=value
      return [cells[i],next=>{cells[i]=typeof next==='function'?next(cells[i]):next}]
    },
    useEffect:fn=>{mount=fn},useSyncExternalStore:(_,get)=>get()
  }
  const window={__ModuleLoader__:{load:({factory})=>{Options=factory(()=>react)(mirror,registry)}}}
  const hook="  return {inject:['slots'"
  vm.runInNewContext(code.replace(hook,'  return (m,r)=>{mirror=m;registry=r;return Options}\n'+hook),{window})
  function render(){
    cursor=0
    const tree=Options({directory,draft,shell})
    const nodes=[]
    function visit(el){if(el?.children){nodes.push(el);el.children.forEach(visit)}}
    visit(tree)
    return {
      ...nodes.find(el=>el.children.includes('提交制作')).props,
      choice:nodes.find(el=>el.type?.name==='TextModel').props.value,
      refresh:nodes.find(el=>el.props?.['aria-label']==='从设置刷新模型').props.onClick
    }
  }
  render()
  return {mount,selection,settings,calls,render,catalog,prefer,pending,submits:()=>submits}
}

test('opening /film reuses live DSH settings and catalog; manual refresh still reloads both',async()=>{
  const p=panel()
  p.mount()
  await flush()
  assert.equal(p.render().disabled,false)
  assert.deepEqual(p.calls,['ensure','read'])
  p.pending.settings=Promise.withResolvers()
  p.render().refresh()
  assert.deepEqual(p.calls.slice(2),['reload settings','reload catalog'])
  p.catalog('ready')
  await flush()
  assert.equal(p.render().disabled,true)
  p.pending.settings.resolve()
  await flush()
  assert.equal(p.render().disabled,false)
})

test('opening /film joins a pending load and keeps invalid or removed models blocked',async()=>{
  const p=panel('loading')
  p.pending.catalog=Promise.withResolvers()
  p.mount()
  await flush()
  assert.deepEqual(p.calls,['ensure','read'])
  assert.equal(p.render().disabled,true)
  p.catalog('ready')
  await flush()
  assert.equal(p.render().disabled,true)
  p.pending.catalog.resolve()
  await flush()
  assert.equal(p.render().disabled,false)
  p.selection.groups=[]
  assert.equal(p.render().disabled,true)
})

test('opening /film retries failed settings and failed or partial catalogs',async()=>{
  for(const p of [panel('error'),panel('ready',[{provider:'demo'}])]){
    p.settings.error='offline'
    p.mount()
    assert.deepEqual(p.calls,['reload settings','reload catalog'])
    p.catalog('ready')
    await flush()
    assert.equal(p.render().disabled,true)
    p.settings.error=null
    p.render().refresh()
    p.catalog('ready')
    await flush()
    assert.equal(p.render().disabled,false)
  }
})

for(const scenario of ['open during reload','settings change','reconnect']){
  test(scenario+': catalog ready must not submit the retained settings view',async()=>{
    const p=panel()
    let old
    if(scenario!=='open during reload'){
      p.mount()
      await flush()
      old=p.render()
      assert.equal(old.disabled,false)
    }
    p.pending.settings=Promise.withResolvers()
    if(old){
      if(scenario==='reconnect')p.catalog('idle')
      p.catalog('loading')
      p.catalog('ready')
    }else p.mount()
    await flush()
    assert.equal(p.render().choice,'demo/old')
    assert.equal(p.render().disabled,true)
    await old?.onClick()
    await p.render().onClick()
    assert.equal(p.submits(),0)
    p.prefer('demo/new')
    p.pending.settings.resolve()
    await flush()
    assert.equal(p.render().choice,'demo/new')
    assert.equal(p.render().disabled,false)
    await old?.onClick()
    await p.render().onClick()
    assert.equal(p.submits(),1)
  })
}

test('an older completion cannot release a later refresh or a detached panel',async()=>{
  const p=panel()
  const first=p.pending.settings=Promise.withResolvers()
  const dispose=p.mount()
  p.pending.settings=Promise.withResolvers()
  p.render().refresh()
  p.catalog('ready')
  first.resolve()
  await flush()
  assert.equal(p.render().disabled,true)
  p.pending.settings.resolve()
  await flush()
  const ready=p.render()
  assert.equal(ready.disabled,false)
  dispose()
  await ready.onClick()
  assert.equal(p.submits(),0)
})

test('a settings-only change during a click requires confirmation of the new route',async()=>{
  const p=panel()
  p.mount()
  await flush()
  p.pending.settings=Promise.withResolvers()
  const click=p.render().onClick()
  await flush()
  assert.equal(p.submits(),0)
  p.prefer('demo/new')
  p.pending.settings.resolve()
  await click
  assert.equal(p.submits(),0)
  assert.equal(p.render().choice,'demo/new')
  await p.render().onClick()
  assert.equal(p.submits(),1)
})
