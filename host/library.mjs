import {readdir,readFile,realpath,lstat} from 'node:fs/promises'
import {join} from 'node:path'
import {createHash} from 'node:crypto'

// Only look for exports, never arbitrary assets. Return names, not contents or
// host paths. Playback still uses DSH's version-checked file API.
const namedExport=/^(?:render|cut)-v[1-9]\d{0,8}(?:-refined)?\.mp4$/i
const rendered=/^(?!draft[_.-]|tmp[_.-]|temp[_.-]|partial[_.-]|video-only\.)(?!.*[_.-](?:tmp|part|partial|temp|draft)\.mp4$)[\p{L}\p{N}_-][\p{L}\p{N}_. ()-]{0,160}\.mp4$/iu
async function exportsIn(path,folder,pattern){
  try{
    if(await realpath(path)!==path)return []
    const rows=[]
    for(const entry of await readdir(path,{withFileTypes:true})){
      if(!entry.isFile()||!pattern.test(entry.name))continue
      const file=join(path,entry.name)
      const st=await lstat(file).catch(()=>null)
      if(st?.isFile()&&st.size>100)rows.push({name:entry.name,folder,time:st.mtimeMs})
    }
    return rows
  }catch(e){if(e.code==='ENOENT')return [];throw e}
}
async function previews(root,project,id){
  const [vault,hyper,loose,renders]=await Promise.all([
    exportsIn(join(root,'film-library',id),'',/^(?:cut|rough)-v[1-9]\d*\.mp4$/),
    exportsIn(join(project,'hyperframes'),'hyperframes',namedExport),
    exportsIn(project,'',namedExport),
    exportsIn(join(project,'renders'),'renders',rendered)
  ])
  const latest=vault.reduce((t,f)=>Math.max(t,f.time),0)
  // Without an archive the existing legacy list already owns renders/.
  const entries=[...hyper,...loose,...(vault.length?renders:[])]
    .filter(f=>f.time>latest).sort((a,b)=>b.time-a.time).slice(0,4)
  return {entries}
}

// The native file API stays unchanged. Expose only the scoped inventory lists
// used by Film, with a session binding stamped by the host on project creation.
export async function inventory(root,dir,sid,source='projects'){
  if(!['projects','film-library','previews'].includes(source)||typeof dir!=='string'||(source!=='projects'&&dir.includes('/')))throw Error('scope')
  if(!root||!sid||sid.length>200||!/^film-[a-f0-9]{12}(?:\/(?:artifacts|renders|assets\/audio))?$/.test(dir))throw Error('scope')
  const folder=join(root,source==='previews'?'projects':source,dir)
  const marker=join(root,'projects',dir.split('/')[0],'.film-session')
  if(await realpath(folder)!==folder||!(await lstat(marker)).isFile()||await realpath(marker)!==marker)throw Error('path')
  const expected=createHash('sha256').update(sid).digest('hex')
  if((await lstat(marker)).size!==64||await readFile(marker,'utf8')!==expected)throw Error('session')
  if(source==='previews')return previews(root,folder,dir)
  const entries=(await readdir(folder,{withFileTypes:true})).filter(e=>e.isFile()||e.isDirectory())
    .map(e=>({name:e.name,type:e.isDirectory()?'directory':'file'}))
  return {entries}
}
export function registerLibrary(ctx){
  ctx.effect(()=>ctx.webServer.register({
    kind:'exact',path:'/zhiying/film-files',auth:'required',
    async handler(req,res,peer){
      if(!peer||req.method!=='GET'){res.writeHead(403);res.end();return}
      try{
        const q=new URL(req.url,'http://localhost').searchParams
        const result=await inventory(process.env.FILM_ENGINE_ROOT,q.get('dir'),q.get('session'),q.get('source')||'projects')
        res.writeHead(200,{'content-type':'application/json','cache-control':'no-store'})
        res.end(JSON.stringify(result))
      }catch{res.writeHead(404);res.end()}
    }
  }),'film: project inventory')
}
