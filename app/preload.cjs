'use strict'
const {contextBridge,ipcRenderer}=require('electron')
if(process.isMainFrame && location.protocol==='dsh-app:' && location.hostname==='app'){
  contextBridge.executeInMainWorld({func:()=>{globalThis.__DSH_BOOT_READY__=Promise.withResolvers()}})
  contextBridge.exposeInMainWorld('dshDesktopBoot',{
    filmRoot:ipcRenderer.sendSync('film:root'),
    ready:()=>ipcRenderer.invoke('zy:ready'),
    failed:message=>ipcRenderer.invoke('zy:failed',String(message).slice(0,240))
  })
}
