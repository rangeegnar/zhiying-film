'use strict'
const fs=require('node:fs')
const path=require('node:path')

function linuxPath(value){
  if(!/^[a-z]:\\[^\\]/i.test(value))throw Error('请选择本地磁盘目录')
  return '/mnt/'+value[0].toLowerCase()+value.slice(2).replaceAll('\\','/')
}
function configured(product,qa,packaged){
  const config=path.join(product,'film-library.txt')
  const raw=qa?process.env.FILM_TEST_LIBRARY:
    fs.existsSync(config)?fs.readFileSync(config,'utf8').replace(/^\uFEFF/,'').trimEnd():''
  if(!raw){
    if(!qa&&packaged)throw Error('未找到项目位置，请从安装程序选择资料目录')
    return ''
  }
  if(!path.isAbsolute(raw)||/[\0\r\n]/.test(raw)||path.resolve(raw)===path.parse(raw).root)throw Error('项目位置无效')
  const marker=path.join(raw,'.dsh-film-library')
  try{
    if(fs.lstatSync(raw).isSymbolicLink()||!fs.lstatSync(marker).isFile()||
        fs.readFileSync(marker,'utf8').replace(/^\uFEFF/,'').trim()!=='DSH Film projects v1')throw Error()
  }catch{throw Error('无法访问项目资料目录：'+raw+'。请检查磁盘和目录，或重新运行安装程序。')}
  return raw
}
// The legacy offline installer ships Electron resources + Linux archives.
// Source checkouts and the online installer use stock Electron, even if a
// shortcut doesn't pass any flags. Missing native files are never a WSL opt-in.
function useNative(platform,packaged,args){
  const native=args.includes('--film-native'),wsl=args.includes('--film-wsl')
  if(native&&wsl)throw Error('请选择一种运行模式')
  return native||(platform==='win32'&&!packaged&&!wsl)
}
function host(product,library,qa){
  const win=process.platform==='win32'
  const args=['-I','-B','-u','host/start.py']
  if(qa)args.push('--test')
  if(library)args.push('--library',win?linuxPath(library):library)
  if(win)return [path.join(process.env.SystemRoot,'System32','wsl.exe'),
    ['-d','Ubuntu','--cd',linuxPath(product),'--exec','/usr/bin/python3',...args]]
  if(process.platform==='darwin'){
    const mac=require('./mac-host.cjs')
    return mac.launch(product,library,qa)
  }
  return ['/usr/bin/python3',args]
}
module.exports={host,configured,linuxPath,useNative}
