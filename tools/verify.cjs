const assert=require('node:assert/strict'),fs=require('fs'),path=require('path')
module.exports=async({main,app,log,delay,workspace})=>{
 const wc=main.webContents
 fs.mkdirSync(path.resolve(__dirname,'../checks'),{recursive:true})
 wc.setBackgroundThrottling(false)
 const step=(s)=>{log('TEST '+s);fs.appendFileSync(path.resolve(__dirname,'../checks/ui.log'),s+'\n')}
 const run=s=>wc.executeJavaScript(s,true)
 const erase=async(value=' ' )=>{
   await run('(()=>{const e=document.querySelector("[contenteditable=true]");e.focus();const r=document.createRange();r.selectNodeContents(e);const s=window.getSelection();s.removeAllRanges();s.addRange(r)})()')
   await wc.insertText(value);await delay(500)
 }
 const photo=async id=>{const image=await wc.capturePage();fs.writeFileSync(path.resolve(__dirname,'../checks/'+id+'.png'),image.resize({width:1120}).toPNG())}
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
 assert.equal(main.isMenuBarVisible(),false,'Top menu still visible')
 for(const binding of ['Ctrl+Shift+O','Alt+F4','Ctrl+R','undo','redo','copy','paste','cut','selectall','zoomin','zoomout','resetzoom','togglefullscreen']){
   assert(actions.some(m=>[m.accelerator,m.role].some(k=>k?.toLowerCase()===binding.toLowerCase())),binding)
 }
 wc.sendInputEvent({type:'keyDown',keyCode:'Alt',modifiers:['alt']})
 wc.sendInputEvent({type:'keyUp',keyCode:'Alt'})
 await delay(180)
 assert(!main.isMenuBarVisible())
 step('PASS menu hidden; Alt does not reveal it; accelerator and editing roles retained')
 assert(!menu.items.flatMap(m=>[m,...m.submenu.items]).some(m=>m.label.includes('知映')))
 step('PASS stock name and native menu')
 for(let i=0;i<51;i++){
  const custom=await run('!!document.querySelector("[data-playing=ecnu-zhiying],[data-brand=zhiying]")')
  assert(!custom,'Unexpected branded intro')
  await delay(100)
 }
 step('PASS no ECNU or custom splash throughout startup')
 step('Start '+wc.getURL()+' '+(await page()).slice(0,170).replaceAll('\n','|'))
 await photo('home')
 step(await run('JSON.stringify([...document.querySelectorAll("button")].map(b=>b.ariaLabel||b.title).filter(Boolean).slice(0,27))'))
 assert.equal(wc.getURL(),'dsh-app://app/')
 const controls='[contenteditable="true"]'
 const newbtn=await run('Array.from(document.querySelectorAll("button")).find(e=>/(?:Film|mon5).*新建会话|New session in .*(?:Film|mon5)/.test(e.ariaLabel))?.ariaLabel')
 if(newbtn){await click('button[aria-label="'+newbtn+'"]');await delay(920)}
 await wait(()=>run('!!document.querySelector(\'[contenteditable=true]\')'))
 if((await page()).includes('/film'))await erase()
 await delay(600);await photo('clean')
 assert(!(await run('!!document.querySelector("[data-brand=zhiying]")')))
 assert(!(await page()).includes('知映 · mon5'))
 assert(/探索未至之境|Into the Unknown/.test(await page()))
 assert(!(await page()).includes('知映'))
 step('PASS stock DSH landing page; no custom brand')
 await run('document.querySelector(\'[contenteditable=true]\').focus()')
 await erase('/film');await delay(1100)
 await photo('slash')
 step('slash '+(await page()).slice(-232).replaceAll('\n','|'))
 const pane='section[aria-label="视频参数"]'
 await wait(()=>run('!!document.querySelector('+JSON.stringify(pane)+')'))
 step('PASS /film opens')
 await wc.insertText(' 介绍 Raft 共识算法');await delay(550)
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
 const fixtures=path.join(__dirname,'fixtures')
 if(fs.existsSync(fixtures)){
   const files=fs.readdirSync(fixtures).filter(x=>/\.(docx|png)$/.test(x)).map(x=>[x,fs.readFileSync(path.join(fixtures,x)).toString('base64')])
   await run('(()=>{const input=document.querySelector("input[type=file]");const list=new DataTransfer();for(const [n,b] of '+JSON.stringify(files)+'){list.items.add(new File([Uint8Array.from(atob(b),s=>s.charCodeAt(0))],n,{type:n.endsWith("png")?"image/png":"application/vnd.openxmlformats-officedocument.wordprocessingml.document"}))}input.files=list.files;input.dispatchEvent(new Event("change",{bubbles:true}))})()')
   await delay(1800)
   await run('document.querySelector("[contenteditable=true]").focus()')
   await erase('/film 测试附件');await delay(900)
   await photo('attachments')
   step('attachments '+(await page()).slice(-70).replaceAll('\n','|'))
   assert((await page()).includes('2 个附件'))
   step('PASS Image and Office attachments')
 }
 assert(!main.isMenuBarVisible())
 step('PASS VERIFY')
 }catch(e){step('FAILED '+e.message);await photo('failure');process.exitCode=1}
 finally{app.quit()}
}
