import { readFile, writeFile, mkdir } from 'node:fs/promises'
import { fileURLToPath } from 'node:url'
import { resolve } from 'node:path'
process.chdir(fileURLToPath(new URL('.', import.meta.url)))
const text = name => readFile(name,'utf8')
async function embed(name, mime, path) {
  const src = await readFile('assets/' + path)
  return 'const ' + name + ' = "data:' + mime + ';base64,' + src.toString('base64') + '"'
}
const common = [
  await embed('ECNU_RED','image/svg+xml','ecnu-red.svg'),
  await embed('ECNU_MARK','image/svg+xml','ecnu-white.svg'),
  await embed('ROCKET_LION','image/gif','rocket-lion.gif'),
  await text('src/scene.js')
].join('\n')
await mkdir('lib',{recursive:true})
await writeFile('lib/client.js', '(() => {\n"use strict";\n'+common+'\n'+await text('src/host.js')+'\n})()\n')
const page = await text('src/preview.html')
await writeFile('preview.html', page.replace('/* MOTION_SOURCE */', () => common.replaceAll('</script','<\\/script')))
if (process.argv.includes('--patch')) {
  await writeFile('ecnu.local.yml','- insert:\n    - id: ecnu-intro\n      name: ' + JSON.stringify(resolve('lib/index.js')) + '\n')
}
