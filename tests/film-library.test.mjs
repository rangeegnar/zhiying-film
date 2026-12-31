import assert from 'node:assert/strict'
import test from 'node:test'
import {mkdtemp,mkdir,writeFile,rm,realpath} from 'node:fs/promises'
import {join} from 'node:path'
import {tmpdir} from 'node:os'
import {createHash} from 'node:crypto'
import {inventory} from '../host/library.mjs'
import locations from '../app/locations.cjs'

test('Film inventory respects the session for both editable and archived lists',async t=>{
  const root=await realpath(await mkdtemp(join(tmpdir(),'film-inventory-')))
  t.after(()=>rm(root,{recursive:true,force:true}))
  const id='film-a1a2a3a4a5a6',sid='session-1'
  const project=join(root,'projects',id),archive=join(root,'film-library',id)
  await mkdir(join(project,'artifacts'),{recursive:true})
  await mkdir(archive,{recursive:true})
  await writeFile(join(project,'.film-session'),createHash('sha256').update(sid).digest('hex'))
  await writeFile(join(archive,'cut-v1.mp4'),'fixture')
  assert.equal((await inventory(root,id+'/artifacts',sid)).entries.length,0)
  assert.deepEqual((await inventory(root,id,sid,'film-library')).entries,[{name:'cut-v1.mp4',type:'file'}])
  await assert.rejects(inventory(root,id,'wrong','film-library'),/session/)
  await assert.rejects(inventory(root,id+'/renders',sid,'film-library'),/scope/)
  await assert.rejects(inventory(root,id,sid,'..'),/scope/)
})

test('desktop keeps the project path distinct from the archived output mount',()=>{
  assert.equal(locations.linuxPath('E:\\Film Projects\\资料'),'/mnt/e/Film Projects/资料')
  assert.throws(()=>locations.linuxPath('relative'))
})

test('Windows source and online installs never fall back to WSL without an explicit request',()=>{
  assert.equal(locations.useNative('win32',false,[]),true)
  assert.equal(locations.useNative('win32',false,['--verify-zhiying']),true)
  assert.equal(locations.useNative('win32',false,['--film-native']),true)
  assert.equal(locations.useNative('win32',false,['--film-wsl']),false)
  assert.throws(()=>locations.useNative('win32',false,['--film-native','--film-wsl']))
  assert.equal(locations.useNative('win32',true,[]),false) // old offline package
  assert.equal(locations.useNative('linux',false,[]),false)
  assert.equal(locations.useNative('darwin',false,['--film-native']),true)
})
