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
node --input-type=module - <<'JS'
import assert from 'node:assert/strict'
import {draftPaths} from '/home/film/.dsh/local-plugins/dsh-openmontage/draft-paths.js'
const args=draftPaths({symbols:{a:'M1 2h3v4Z'},shots:[{layers:[{path:'M0 0Q3 6 9 0Z'}]}]})
assert.equal(args.symbols.a,'M 1 2 L 4 2 L 4 6 Z')
assert.equal(args.shots[0].layers[0].path,'M 0 0 C 2 4 5 4 9 0 Z')
console.log('Draft geometry: OK')
JS
.local-setup/bin/ffprobe -version | head -1
.local-setup/bin/ffmpeg -version | head -1
.local-setup/bin/chrome --version
direct=$(hyperframes --version)
resolved=$(npx --offline hyperframes --version)
test -n "$direct" && test "$direct" = "$resolved" || { echo "Offline npx HyperFrames version mismatch"; exit 1; }
echo "HyperFrames direct and offline npx: $resolved"
''']
r=subprocess.run(cmd,capture_output=True,text=True,timeout=80)
prepared=False
for ln in r.stdout.splitlines():
 if ln.startswith('{'):
  ob=json.loads(ln)
  if ob.get('error'):raise SystemExit('OpenMontage preflight returned an error')
  prepared=bool(ob.get('pipeline') and ob.get('stages') and ob.get('styles'))
  print('OpenMontage',ob.get('pipeline'),'stages',len(ob.get('stages',[])),'styles',len(ob.get('styles',[])))
 else:print(ln[:110])
if r.returncode:sys.exit(r.returncode)
if not prepared:raise SystemExit('OpenMontage preflight did not return a populated manifest')
