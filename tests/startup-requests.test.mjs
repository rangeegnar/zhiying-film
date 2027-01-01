import test from 'node:test'
import assert from 'node:assert/strict'
import startupRequests from '../app/startup-requests.cjs'

const host = 'http://127.0.0.1:1234'
const inventory = host + '/api/pluginInventory/list'
const session = host + '/api/session/list'
const post = {method:'POST'}

test('a gap while the frontend boots is not the end of session loading', async t => {
  t.mock.timers.enable({apis:['setTimeout']})
  const send = t.mock.fn(url => url)
  const fetch = startupRequests(send)
  await fetch(host + '/api/settings/describe', post)
  const scan = fetch(inventory, post)
  t.mock.timers.tick(400)
  await fetch(session, post)
  assert.equal(send.mock.callCount(), 2)
  t.mock.timers.tick(250)
  assert.equal(await scan, inventory)
})

test('cold session response and following settings have priority; inventory reads stay independent', async t => {
  t.mock.timers.enable({apis:['setTimeout']})
  const slow = Promise.withResolvers()
  const send = t.mock.fn((url, options) => url === session ? slow.promise : options.body)
  const fetch = startupRequests(send)
  const a = fetch(inventory, {...post, body:'a'})
  const pending = fetch(session, post)
  t.mock.timers.tick(600)
  assert.equal(send.mock.callCount(), 1)
  slow.resolve('session')
  assert.equal(await pending, 'session')
  t.mock.timers.tick(200)
  await fetch(host + '/api/settings/describe', post)
  t.mock.timers.tick(200)
  const b = fetch(inventory, {...post, body:'b'})
  assert.equal(send.mock.callCount(), 2)
  t.mock.timers.tick(50)
  assert.deepEqual(await Promise.all([a,b]), ['a','b'])
  assert.equal(send.mock.callCount(), 4)
  assert.equal(await fetch(inventory, {...post, body:'refresh'}), 'refresh')
})

test('even a stuck API cannot starve the first plugin scan', async t => {
  t.mock.timers.enable({apis:['setTimeout']})
  const slow = Promise.withResolvers()
  const fetch = startupRequests(url => url === session ? slow.promise : 'live')
  const pending = fetch(session, post)
  const scan = fetch(inventory, post)
  t.mock.timers.tick(2000)
  assert.equal(await scan, 'live')
  slow.resolve()
  await pending
  assert.equal(await fetch(inventory, post), 'live')
})

test('only an exact POST waits; cancellations never reach the Host', async t => {
  t.mock.timers.enable({apis:['setTimeout']})
  const send = t.mock.fn(url => url)
  const fetch = startupRequests(send)
  await fetch(host + '/plugins/film/client.js', {method:'GET'})
  t.mock.timers.tick(3000)
  const controller = new AbortController()
  const request = fetch(inventory, {...post, signal:controller.signal})
  await fetch(inventory, {method:'GET'})
  await fetch(inventory + '?details=1', post)
  await fetch(host + '/api/pluginInventory/change', post)
  controller.abort()
  t.mock.timers.tick(2000)
  await assert.rejects(request, {name:'AbortError'})
  assert.equal(send.mock.callCount(), 4)
})

test('opening plugins after the initial API burst incurs no wait, even on session error', async t => {
  t.mock.timers.enable({apis:['setTimeout']})
  const fetch = startupRequests(url => {
    if (url === session) throw Error('session unavailable')
    return 'live'
  })
  await assert.rejects(fetch(session, post), /unavailable/)
  t.mock.timers.tick(250)
  assert.equal(await fetch(inventory, post), 'live')
})
