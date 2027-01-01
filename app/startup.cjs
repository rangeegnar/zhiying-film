'use strict'
const path = require('node:path')

// Render the local shell while the Host starts. Neither side waits on the
// other, and only the caller may navigate to DSH after authentication.
module.exports = async function openWorkspace(win, connect, {qa, docs, log, launchTime}) {
  let loaded = false
  let finished = false
  let stage
  function report(text) {
    stage = text
    if (loaded && !finished && !win.isDestroyed()) win.webContents.send('film:startup-stage', text)
  }
  async function showStatus() {
    await win.loadFile(path.join(__dirname, 'startup.html'))
    if (finished || win.isDestroyed()) return
    loaded = true
    if (stage) report(stage)
    if (!qa) win.show()
    log('Desktop startup page ms=' + Math.round(performance.now() - launchTime))
    if (qa) {
      const isolated = await win.webContents.executeJavaScript(
        'location.protocol==="file:" && !window.dshDesktopBoot && !!document.querySelector("[role=status]")')
      if (!isolated) throw Error('Unexpected desktop access on startup page')
      log('TEST PASS isolated startup page')
    }
    if (docs) {
      await win.webContents.capturePage()
      await new Promise(resolve => setTimeout(resolve, 170))
      return (await win.webContents.capturePage()).resize({width:1120}).toPNG()
    }
  }
  try {
    const [boot, shot] = await Promise.all([connect(report), showStatus()])
    return {boot, shot}
  } finally {
    finished = true
  }
}
