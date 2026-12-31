// This probe runs in the same restricted process as DSH, not the broker.
import {openSync,closeSync,unlinkSync} from 'node:fs'
import {join} from 'node:path'
import {randomUUID} from 'node:crypto'
import {pathToFileURL} from 'node:url'
import {spawnSync} from 'node:child_process'
const env=process.env
const root=env.FILM_ENGINE_ROOT
const probe=folder=>{
  const p=join(root,folder,'.film-probe-'+randomUUID())
  try { closeSync(openSync(p,'wx')); unlinkSync(p); return true }
  catch(e){ if(folder==='projects'||!['EROFS','EACCES','EPERM'].includes(e.code))throw e;return false }
}
if(!probe('projects'))throw Error('Native project grant failed')
if(probe('film-library'))throw Error('Native archive isolation failed')
if(env.FILM_NATIVE_SMOKE){
  const runner=join(env.FILM_PLUGINS,'dsh-openmontage','workflow.py')
  const result=spawnSync(env.FILM_PYTHON,['-IB','-X','utf8',runner,'prepare'],
    {encoding:'utf8',input:'{"project":"film-000000000001"}',windowsHide:true,timeout:120000})
  if(result.error||result.status)throw Error('Engine startup: '+String(result.error||result.stderr||result.stdout).slice(-450))
  const details=JSON.parse(result.stdout)
  if(!details.stages?.length||!details.styles?.length||!Object.values(details.available).every(Boolean)
      || details.project!=='projects/film-000000000001'||!details.created)
    throw Error('Engine checks: '+JSON.stringify(details.error||details.available))
  console.log('[film-native] PASS confined preparation, archive denial and engine inventory')
  const check=spawnSync(env.FILM_PYTHON,['-IB','-X','utf8',join(env.FILM_HOST_DIR,'native_check.py')],
    {encoding:'utf8',windowsHide:true,timeout:320000})
  if(check.error||check.status)throw Error('Media smoke: '+String(check.error||check.stderr).slice(-500))
  console.log('[film-native] PASS native FFmpeg, review, archive and video write denial')
  if(env.FILM_BROWSER_PROBE)console.log('[film-native] PASS sandboxed browser snapshot and blank MP4 encode')
  else console.log('[film-native] SKIP browser: use FILM_BROWSER_PROBE=1 or a desktop session')
}
process.argv.splice(1,1)
const {runCli}=await import(pathToFileURL(process.argv[1]))
await runCli()
