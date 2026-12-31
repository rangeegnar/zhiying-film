import {readdir,readFile,realpath,lstat} from 'node:fs/promises'
import {join} from 'node:path'
import {createHash} from 'node:crypto'

// The native file API stays unchanged. Expose only the scoped inventory lists
// used by Film, with a session binding stamped by the host on project creation.
export async function inventory(root,dir,sid,source='projects'){
  if(!['projects','film-library'].includes(source)||typeof dir!=='string'||(source==='film-library'&&dir.includes('/')))throw Error('scope')
  if(!root||!sid||sid.length>200||!/^film-[a-f0-9]{12}(?:\/(?:artifacts|renders|assets\/audio))?$/.test(dir))throw Error('scope')
  const folder=join(root,source,dir)
  const marker=join(root,'projects',dir.split('/')[0],'.film-session')
  if(await realpath(folder)!==folder||!(await lstat(marker)).isFile()||await realpath(marker)!==marker)throw Error('path')
  const expected=createHash('sha256').update(sid).digest('hex')
  if((await lstat(marker)).size!==64||await readFile(marker,'utf8')!==expected)throw Error('session')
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
