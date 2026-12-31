import subprocess,json,sys,os,http.client,time,select
proc=subprocess.Popen(['python3','-I','-B','-u','host/start.py','--test'],stdin=subprocess.PIPE,stdout=subprocess.PIPE)
try:
    for i in range(35):
        if not select.select([proc.stdout],[],[],35)[0]:raise RuntimeError('timeout')
        line=proc.stdout.readline()
        if not line:raise ValueError(proc.wait())
        j=json.loads(line)
        if 'port' in j:break
        print(j,flush=True)
    port=j['port']
    def get(path,cookie=''):
        c=http.client.HTTPConnection('127.0.0.1',port,timeout=12)
        c.request('GET',path,headers={'Cookie':cookie,'X-Zhiying-Boot':'1','Host':'127.0.0.1:30791'})
        r=c.getresponse()
        print('HTTP',r.status,flush=True)
        return r,r.read()
    first,_=get('/?token='+j['launch'])
    cookie=first.getheader('Set-Cookie').split(';')[0]
    r,data=get('/zhiying/desktop-boot',cookie)
    if r.status==200:
        content=json.loads(data)
        print('injections',len(content),[item.get('name') for item in content if item.get('kind')=='global'][:21])
    if r.status!=200 or not isinstance(content,list) or not content:
        raise SystemExit('Desktop handshake failed or returned no injections')
finally:
    proc.stdin.close()
    code=proc.wait(timeout=12)
    print('closed',code)
    if code!=0:raise SystemExit(code)
