'use strict'
// Native Electron on macOS. The Linux-only composer runs in Docker Desktop.
const fs=require('node:fs'),os=require('node:os'),path=require('node:path')
const {execFileSync}=require('node:child_process')
const {randomUUID}=require('node:crypto')
function launch(product,library,qa){
  const home=os.homedir()
  const cli=['/usr/local/bin/docker','/opt/homebrew/bin/docker',path.join(home,'.docker/bin/docker'),'/Applications/Docker.app/Contents/Resources/bin/docker','/usr/bin/docker'].find(f=>fs.existsSync(f))
  if(!cli)throw new Error('请安装并启动 Docker Desktop，再打开 Film。')
  if(!library||[library,product].some(s=>/[,\r\n]/.test(s)))throw Error('请选择不含逗号的安装目录和资料目录')
  const id='dsh-film-'+randomUUID()
  const volume='dsh-film-storage'+(qa?'-qa':'')
  const args=['run','--platform','linux/amd64','--init','--rm','-i','--name',id,'--security-opt','no-new-privileges',
    '--cap-drop','ALL','--cap-add','CHOWN','--cap-add','SETUID','--cap-add','SETGID','--cap-add','DAC_OVERRIDE',
    '--shm-size','512m','--pids-limit','1536','--publish','127.0.0.1::30790',
    '--mount','type=volume,src='+volume+',dst=/home/film',
    '--mount','type=bind,src='+path.join(product,'host')+',dst=/opt/zhiying,readonly',
    '--mount','type=bind,src='+path.join(product,'build')+',dst=/payload,readonly',
    '--mount','type=bind,src='+library+',dst=/home/film/mon5/projects',
    '--mount','type=volume,src='+volume+'-archive,dst=/home/film/mon5/film-library,volume-nocopy',
    'python:3.11','python3','-I','-B','-u','/opt/zhiying/mac-container.py',...(qa?['--test']:[])]
  return [cli,args,{
    init(child){
      let key=qa?'':process.env.CHATECNU_API_KEY||''
      const file=path.join(home,'.config/zhiying-film/ecnu.env')
      if(!qa&&!key&&fs.existsSync(file)){
        const m=fs.readFileSync(file,'utf8').match(/^\s*(?:export\s+)?OPENAI_API_KEY\s*=\s*["']?([^"'\s#]+)/m)
        key=m?.[1]||''
      }
      child.stdin.on('error',()=>{})
      child.stdin.write(JSON.stringify(key)+'\n')
    },
    forward(info){
      const out=execFileSync(cli,['port',id,'30790/tcp'],{encoding:'utf8',timeout:12000})
      const port=Number(/^127\.0\.0\.1:(\d+)/.exec(out)?.[1])
      if(!port||port>65535)throw Error('无法定位本机 Docker 转发端口')
      return {...info,port}
    }
  }]
}
module.exports={launch}
