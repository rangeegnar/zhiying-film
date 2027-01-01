const assert=require('node:assert/strict'),fs=require('fs'),path=require('path')
module.exports=async({main,app,log,delay,workspace,flags=[],docs=false})=>{
 const wc=main.webContents
 fs.mkdirSync(path.resolve(__dirname,'../checks'),{recursive:true})
 wc.setBackgroundThrottling(false)
 const step=(s)=>{log('TEST '+s);fs.appendFileSync(path.resolve(__dirname,'../checks/ui.log'),s+'\n')}
 const run=s=>wc.executeJavaScript(s,true)
 const erase=async(value=' ' )=>{
   await run('(()=>{const e=document.querySelector("[contenteditable=true]");e.focus();const r=document.createRange();r.selectNodeContents(e);const s=window.getSelection();s.removeAllRanges();s.addRange(r)})()')
   await wc.insertText(value);await delay(500)
 }
 const shots=new Map()
 const photo=async id=>{
   // A hidden Electron window may return its previous compositor frame first.
   await wc.capturePage()
   await delay(170)
   const image=await wc.capturePage()
   assert(!image.isEmpty())
   const data=image.resize({width:1120}).toPNG()
   fs.writeFileSync(path.resolve(__dirname,'../checks/'+id+'.png'),data)
   if(docs&&['intro','clean','film'].includes(id))shots.set(id,data)
 }
 const page=()=>run('document.body.innerText')
 const wait=async(f,t=12000)=>{let start=Date.now();while(!await f()){if(Date.now()-start>t)throw Error('Timeout: '+f.toString().slice(0,85));await delay(250)}}
 const click=async selector=>{const ok=await run('(()=>{let el=document.querySelector('+JSON.stringify(selector)+');if(!el)return false;el.click();return true})()');if(!ok)throw Error('not found '+selector);await delay(480)}
 const press=async text=>{const ok=await run('(()=>{const el=Array.from(document.querySelectorAll("button,[role=menuitem],[role=option],span")).filter(e=>e.innerText?.trim()==='+JSON.stringify(text)+'&&e.getBoundingClientRect().width).at(-1);if(!el)return false;el.click();return true})()');assert(ok,text);await delay(420)}
 try{
 assert.equal(app.getName(),'DeepSeek Harness')
 assert.equal(main.getTitle(),'DeepSeek Harness')
 const menu=require('electron').Menu.getApplicationMenu()
 assert.equal(menu.items[0].label,'DeepSeek Harness')
 const actions=menu.items.flatMap(m=>m.submenu.items).filter(m=>m.type!=='separator')
 const shortcuts=actions.map(m=>m.accelerator||m.role).filter(Boolean)
 step('MENU visible='+main.isMenuBarVisible()+' autoHide='+main.isMenuBarAutoHide()+' shortcuts='+shortcuts.join(','))
 const mac=process.platform==='darwin'
 if(!mac)assert.equal(main.isMenuBarVisible(),false,'Top menu still visible')
 for(const binding of ['Ctrl+Shift+O','Alt+F4','Ctrl+R','undo','redo','copy','paste','cut','selectall','zoomin','zoomout','resetzoom','togglefullscreen']){
   assert(actions.some(m=>[m.accelerator,m.role].some(k=>k?.toLowerCase()===binding.toLowerCase())),binding)
 }
 if(!mac){
   wc.sendInputEvent({type:'keyDown',keyCode:'Alt',modifiers:['alt']})
   wc.sendInputEvent({type:'keyUp',keyCode:'Alt'})
   await delay(180)
   assert(!main.isMenuBarVisible())
   step('PASS menu hidden; Alt does not reveal it; accelerator and editing roles retained')
 }else step('PASS macOS global menu, accelerator and editing roles retained')
 assert(!menu.items.flatMap(m=>[m,...m.submenu.items]).some(m=>m.label.includes('知映')))
 step('PASS stock name and native menu')
 const theme=!flags.includes('--without-theme')
 const motion=!(await run('matchMedia("(prefers-reduced-motion: reduce)").matches'))
 const intro=motion&&!flags.includes('--without-intro')
 let seen=false
 const playing=()=>run('!!document.querySelector("[data-playing=ecnu-zhiying]")')
 const deadline=Date.now()+35000
 let readyAt=0
 while(Date.now()<deadline){
  if(await playing()){
   assert(intro,'Unexpected branded intro')
   // The wordmark finishes at 2368 ms. photo() primes the compositor for 170 ms.
   if(!seen){seen=true;await delay(docs?2280:1950);await photo('intro')}
  }
  if(!readyAt&&await run('!!document.querySelector("[contenteditable=true]")'))readyAt=Date.now()
  if(readyAt&&Date.now()-readyAt>1500&&(!intro||seen))break
  await delay(100)
 }
 assert(readyAt,'DSH did not finish loading its plugins')
 assert.equal(seen,intro,'Intro did not follow its switch / motion preference')
 await wait(async()=>!(await playing()))
 assert.equal(await run('document.body.hasAttribute("data-ecnu-design")'),theme)
 step('PASS appearance theme='+theme+' intro='+seen+' motion='+motion)
 step('Start '+wc.getURL()+' '+(await page()).slice(0,170).replaceAll('\n','|'))
 await photo('home')
 step(await run('JSON.stringify([...document.querySelectorAll("button")].map(b=>b.ariaLabel||b.title).filter(Boolean).slice(0,27))'))
 assert.equal(wc.getURL(),'dsh-app://app/','Unexpected desktop URL')
 const controls='[contenteditable="true"]'
 const newbtn=await run('Array.from(document.querySelectorAll("button")).find(e=>/(?:Film|mon5).*新建会话|New session in .*(?:Film|mon5)/.test(e.ariaLabel))?.ariaLabel')
 if(newbtn){await click('button[aria-label="'+newbtn+'"]');await delay(920)}
 await wait(()=>run('!!document.querySelector(\'[contenteditable=true]\')'))
 if((await page()).includes('/film'))await erase()
 await delay(600);await photo('clean')
 assert(!(await run('!!document.querySelector("[data-brand=zhiying]")')))
 assert(!(await page()).includes('知映 · mon5'))
 assert(/探索未至之境|Into the Unknown/.test(await page()))
 assert.equal(await run('!!document.querySelector(".ec-mast")'),theme,'Landing page theme')
 // On narrow desktops DSH initially unmounts the left sidebar, including
 // its brand slot. Open it through the real UI before checking the title.
 const openLeft='button[aria-label="打开侧边栏"],button[aria-label="Open sidebar"]'
 const closeLeft='button[aria-label="收起侧边栏"],button[aria-label="Close sidebar"]'
 const has=selector=>run('!!document.querySelector('+JSON.stringify(selector)+')')
 const collapsed=await has(openLeft)
 if(collapsed){
   await click(openLeft)
   await wait(()=>has(closeLeft))
 }
 assert.equal(await has('.ec-title'),theme,'Expanded sidebar theme')
 if(collapsed){
   await click(closeLeft)
   await wait(()=>has(openLeft))
   step('PASS narrow desktop sidebar opens and closes')
 }
 step('PASS DSH landing page and selected theme')
 await run('document.querySelector(\'[contenteditable=true]\').focus()')
 const opened=Date.now()
 await erase('/film')
 const pane='section[aria-label="视频参数"]'
 await wait(()=>run('!!document.querySelector('+JSON.stringify(pane)+')'))
 step('METRIC film-open-ms='+String(Date.now()-opened))
 await photo('slash')
 step('slash '+(await page()).slice(-232).replaceAll('\n','|'))
 step('PASS /film opens')
 const figures=pane+' [role="switch"][aria-label="论文找图"]'
 const figureState=()=>run('document.querySelector('+JSON.stringify(figures)+')?.getAttribute("aria-checked")')
 assert.equal(await figureState(),'false')
 await click(figures)
 await wait(async()=>await figureState()==='true')
 await press('人工确认')
 await wait(()=>run('document.querySelector("[contenteditable=true]").innerText.includes("人工确认")'))
 assert.equal(await figureState(),'true')
 assert(await run('document.querySelector("[contenteditable=true]").innerText.includes("论文找图")'))
 await press('恢复默认')
 await wait(()=>run('document.querySelector("[contenteditable=true]").innerText.trim()==="/film"'))
 assert.equal(await figureState(),'false')
 step('PASS PDF figure search is opt-in and resets with the draft')
 step('PASS Film mode can switch and reset without submitting a job')
 await wc.insertText(' 介绍 Raft 共识算法');await delay(1100)
 await photo('film')
 assert(await run('document.querySelectorAll("button[inert][aria-disabled=true]").length>=2'))
 step('PASS native send and model are locked')
 const effort='button[aria-label^="推理等级：自动开启"]'
 await wait(()=>run('!!document.querySelector('+JSON.stringify(effort)+')'))
 await click(effort)
 await wait(async()=> (await page()).split('提交制作').at(-1).includes('High'))
 await delay(640)
 await photo('reasoning')
 await press('High')
 assert(await run('!!document.querySelector(\'button[aria-label="推理等级：High"]\')'))
 step('PASS /film automatic reasoning and model effort menu')
 const speech='button[aria-label^="语音模型："]'
 assert(await run('!!document.querySelector("button[aria-label*=无配音]")'))
 step('voice: '+await run('document.querySelector('+JSON.stringify(speech)+')?.ariaLabel'))
 await click(speech)
 step('choices: '+(await page()).slice(-93).replaceAll('\n','|'))
 await photo('speech')
 assert((await page()).includes('ecnu-tts'))
 await press('ecnu-tts');await delay(510)
 await click('button[aria-label^="音色："]')
 await photo('voices')
 assert((await page()).includes('男声·新闻'))
 step('PASS Film 1.3 saved voice picker')
 await press('男声·新闻')
 assert(await run('!!document.querySelector("button[aria-label*=新闻]")'))
 step('PASS picked news voice')
 await erase()
 await delay(800);await photo('clear')
 assert(await run('!document.querySelector('+JSON.stringify(pane)+')'))
 assert(await run('!document.querySelector("button[inert][aria-disabled=true]")'))
 step('PASS delete closes and unlocks')
 const fixtures=process.env.FILM_QA_FIXTURES||path.join(__dirname,'fixtures')
 if(!docs&&fs.existsSync(fixtures)){
   const files=fs.readdirSync(fixtures).filter(x=>/\.(docx|png)$/.test(x)).map(x=>[x,fs.readFileSync(path.join(fixtures,x)).toString('base64')])
   await run('(()=>{const input=document.querySelector("input[type=file]");const list=new DataTransfer();for(const [n,b] of '+JSON.stringify(files)+'){list.items.add(new File([Uint8Array.from(atob(b),s=>s.charCodeAt(0))],n,{type:n.endsWith("png")?"image/png":"application/vnd.openxmlformats-officedocument.wordprocessingml.document"}))}input.files=list.files;input.dispatchEvent(new Event("change",{bubbles:true}))})()')
   await delay(1800)
   await run('document.querySelector("[contenteditable=true]").focus()')
   await erase('/film 测试附件');await delay(900)
   await photo('attachments')
   step('attachments '+(await page()).slice(-70).replaceAll('\n','|'))
   assert((await page()).includes('2 个附件'))
   step('PASS Image and Office attachments')
 }else step('SKIP attachment UI: optional tools/fixtures missing')
 if(mac)assert.equal(require('electron').Menu.getApplicationMenu().items[0].label,'DeepSeek Harness')
 else assert(!main.isMenuBarVisible())
 if(docs){
   assert.equal(shots.size,3,'需要两个默认插件和正常动画才能更新 README')
   const folder=path.resolve(__dirname,'../docs/screenshots')
   fs.mkdirSync(folder,{recursive:true})
   for(const [id,data] of shots)fs.writeFileSync(path.join(folder,id+'.png'),data)
   step('PASS README screenshots')
 }
 step('PASS VERIFY')
 }catch(e){step('FAILED '+e.message);await photo('failure');process.exitCode=1}
 finally{app.quit()}
}
