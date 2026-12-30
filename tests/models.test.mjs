import { test } from 'node:test'
import assert from 'node:assert/strict'
import { validSpeech, forText, routeKey } from '../plugins/film-v1.3/dsh-film-command/saved.js'

const voice = { id: 'news', name: '新闻' }
const source = { provider: 'provider-a', model: 'narrator', voices: [voice] }

test('speech settings use provider + model as identity', () => {
  const second = { ...source, provider: 'provider-b' }
  assert.equal(validSpeech([source, second]), true)
  assert.equal(validSpeech([source, source]), false)
  assert.notEqual(routeKey(source.provider, source.model), routeKey(second.provider, second.model))
})

test('reject missing, duplicate, or malformed voice IDs', () => {
  for (const voices of [[], [voice, voice], [{...voice, id: ' bad'}], [{...voice, id: 'x\ny'}]]) {
    assert.equal(validSpeech([{ ...source, voices }]), false)
  }
  assert.equal(validSpeech([]), true)
})

test('text picker excludes speech routes and non-text models', () => {
  assert.equal(forText(source.provider, source.model, [source]), false)
  assert.equal(forText('provider-b', source.model, [source]), true)
  for (const id of ['ecnu-tts', 'ecnu-image', 'ecnu-embedding-small', 'ecnu-rerank']) {
    assert.equal(forText('chatecnu', id, []), false)
  }
  assert.equal(forText('chatecnu', 'ecnu-plus', []), true)
})
