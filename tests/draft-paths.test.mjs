import {test} from 'node:test'
import assert from 'node:assert/strict'
import {draftPaths} from '../plugins/dsh-openmontage/draft-paths.js'

const convert=path=>draftPaths({shots:[{layers:[{path}]}]}).shots[0].layers[0].path

test('draft paths preserve absolute artwork, labels, references and unrelated fields',()=>{
  const shape='M0,0 L180 80 0 160 C1 2 3 4 5 6 Z'
  const args={project:'test',symbols:{a:shape},shots:[{id:'s',layers:[
    {use:'a'},{label:'A'},{path:shape,move:[1,2,3,4]}
  ]}]}
  assert.deepEqual(draftPaths(args),args)
  assert.equal(convert(shape.padEnd(4096)),shape.padEnd(4096))
})

test('paper-only shots need no layers and paper annotations keep their original coordinates',()=>{
  const paper={id:'fig',background:'#000000',figure:'f1-0123456789abcdef-01',
    figureBox:[1,2,400,300],figureCrop:[10,20,160,120]}
  const label={label:'A',color:'#111111',move:[1,2,1,2]}
  const args={shots:[paper,{...paper,id:'overlay',layers:[label]},
    {id:'art',layers:[{path:'M0 0L5 0 5 2Z'}]}]}
  assert.deepEqual(draftPaths(args),args)
  assert.throws(()=>draftPaths({shots:[{id:'missing'}]}),/图层/)
  assert.throws(()=>draftPaths({shots:[{...paper,layers:null}]}),/图层/)
  assert.throws(()=>draftPaths({shots:[{...paper,layers:Array(33).fill(label)}]}),/图层/)
  assert.throws(()=>draftPaths({shots:[{...paper,layers:[{path:'<script/>'}]}]}),/shots\[0\]/)
})

test('draft paths reject markup, malformed numbers, invalid arc flags and oversized input',()=>{
  for(const path of ['<svg/>','M0 0 L1 2 z;','M0 0L2,3++4 5Z','M0 0h4,,5v2z',
     'M0 0H2V3A4 4 0 0 1 3 2 5 5 0 2 0 6 2Z','M0 0h8193v2z',
     'M0 0L2 0 0 2Z'.padEnd(4097),null]){
    assert.throws(()=>convert(path),/shots\[0\]\.layers\[0\]\.path/)
    assert.throws(()=>draftPaths({symbols:{key:path},shots:[]}),/symbols\[0\]/)
  }
  assert.throws(()=>draftPaths({symbols:Object.fromEntries(Array.from({length:65},(_,i)=>[i,'M0 0L1 2 3 4Z'])),shots:[]}),/64/)
})

test('without an absolute engine root only the legacy path subset works',()=>{
  const saved=process.env.FILM_ENGINE_ROOT
  try{
    process.env.FILM_ENGINE_ROOT='.'
    assert.throws(()=>convert('M0 0h5v2z'),/M\/L\/C\/Z/)
    assert.equal(convert('M0 0L5 0 5 2Z'),'M0 0L5 0 5 2Z')
  }finally{
    if(saved===undefined)delete process.env.FILM_ENGINE_ROOT
    else process.env.FILM_ENGINE_ROOT=saved
  }
})

test('native builds never use a writable studio as the composer root',()=>{
  const keys=['FILM_NATIVE','FILM_MONTAGE','FILM_ENGINE_ROOT']
  const before=Object.fromEntries(keys.map(k=>[k,process.env[k]]))
  try{
    process.env.FILM_NATIVE='1'
    delete process.env.FILM_MONTAGE
    assert.throws(()=>convert('M0 0h5v2z'),/M\/L\/C\/Z/)
    process.env.FILM_MONTAGE='relative'
    assert.throws(()=>convert('M0 0h5v2z'),/M\/L\/C\/Z/)
    if(process.env.FILM_TEST_ROOT){
      process.env.FILM_MONTAGE=process.env.FILM_TEST_ROOT
      process.env.FILM_ENGINE_ROOT='.'
      assert.equal(convert('M0 0h5v2z'),'M 0 0 L 5 0 L 5 2 Z')
    }
  }finally{
    for(const key of keys)
      if(before[key]===undefined)delete process.env[key]
      else process.env[key]=before[key]
  }
})

if(process.env.FILM_TEST_ROOT)test('composer normalizes relative lines, curves and arcs without changing caller input',()=>{
  const source={symbols:{icon:'M0 0Q3 6 9 0Z'},shots:[{layers:[
    {path:'M1 2h7v9l-7 0z'}, {use:'icon'}, {path:'M0 0a10 10 0 0 1 20 0z'}
  ]}]}
  const before=structuredClone(source)
  const result=draftPaths(source)
  assert.deepEqual(source,before)
  assert.equal(result.symbols.icon,'M 0 0 C 2 4 5 4 9 0 Z')
  const [line,ref,arc]=result.shots[0].layers
  assert.equal(line.path,'M 1 2 L 8 2 L 8 11 L 1 11 Z')
  assert.deepEqual(ref,{use:'icon'})
  assert.equal(arc.path,'M 0 0 C 0 -5.52285 4.47715 -10 10 -10 C 15.52285 -10 20 -5.52285 20 0 Z')
  for(const close of ['Z','z'])for(const tail of ['h-100v-100z','c-10 30 -30 20 -100 0z']){
    const start='M100 100h100v100'+close
    const path=start+tail
    const expected=convert(start+'M100 100'+tail)
    assert.equal(convert(path).replace('Z ','Z M 100 100 '),expected)
    assert.equal(draftPaths({symbols:{art:path},shots:[]}).symbols.art,convert(path))
  }
  assert.throws(()=>convert('M100 100h100v100z m-100 0h100v30z'),/M/)
  for(const path of ['M8190 0h3v2z','M0 0Q3 3 5Z','M0 0'+'h1v1'.repeat(320)+'z'])
    assert.throws(()=>convert(path),/shots\[0\]\.layers\[0\]\.path/)
})
