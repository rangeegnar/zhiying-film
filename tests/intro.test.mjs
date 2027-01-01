import test from 'node:test'
import assert from 'node:assert/strict'
import {readFileSync} from 'node:fs'
import {runInNewContext} from 'node:vm'

const source = readFileSync(new URL('../themes/intro/src/host.js', import.meta.url),'utf8')

// Mount the real overlay effect without a browser or bundled assets.
function mount(reduced = false) {
  const window = new EventTarget()
  const overlay = Object.assign(new EventTarget(), {style:{},shadowRoot:{},removeAttribute(){}})
  const effects = []
  let Intro, timeout, frame
  window.matchMedia = () => ({matches:reduced})
  window.__ModuleLoader__ = {load({factory}) {
    const react = {
      createElement(_,props) { props.ref.current = overlay },
      useRef: current => ({current}),
      useState: init => [init(),()=>{}],
      useLayoutEffect: effect => effects.push(effect)
    }
    factory(() => react).apply({slots:{
      inject: (_,cb) => cb(), register: (_,component) => { Intro = component }
    }})
  }}
  runInNewContext(source, {
    window, AbortController, performance, SHOW:2790, FADE:270, LIMIT:5400,
    createIntro: () => () => {},
    setTimeout(cb) { timeout = cb }, clearTimeout() { timeout = null },
    requestAnimationFrame(cb) { frame = cb }, cancelAnimationFrame() { frame = null }
  })
  Intro({useSessions: () => true})
  const cleanup = effects.map(fn => fn())
  const key = (name,isComposing=false) => window.dispatchEvent(
    Object.assign(new Event('keydown',{cancelable:true}), {key:name,isComposing}))
  return {key, overlay, unmount:()=>cleanup.forEach(fn=>fn?.()), active:()=>!!(frame && timeout)}
}

test('click and plain Escape dismiss only the current intro and release all listeners', () => {
  for (const action of ['click','Escape']) {
    const {overlay,key,active} = mount()
    assert.ok(key('Enter'))
    assert.ok(key('Escape',true))
    assert.ok(active())
    if (action === 'click') overlay.dispatchEvent(new Event('click'))
    else assert.equal(key('Escape'),false)
    assert.equal(overlay.style.display,'none')
    assert.equal(active(),false)
    assert.ok(key('Escape'))
  }
})

test('unmount and reduced motion leave keyboard events alone', () => {
  for (const reduced of [true,false]) {
    const intro = mount(reduced)
    assert.equal(intro.active(),!reduced)
    intro.unmount()
    assert.equal(intro.active(),false)
    assert.ok(intro.key('Escape'))
  }
})
