// Same-origin authenticated font. No filesystem or model access in the renderer.
import {createReadStream,existsSync} from 'node:fs'
import {pipeline} from 'node:stream'
export const name = 'dsh-ecnu-design'
export const inject = ['webServer']
export function apply(ctx) {
  if(existsSync(new URL('./SourceHanSerifCN-VF.ttf',import.meta.url)))ctx.effect(()=>ctx.webServer.register({kind:'exact',path:'/ecnu-design/serif-v1.ttf',auth:'required',
    handler(req,res,peer){
      if(!peer||res.destroyed)return
      if(req.method!=='GET'){res.writeHead(405);res.end();return}
      res.writeHead(200,{'Content-Type':'font/ttf','Cache-Control':'private, max-age=86400','X-Content-Type-Options':'nosniff'})
      pipeline(createReadStream(new URL('./SourceHanSerifCN-VF.ttf',import.meta.url)),res,()=>{})
    }}),'ecnu-design: local serif')
  ctx.on('webserver/index-inject',table=>{
    table.push({kind:'style',text:'body:has(>#root:empty){background-color:#f7f6f2}body[data-ds-dark-theme]:has(>#root:empty){background-color:#1d1c1b}'})
  })
}
