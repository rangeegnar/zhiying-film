import test from 'node:test'
import assert from 'node:assert/strict'
import openWorkspace from '../app/startup.cjs'

function fixture() {
  const page = Promise.withResolvers()
  const events = []
  const win = {
    loadFile: () => page.promise,
    isDestroyed: () => false,
    show: () => events.push('visible'),
    webContents: {send: (channel, text) => events.push([channel, text])},
  }
  return {win, page, events, options: {log() {}, launchTime: performance.now()}}
}

test('local startup status appears without waiting for authentication, even when the first phase arrives early', async () => {
  const {win, page, events, options} = fixture()
  const host = Promise.withResolvers()
  let phase
  const opening = openWorkspace(win, report => {
    phase = report
    phase('plugins')
    return host.promise
  }, options)
  assert.deepEqual(events, [])
  page.resolve()
  await new Promise(setImmediate)
  phase('host')
  assert.deepEqual(events, [['film:startup-stage', 'plugins'], 'visible', ['film:startup-stage', 'host']])
  host.resolve({injections: []})
  assert.deepEqual((await opening).boot, {injections: []})
  phase('late')
  assert.equal(events.length, 3)
})

test('closing while loading never reopens the window', async () => {
  const {win, page, events, options} = fixture()
  win.isDestroyed = () => true
  page.resolve()
  await openWorkspace(win, async () => ({}), options)
  assert.deepEqual(events, [])
})

test('a late page load cannot cover an authentication failure', async () => {
  const {win, page, events, options} = fixture()
  await assert.rejects(openWorkspace(win, async () => { throw Error('boot failed') }, options), /boot failed/)
  page.resolve()
  await new Promise(setImmediate)
  assert.deepEqual(events, [])
})

test('QA remains hidden and refuses a startup page with the desktop bridge', async () => {
  const {win, page, events, options} = fixture()
  win.webContents.executeJavaScript = async () => false
  page.resolve()
  await assert.rejects(openWorkspace(win, async () => ({}), {...options, qa:true}), /desktop access/)
  assert.deepEqual(events, [])
})
