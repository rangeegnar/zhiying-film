import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import vm from 'node:vm'

const code=readFileSync(new URL('../plugins/film/dsh-film-studio/client.js',import.meta.url),'utf8')

// Render the actual parameter panel. A forced catalog refresh immediately
// disables the submit button, even if DSH still has the previous groups.
function panel(status='ready',failures=[]){
  const calls=[]
  const settings={status:'ready',view:{namespaces:[]},error:null}
  const selection={status,current:{provider:'demo',model:'atlas'},groups:[{id:'demo',models:[{id:'atlas',name:'Atlas'}]}]}
  const directory={store:{getSnapshot:()=>selection}}
  const mirror={getSnapshot:()=>settings,ensure:async options=>{calls.push(options?.refresh?'reload settings':'ensure')}}
  const registry={
    catalogState:{getSnapshot:()=>({status:selection.status,value:{failures}})},
    readCatalog:async()=>{calls.push('read')},
    refreshCatalog:async()=>{calls.push('reload catalog');selection.status='loading'}
  }
  let mount,Options
  const react={
    createElement:(type,props,...children)=>({type,props,children}),
    useCallback:fn=>fn,useState:value=>[value,()=>{}],
    useEffect:fn=>{mount=fn},useSyncExternalStore:(_,get)=>get()
  }
  const window={__ModuleLoader__:{load:({factory})=>{Options=factory(()=>react)(mirror,registry)}}}
  const hook="  return {inject:['slots'"
  vm.runInNewContext(code.replace(hook,'  return (m,r)=>{mirror=m;registry=r;return Options}\n'+hook),{window})
  const draft={phase:'plain',draft:'/film Example'}
  function render(){
    const tree=Options({directory,draft})
    const nodes=[]
    function visit(el){if(el?.children){nodes.push(el);el.children.forEach(visit)}}
    visit(tree)
    return {
      disabled:nodes.find(el=>el.children.includes('提交制作')).props.disabled,
      refresh:nodes.find(el=>el.props?.['aria-label']==='从设置刷新模型').props.onClick
    }
  }
  render()
  return {mount,selection,settings,calls,render}
}

test('opening /film reuses live DSH settings and catalog; manual refresh still reloads both',()=>{
  const p=panel()
  p.mount()
  assert.equal(p.render().disabled,false)
  assert.deepEqual(p.calls,['ensure','read'])
  p.render().refresh()
  assert.deepEqual(p.calls.slice(2),['reload settings','reload catalog'])
  assert.equal(p.render().disabled,true)
})

test('opening /film joins a pending load and keeps invalid or removed models blocked',()=>{
  const p=panel('loading')
  p.mount()
  assert.deepEqual(p.calls,['ensure','read'])
  assert.equal(p.render().disabled,true)
  p.selection.status='ready'
  assert.equal(p.render().disabled,false)
  p.selection.groups=[]
  assert.equal(p.render().disabled,true)
})

test('opening /film retries failed settings and failed or partial catalogs',()=>{
  for(const p of [panel('error'),panel('ready',[{provider:'demo'}])]){
    p.settings.error='offline'
    p.mount()
    assert.deepEqual(p.calls,['reload settings','reload catalog'])
    assert.equal(p.render().disabled,true)
  }
})
