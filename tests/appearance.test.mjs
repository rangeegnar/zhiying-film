import {test} from 'node:test'
import assert from 'node:assert/strict'
import {mkdtempSync,readFileSync,rmSync} from 'node:fs'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import appearance from '../app/appearance.cjs'

test('two appearance switches persist independently, including reset and QA isolation', t=>{
  const dir=mkdtempSync(join(tmpdir(),'film-appearance-'))
  t.after(()=>rmSync(dir,{recursive:true,force:true}))
  const open=()=>appearance.preferences(dir)
  const click=(label,checked)=>open().menu().find(item=>item.label===label).click({checked})
  assert.deepEqual(open().flags,[])
  click('华东师大主题',false)
  assert.deepEqual(open().flags,['--without-theme'])
  click('花狮开场动画',false)
  click('华东师大主题',true)
  assert.deepEqual(open().flags,['--without-intro'])
  click('恢复 DSH 原生外观')
  assert.deepEqual(open().flags,['--without-theme','--without-intro'])
  const qa=appearance.preferences(dir,true,['--without-intro'])
  assert.deepEqual(qa.flags,['--without-intro'])
  qa.menu().find(item=>item.label==='启用全部').click()
  assert.deepEqual(open().flags,['--without-theme','--without-intro'])
  click('启用全部')
  assert.deepEqual(open().flags,[])
  assert.deepEqual(JSON.parse(readFileSync(join(dir,'appearance.json'))),{theme:true,intro:true})
})
