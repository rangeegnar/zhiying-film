'use strict'
// Desktop-local switches. No profile edits, renderer IPC or model access.
const fs = require('node:fs')
const path = require('node:path')
const names = { theme: '华东师大主题', intro: '花狮开场动画' }

function preferences(store, qa = false, args = []) {
  const file = path.join(store, 'appearance.json')
  const data = !qa && fs.existsSync(file) ? JSON.parse(fs.readFileSync(file, 'utf8')) : {}
  const current = {}
  for (const key of Object.keys(names)) {
    current[key] = data[key] !== false && !args.includes('--without-' + key)
  }
  const flags = Object.keys(names).filter(k => !current[k]).map(k => '--without-' + k)
  function update(changes) {
    const next = { ...current }
    for (const key of Object.keys(names)) {
      if (typeof changes[key] === 'boolean') next[key] = changes[key]
    }
    if (!qa) {
      const tmp = file + '.' + process.pid + '.tmp'
      fs.writeFileSync(tmp, JSON.stringify(next) + '\n', { flag: 'wx', mode: 0o600 })
      fs.renameSync(tmp, file)
    }
    Object.assign(current, next)
  }
  function menu() {
    return [
      { label: '外观插件 · 重启后生效', enabled: false },
      ...Object.entries(names).map(([key, label]) => ({
        label, type: 'checkbox', checked: current[key],
        click: item => update({ [key]: item.checked })
      })),
      { type: 'separator' },
      { label: '恢复 DSH 原生外观', click: () => update({ theme: false, intro: false }) },
      { label: '启用全部', click: () => update({ theme: true, intro: true }) }
    ]
  }
  return { flags, menu }
}
module.exports = { preferences }
