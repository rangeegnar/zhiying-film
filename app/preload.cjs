'use strict'
const {contextBridge,ipcRenderer}=require('electron')
// The local waiting page can receive display text only. It has no desktop API.
if(process.isMainFrame && location.protocol==='file:' && location.pathname.endsWith('/startup.html')){
  ipcRenderer.on('film:startup-stage',(_event,text)=>{
    document.querySelector('[role=status]').textContent=text
  })
}
if(process.isMainFrame && location.protocol==='dsh-app:' && location.hostname==='app'){
  contextBridge.executeInMainWorld({func:()=>{globalThis.__DSH_BOOT_READY__=Promise.withResolvers()}})
  contextBridge.exposeInMainWorld('dshDesktopBoot',{
    filmRoot:ipcRenderer.sendSync('film:root'),
    ready:()=>ipcRenderer.invoke('zy:ready'),
    failed:message=>ipcRenderer.invoke('zy:failed',String(message).slice(0,240))
  })
}
