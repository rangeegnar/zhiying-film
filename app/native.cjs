'use strict'
const fs=require('node:fs'), path=require('node:path'), os=require('node:os')

function runtime(product,qa){
  const target=process.platform+'-'+process.arch
  if(!['darwin-arm64','darwin-x64','win32-x64','linux-x64'].includes(target))throw Error('Unsupported native desktop')
  const cache=path.join(product,'cache','native')
  const manifest=path.join(cache,target+'.json')
  if(!fs.existsSync(manifest))throw Error('请先运行 '+(process.platform==='win32'?'start.cmd':'start.sh')+' --setup 安装原生环境')
  const receipt=JSON.parse(fs.readFileSync(manifest,'utf8'))
  if(!receipt.base.startsWith(target+'-')||!/^[a-z0-9-]+$/.test(receipt.base))throw Error('Invalid native runtime')
  const base=path.join(cache,receipt.base)
  const bin=key=>{
    const p=path.resolve(base,receipt.paths[key])
    if(!p.startsWith(base+path.sep)||!fs.statSync(p).isFile())throw Error('Run --setup again')
    return p
  }
  const parent=process.platform==='win32'?process.env.LOCALAPPDATA:process.platform==='linux'?
    path.join(os.homedir(),'.local','share'):path.join(os.homedir(),'Library','Application Support')
  // Windows runner TEMP can contain an 8.3 alias. Resolve the existing parent
  // natively before appending any app-owned names, as Python Path.resolve does.
  if(!qa)fs.mkdirSync(parent,{recursive:true,mode:0o700})
  const state=qa?fs.realpathSync.native(fs.mkdtempSync(path.join(os.tmpdir(),'film-native-'))):
    path.join(fs.realpathSync.native(parent),'ZhiYingFilm','Native')
  for(const dir of [path.dirname(state),state,path.join(state,'Desktop')]){
    if(!fs.existsSync(dir))fs.mkdirSync(dir,{mode:0o700})
    if(fs.lstatSync(dir).isSymbolicLink()||fs.realpathSync.native(dir)!==dir)
      throw Error('Invalid native data directory')
  }
  const root=path.join(state,'studio')
  const args=['-I','-B','-X','utf8','-u',path.join(product,'host','native.py'),'--target',target,'--state',state]
  if(qa)args.push('--test')
  return {root,workspace:path.join(root,'projects'),archive:path.join(root,'film-library'),
    store:path.join(state,'Desktop'),front:path.dirname(bin('frontend')),command:[bin('python'),args]}
}
module.exports={runtime}
