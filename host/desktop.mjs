// Only the authenticated, private Desktop session may request the official boot rows.
export const name='zhiying-desktop'
import {registerLibrary} from './library.mjs'
export const inject=['webServer']
export function apply(ctx){
  registerLibrary(ctx)
  ctx.effect(()=>ctx.webServer.register({
    kind:'exact',path:'/zhiying/desktop-boot',auth:'required',
    handler(req,res,peer){
      if(!peer||res.destroyed)return
      if(req.method!=='GET'||req.headers['x-zhiying-boot']!=='1'){res.writeHead(403);res.end();return}
      const payload=ctx.webServer.collectIndexInjections(peer)
      res.writeHead(200,{'Content-Type':'application/json','Cache-Control':'no-store'})
      res.end(JSON.stringify(payload))
    }
  }),'zhiying: bootstrap')
  console.info('[zhiying] Desktop transport ready')
}
