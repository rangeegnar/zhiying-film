'use strict'
const {app,BrowserWindow,Menu,dialog,ipcMain,protocol,session,shell,net}=require('electron')
const fs=require('node:fs'),path=require('node:path'),{pathToFileURL}=require('node:url')
const {spawn}=require('node:child_process')
const readline=require('node:readline')
const launchTime=performance.now()
const qa=!app.isPackaged&&process.argv.includes('--verify-zhiying')
const docs=qa&&process.argv.includes('--update-readme')
const product=path.resolve(__dirname,'..')
const locations=require('./locations.cjs')
const native=locations.useNative(process.platform,app.isPackaged,process.argv)?require('./native.cjs').runtime(product,qa):null
const front=native?native.front:path.join(product,'build','frontend')
const baseURL='dsh-app://app/'
const name=app.getName()
let workspace,filmRoot,archiveDir
const {preferences}=require('./appearance.cjs')
let appearance
const store=docs?fs.mkdtempSync(path.join(app.getPath('temp'),'film-docs-')):
  native?native.store:path.join(app.getPath('appData'),qa?'ZhiYingFilm-QA-library017':'ZhiYingFilm')
app.setPath('userData',store)
app.setAppUserModelId('cn.zhiying.Film')
app.commandLine.appendSwitch('lang','zh-CN')
app.commandLine.appendSwitch('disable-background-networking')
protocol.registerSchemesAsPrivileged([{scheme:'dsh-app',privileges:{standard:true,secure:true,supportFetchAPI:true,corsEnabled:true,stream:true,codeCache:true}}])
let main,child,quitting=false,started=false,cookie='',endpoint='',boot,ending=false
fs.mkdirSync(store,{recursive:true})
const logfile=path.join(store,'startup.log')
if(fs.existsSync(logfile)&&fs.statSync(logfile).size>260000)fs.renameSync(logfile,logfile+'.old')
function log(s){
  s=String(s).replace(/(\?token=|dsh-auth-|bearer |api[_-]?key[=:]|cookie:).*/ig,'[private]').slice(0,260)
  fs.appendFileSync(logfile,new Date().toISOString()+' '+s+'\n')
  if(qa&&native&&/^(TEST (?:PASS|FAILED|METRIC)|ERROR |Host |Desktop|Start |\[film-|\[openmontage\])/.test(s)){
    const dir=path.join(product,'checks')
    fs.mkdirSync(dir,{recursive:true})
    fs.appendFileSync(path.join(dir,'native-ui.log'),s.split('\n')[0]+'\n')
  }
}
function fail(message){
  if(ending||quitting)return
  ending=true
  if(qa)process.exitCode=1
  log('ERROR '+message)
  if(!qa)dialog.showErrorBox('DeepSeek Harness · 未能启动',message+'\n运行日志：\n'+logfile)
  app.quit()
}
const stages={library:'正在核对项目资料并保留旧版工程',runtime:'首次启动 · 正在准备 DSH',engine:'首次启动 · 正在准备渲染环境',plugins:'正在装载 Film 1.3',montage:'正在准备 OpenMontage',host:'正在打开本地工作区'}
const delay=ms=>new Promise(r=>setTimeout(r,ms))
async function launchHost(report){
  if(docs&&((process.platform==='darwin'&&!native)||process.env.FILM_TEST_LIBRARY||appearance.flags.length))
    throw Error('README 截图需在 Windows 或 Linux 使用默认插件、空白测试工作区')
  workspace=native?native.workspace:locations.configured(product,qa,app.isPackaged)
  const [program,args,extra]=native?native.command:locations.host(product,workspace,qa)
  args.push(...appearance.flags)
  if(docs)args.push('--fresh-docs')
  return new Promise((resolve,reject)=>{
    child=spawn(program,args,{cwd:product,windowsHide:true,stdio:['pipe','pipe','pipe']})
    extra?.init(child)
    const timer=setTimeout(()=>reject(Error('工作区启动超时')),600000)
    child.on('error',reject)
    child.stdin.on('error',()=>{})
    child.on('exit',(code)=>{
      clearTimeout(timer);log('Host exited '+code);child=null
      if(quitting)app.quit()
      else fail('工作区未能保持运行。')
    })
    readline.createInterface({input:child.stderr}).on('line',s=>{
      if(!s.includes('\u0000')&&!/token|cookie|authorization|secret|https?:|[Kk][Ee][Yy]=/i.test(s))log('Host '+s)
    })
    readline.createInterface({input:child.stdout}).on('line',line=>{
      let data;try{data=JSON.parse(line)}catch{return}
      if(Object.hasOwn(stages,data.phase)){
        log(stages[data.phase])
        report?.(stages[data.phase])
      }
      if(data.module)log(data.module)
      if(Number.isInteger(data.port)&&data.port>1024&&data.port<65536&&data.launch){
        clearTimeout(timer)
        try{resolve(extra?extra.forward(data):data)}catch(error){reject(error)}
      }
    })
  })
}
async function connect(report){
  const info=await launchHost(report)
  if(native){
    archiveDir=native.archive
    if(fs.realpathSync.native(info.engineRoot)!==fs.realpathSync.native(native.root))throw Error('Invalid native workspace')
  }else if(process.platform!=='darwin'){
    if(!/^[A-Za-z0-9_.-]+$/.test(info.user)||info.user.startsWith('.'))throw Error('用户目录无效')
    const home=process.platform==='win32'?path.win32.join('\\\\wsl.localhost\\Ubuntu\\home',info.user):app.getPath('home')
    const state=path.join(home,'.local','share','zhiying-film',qa?'qa-library017':'user')
    workspace ||= path.join(state,'projects')
    archiveDir=path.join(state,'film-library')
  }
  if(!info.engineRoot||!path.isAbsolute(info.engineRoot))throw Error('未能定位制片引擎')
  filmRoot=info.engineRoot.replaceAll('\\','/')
  endpoint='http://127.0.0.1:'+info.port
  // The one-time owner URL and the HttpOnly session are confined to the main process.
  for(let i=0;i<35;i++){
    try{
      const r=await fetch(endpoint+'/?token='+encodeURIComponent(info.launch),{redirect:'manual',signal:AbortSignal.timeout(4000)})
      const raw=r.headers.getSetCookie().find(x=>x.startsWith('dsh-auth-')&&!/Max-Age=0\b/.test(x))
      await r.body?.cancel()
      if(!raw){log('session exchange HTTP '+r.status);break}
      cookie=raw.split(';',1)[0]
      break
    }catch(e){if(i===34)log(e.cause?.code||e.name);await delay(280)}
  }
  if(!cookie)throw Error('本地 DSH 会话初始化失败')
  const r=await fetch(endpoint+'/zhiying/desktop-boot',{redirect:'error',headers:{cookie,'x-zhiying-boot':'1'},signal:AbortSignal.timeout(18000)})
  if(!r.ok)throw Error('桌面插件握手失败：'+r.status)
  const injections=await r.json()
  if(!Array.isArray(injections))throw Error('工作区配置无效')
  log('DesktopBoot '+injections.length+' rows')
  return {injections,streamBaseUrl:endpoint+'/'}
}
function trusted(url){
  try{const u=new URL(url);return u.protocol==='dsh-app:'&&u.host==='app'&&!u.username&&!u.password}catch{return false}
}
async function route(req){
  const u=new URL(req.url)
  if(!trusted(req.url)||!cookie||u.pathname==='/zhiying/desktop-boot'||u.searchParams.has('token'))return new Response(null,{status:403})
  // Serve the unmodified, packaged desktop frontend, never an external web page.
  const local=u.pathname==='/'?'index.html':u.pathname.slice(1)
  if(/^(assets\/)?[a-zA-Z0-9._-]+$/.test(local)&&!local.startsWith('.')&&req.method==='GET'){
    const f=path.join(front,local)
    if(fs.existsSync(f)&&fs.statSync(f).isFile())return net.fetch(pathToFileURL(f).href)
  }
  if(u.pathname.startsWith('//'))return new Response(null,{status:400})
  const headers=new Headers(req.headers)
  for(const field of ['host','origin','connection','referer','sec-fetch-site','cookie','content-length','accept-encoding','transfer-encoding','authorization'])headers.delete(field)
  headers.set('cookie',cookie)
  headers.set('accept-encoding','identity')
  try{
    const r=await fetch(endpoint+u.pathname+u.search,{method:req.method,body:req.body||undefined,headers,redirect:'manual',duplex:'half',signal:req.signal})
    if(r.status>=300&&r.status<400&&r.status!==304){await r.body?.cancel();return new Response(null,{status:403})}
    const h=new Headers(r.headers)
    for(const field of ['set-cookie','connection','content-length','content-encoding','transfer-encoding','keep-alive'])h.delete(field)
    h.set('cache-control','no-store')
    if(r.status>=400&&qa)log('HTTP '+r.status+' '+u.pathname.slice(0,72))
    return new Response(r.body,{status:r.status,headers:h})
  }catch(e){if(!req.signal.aborted)log('request '+e.name);return new Response(null,{status:502})}
}
function owns(event){return main&&!main.isDestroyed()&&event.sender===main.webContents&&event.senderFrame===main.webContents.mainFrame&&trusted(event.senderFrame.url)}
function menu(){
  Menu.setApplicationMenu(Menu.buildFromTemplate([
    {label:name,submenu:[
      {label:'关于 DeepSeek Harness',click:()=>dialog.showMessageBox(main,{title:'关于 DeepSeek Harness',message:name,detail:'DeepSeek Harness 0.4.0-rc.1\nFilm 1.3  ·  OpenMontage\n本地集成版 '+app.getVersion()+'（非官方发行）',buttons:['好']})},
      {label:'打开项目资料目录',accelerator:'CmdOrCtrl+Alt+O',click:()=>workspace&&shell.openPath(workspace)},
      {label:'外观插件',accelerator:'CmdOrCtrl+Alt+P',click:()=>{
        const items=appearance.menu().map(item=>!item.click?item:{...item,click:entry=>{
          try{item.click(entry)}catch{dialog.showErrorBox('外观插件','无法保存设置，请检查用户目录写入权限。')}
        }})
        Menu.buildFromTemplate(items).popup({window:main})
      }},
      ...(native||process.platform!=='darwin'?[{label:'打开成片目录',accelerator:'Ctrl+Shift+O',click:()=>archiveDir&&shell.openPath(archiveDir)}]:[]),
      {label:'打开运行日志',click:()=>shell.showItemInFolder(logfile)},{type:'separator'},
      {label:'退出 DeepSeek Harness',accelerator:'Alt+F4',click:()=>main.close()}]},
    {label:'编辑',submenu:[{role:'undo',label:'撤销'},{role:'redo',label:'重做'},{type:'separator'},{role:'cut',label:'剪切'},{role:'copy',label:'复制'},{role:'paste',label:'粘贴'},{role:'selectAll',label:'全选'}]},
    {label:'视图',submenu:[{label:'重新加载',accelerator:'Ctrl+R',click:()=>{if(started)main.reload()}},{role:'resetZoom',label:'实际大小'},{role:'zoomIn',label:'放大'},{role:'zoomOut',label:'缩小'},{role:'togglefullscreen',label:'全屏'}]}
  ]))
}
async function run(){
  if(native&&qa)log('Desktop test starting')
  appearance=preferences(store,qa,process.argv)
  log('Start '+app.getVersion()+' / '+process.versions.electron+' / '+(native?'native':process.platform==='win32'?'wsl':'legacy'))
  const ses=session.fromPartition('persist:studio')
  ses.setPermissionRequestHandler((_web,perm,done)=>done(false))
  ses.setPermissionCheckHandler(()=>false)
  ses.on('will-download',(_event,item)=>item.setSaveDialogOptions({title:'保存文件'}))
  ses.protocol.handle('dsh-app',route)
  ses.webRequest.onBeforeSendHeaders({urls:['ws://*/*','wss://*/*']},(d,done)=>{
    const u=new URL(d.url)
    if(!main||main.isDestroyed()||d.webContentsId!==main.webContents.id||!cookie||u.protocol!=='ws:'||'http://'+u.host!==endpoint||!trusted(main.webContents.getURL())||
       (d.requestHeaders.Origin&&d.requestHeaders.Origin!=='dsh-app://app')){
       if(qa)log('blocked ws '+d.webContentsId+' '+d.requestHeaders.Origin)
       return done({cancel:true})
    }
    d.requestHeaders.Cookie=cookie
    d.requestHeaders.Origin=endpoint
    done({requestHeaders:d.requestHeaders})
  })
  ipcMain.on('film:root',event=>{event.returnValue=owns(event)?filmRoot:null})
  ipcMain.handle('zy:ready',e=>{if(!owns(e))throw Error('Not the desktop frame');return boot})
  ipcMain.handle('zy:failed',(e,reason)=>{if(owns(e)){log('boot failure '+reason);fail('工作区插件初始化失败。')}})
  menu()
  main=new BrowserWindow({show:false,title:name,icon:path.join(front,'icon-192.png'),width:1460,height:946,minWidth:960,minHeight:660,
    webPreferences:{session:ses,sandbox:true,nodeIntegration:false,contextIsolation:true,webSecurity:true,
      preload:path.join(__dirname,'preload.cjs'),spellcheck:false,backgroundThrottling:!qa}})
  // Hide the native bar, not the menu: keep its edit roles and app shortcuts.
  // Leave autoHide off so pressing Alt does not toggle the bar back on.
  const hideMenuBar=()=>main.setMenuBarVisibility(false)
  hideMenuBar()
  main.on('leave-full-screen',hideMenuBar)
  main.on('page-title-updated',e=>e.preventDefault())
  main.webContents.on('will-navigate',(event,target)=>{if(!trusted(target))event.preventDefault()})
  main.webContents.setWindowOpenHandler(({url})=>{
    try{
      const u=new URL(url)
      if(u.protocol==='https:'&&!u.username&&!u.password)dialog.showMessageBox(main,{message:'用默认浏览器打开外部链接？',detail:u.hostname,buttons:['取消','打开'],cancelId:0}).then(r=>{if(r.response===1)shell.openExternal(u.href)})
    }catch{}
    return {action:'deny'}
  })
  main.webContents.on('preload-error',(_e,_p,error)=>log('preload '+error.message))
  main.webContents.on('render-process-gone',()=>{if(!quitting)fail('工作区渲染进程已退出。')})
  if(qa)main.webContents.on('console-message',d=>{if(d.level==='error'||d.level==='warning')log(d.message)})
  main.on('close',e=>{
    if(!quitting&&!ending&&started&&!qa){
      const answer=dialog.showMessageBoxSync(main,{type:'question',message:'退出 DeepSeek Harness？',detail:'正在制作的任务会中断，已保存的文件会保留。',buttons:['取消','退出'],defaultId:0,cancelId:0})
      if(answer===0){e.preventDefault();return}
    }
    quitting=true
  })
  main.on('closed',()=>app.quit())
  let startupShot
  if(native){
    const open=require('./startup.cjs')
    const result=await open(main,connect,{qa,docs,log,launchTime})
    boot=result.boot
    startupShot=result.shot
  }else boot=await connect()
  if(quitting||ending||main.isDestroyed())return
  log('Desktop handshake ms='+Math.round(performance.now()-launchTime))
  await main.loadURL(baseURL)
  if(quitting||ending||main.isDestroyed())return
  if(!qa&&!native)main.show()
  started=true;log('Desktop document loaded ms='+Math.round(performance.now()-launchTime))
  if(qa)await require('../tools/verify.cjs')({main,app,delay,log,workspace,flags:appearance.flags,docs,startupShot,launchTime})
}
app.on('before-quit',event=>{
  if(child){event.preventDefault();if(!ending||!quitting){
    quitting=ending=true
    child.stdin.end();setTimeout(()=>{if(child)child.kill()},9500).unref()
  }}
})
app.on('window-all-closed',()=>app.quit())
if(!app.requestSingleInstanceLock())app.quit()
else{
  app.on('second-instance',()=>{
    if(qa||!main||main.isDestroyed())return
    if(!started&&!main.isVisible()&&!main.isMinimized())return
    if(main.isMinimized())main.restore()
    main.show()
    main.focus()
  })
  app.whenReady().then(run).catch(e=>{log(String(e.stack));fail('启动失败：'+e.message)})
}
