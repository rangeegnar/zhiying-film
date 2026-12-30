"""Assemble the local runtime + existing upstream Electron ZIP. No network or personal profile."""
from pathlib import Path
import os,sys,hashlib,shutil,json,zipfile,tempfile
from zipfile import ZipFile, ZIP_DEFLATED, ZIP_STORED
P=Path(__file__).resolve().parents[1]
version=json.loads((P/'app/package.json').read_text())['version']
dist=P/'dist'
dist.mkdir(exist_ok=True)
def digest(p):
    with p.open('rb') as f:return hashlib.file_digest(f,'sha256').hexdigest()
def electron(platform):
    path=P/'cache'/('electron-v45.8.3-'+platform+'.zip')
    checks={'linux-x64':'274b637d90afc70e027efac2423161769b4ccc953c3af248d0287af6e6fe5d4c',
            'darwin-x64':'f95e531c5e2c6ecc4f867b9b8f3e5d636115e4f4cd55b34acc74ff43e6119a5b',
            'darwin-arm64':'84f1ec67f762bcdefc201c230cbbf289259e9e095ff7327094f6a3c9776a9cb2'}
    if digest(path)!=checks[platform]:raise ValueError(path)
    return path
def file(z,src,name,executable=False):
    info=zipfile.ZipInfo(name)
    info.create_system=3
    info.external_attr=(0o100755 if executable else 0o100644)<<16
    info.compress_type=ZIP_STORED if str(src).endswith(('.tgz','.zip')) else ZIP_DEFLATED
    info.file_size=src.stat().st_size
    with src.open('rb') as f,z.open(info,'w') as out:shutil.copyfileobj(f,out,1<<20)
def payload(z,prefix):
    for base in ['app','host','build/frontend']:
        for f in sorted((P/base).rglob('*')):
            if not f.is_file() or '__pycache__' in f.parts:continue
            if f.is_symlink() or '.env' in f.name:raise ValueError(f)
            file(z,f,prefix+str(f.relative_to(P)))
    for n,h in json.loads((P/'host/archives.json').read_text()).items():
        f=P/'build'/(n+'.tgz')
        if digest(f)!=h:raise ValueError(f)
        file(z,f,prefix+'build/'+f.name)
    for f in ['LICENSE','THIRD_PARTY_NOTICES.md']:file(z,P/f,prefix+f)
def linux():
    out=dist/f'DSH-{version}-linux-x64.run'
    with tempfile.TemporaryDirectory(dir=P/'build') as tmp:
        payloadfile=Path(tmp)/'linux.zip'
        with ZipFile(payloadfile,'w') as z, ZipFile(electron('linux-x64')) as source:
            for item in source.infolist():
                if item.is_dir() or item.filename=='resources/default_app.asar':continue
                if item.filename.startswith('/') or '..' in Path(item.filename).parts:raise ValueError(item.filename)
                data=source.read(item)
                z.writestr(item,data,compress_type=ZIP_DEFLATED,compresslevel=1)
            payload(z,'resources/')
        stub=(P/'tools/install-linux.sh').read_text().replace('PAYLOAD_HASH',digest(payloadfile))
        with out.open('xb') as outstream, payloadfile.open('rb') as data:
            outstream.write(stub.rstrip().encode()+b'\n')
            shutil.copyfileobj(data,outstream,1<<20)
    out.chmod(0o755)
    return out
def mac():
    out=dist/f'DSH-{version}-macOS-install.zip'
    with ZipFile(out,'x') as z:
        payload(z,'DSH-Install/resources/')
        for arch in ['arm64','x64']:
            file(z,electron('darwin-'+arch),'DSH-Install/'+arch+'.zip')
        for name in ['Install.command','launch-mac.sh']:
            file(z,P/'tools'/name,'DSH-Install/'+name,True)
    return out
if __name__=='__main__':
    for name in sys.argv[1:]:
        out={'linux':linux,'mac':mac}[name]()
        print(out.name,out.stat().st_size,digest(out),flush=True)
