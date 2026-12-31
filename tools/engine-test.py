import sys,subprocess,json
from pathlib import Path
sys.path.insert(0,str(Path('host').resolve()))
sys.argv.append('--test')
import start
b=start.prepare()
cmd=start.command(b)[:-4]+['/bin/bash','-c',r'''
set -e
source ./.local-setup/env.sh
export FILM_ENGINE_ROOT="$PWD"
export PATH="/opt/run/node/bin:/opt/run/node_modules/.bin:$PATH"
export PYTHONDONTWRITEBYTECODE=1
.venv/bin/python -I -B /home/film/.dsh/local-plugins/dsh-openmontage/workflow.py prepare <<< '{}'
.local-setup/bin/ffprobe -version | head -1
.local-setup/bin/ffmpeg -version | head -1
.local-setup/bin/chrome --version
hyperframes --version
''']
r=subprocess.run(cmd,capture_output=True,text=True,timeout=80)
for ln in r.stdout.splitlines():
 if ln.startswith('{'):
  ob=json.loads(ln)
  if ob.get('error'):print(ob['error'])
  print('OpenMontage',ob.get('pipeline'),'stages',len(ob.get('stages',[])),'styles',len(ob.get('styles',[])))
 else:print(ln[:110])
if r.returncode:print(r.stderr[-600:])
sys.exit(r.returncode)
