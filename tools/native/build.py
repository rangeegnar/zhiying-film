"""Create portable online installers from a verified, tracked source tree only."""
import argparse
from pathlib import Path
import os
import subprocess
import sys
import tempfile
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED

ROOT=Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'tools'))
from package_release import assemble, digest, git


def build(dest, targets):
    sha=git('rev-parse','--short=10','HEAD')
    dest.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(dir=dest) as scratch:
        tmp=Path(scratch)
        assemble(tmp/'verified.zip',tmp/'plugins.tgz',sha)
        def template(name):
            return (ROOT/'tools/native'/name).read_text(encoding='utf8').replace('BUILD_ID',sha)
        with ZipFile(tmp/'verified.zip') as source, ZipFile(tmp/'film.zip','x',ZIP_DEFLATED) as payload:
            for item in source.namelist():
                name=item.split('/',1)[-1]
                if name.endswith('/') or not name:continue
                if name.startswith(('app/','host/','tools/','plugins/','profiles/','themes/')) or name in (
                        'LICENSE','README.md','BUILDING.md','THIRD_PARTY_NOTICES.md','start.sh','start.cmd'):
                    payload.writestr(name,source.read(item))
        for osname in targets:
            stem='Film-native-'+sha+'-'+osname
            out=dest/(stem+('.exe' if osname=='windows' else '.zip'))
            if out.exists():raise FileExistsError(out)
            if osname=='windows':
                csc=Path(os.environ['SystemRoot'])/'Microsoft.NET/Framework64/v4.0.30319/csc.exe'
                (tmp/'Setup.cs').write_text(template('NativeSetup.cs'),encoding='utf8')
                subprocess.run([csc,'/nologo','/codepage:65001','/target:winexe','/platform:x64',
                    '/optimize+','/resource:film.zip,film.zip','/out:Setup.exe',
                    '/r:System.IO.Compression.dll','/r:System.IO.Compression.FileSystem.dll',
                    '/r:System.Windows.Forms.dll','/r:Microsoft.CSharp.dll','Setup.cs'],cwd=tmp,check=True)
                (tmp/'Setup.exe').rename(out)
            else:
                with ZipFile(out,'x') as archive:
                    script=ZipInfo(stem+('/Install.command' if osname=='macos' else '/install.sh'))
                    script.create_system=3
                    script.external_attr=0o100755<<16
                    archive.writestr(script,template('Install.command'))
                    archive.write(tmp/'film.zip',stem+'/film.zip')
            checksum=digest(out)
            with out.with_suffix(out.suffix+'.sha256').open('x',encoding='ascii') as f:
                f.write(checksum+'  '+out.name+'\n')
            print(out,checksum)


if __name__=='__main__':
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--output',type=Path,default=ROOT/'dist/native')
    ap.add_argument('targets',nargs='+',choices=['windows','macos','linux'])
    args=ap.parse_args()
    build(args.output.resolve(),args.targets)
