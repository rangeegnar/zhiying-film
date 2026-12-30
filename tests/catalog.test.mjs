import test from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync } from 'node:fs'
import * as api from '../plugins/film-v1.3/dsh-film-command/saved.js'
const {joinModels, resolveSpeech}=api
const audio={id:'studio-tts-v1',name:'Narration'}
const text={id:'atlas',name:'Atlas'}
const selection=[{id:'demo',name:'Example',models:[text,audio,{id:'x-embedding'}]}]
const provider={demo:{models:[text,audio,{id:'x-embedding'}]}}
const voice={provider:'demo',model:audio.id,voices:[{id:'abc',name:'演示'}]}

test('native DSH provider models alone are enough for text and TTS discovery',()=>{
  const {texts,speech}=joinModels(selection,provider,[])
  assert.deepEqual(texts.map(m=>m.model),['atlas'])
  assert.deepEqual(speech.map(m=>m.model),['studio-tts-v1'])
  assert.deepEqual(speech[0].voices,[])
  assert.equal(resolveSpeech(speech,'demo/studio-tts-v1/').valid,false)
  assert.equal(resolveSpeech(speech,'demo/studio-tts-v1/user').valid,true)
})
test('refresh uses settings names, excludes deleted IDs and detaches stale selections',()=>{
  const {texts,speech}=joinModels(selection,{demo:{models:[{...text,name:'新名字'}]}},[])
  assert.equal(texts[0].name,'新名字')
  assert.equal(speech.length,0)
  assert.equal(resolveSpeech(speech,'demo/studio-tts-v1/abc').valid,false)
  assert.equal(resolveSpeech(speech,'无配音').valid,true)
})
test('provider identity, manual voice overrides and nonstandard speech names',()=>{
  const groups=selection.concat({id:'other',models:[audio,{id:'opaque',name:'语音合成'}]})
  const {speech,texts}=joinModels(groups,provider,[voice,{...voice,provider:'gone'}])
  assert.equal(speech.length,3)
  assert.deepEqual(texts.map(x=>x.model),[text.id])
  assert.equal(resolveSpeech(speech,'demo/studio-tts-v1/abc').valid,true)
  assert.equal(resolveSpeech(speech,'demo/studio-tts-v1/removed').valid,false)
  assert.equal(resolveSpeech(speech,'other/studio-tts-v1/user').valid,true)
  assert.equal(resolveSpeech(speech,'studio-tts-v1/abc').valid,false)
})
test('inline browser helpers always match the host helpers',()=>{
  const source = sub=>readFileSync(new URL('../plugins/film-v1.3/'+sub,import.meta.url),'utf8')
  assert.ok(source('dsh-film-studio/client.js').includes(source('dsh-film-command/saved.js').replace(/^export /gm,'').trim()))
})
