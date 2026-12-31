"""Offline assembly and privacy contracts. No installed desktop required."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import campus


class Campus(unittest.TestCase):
    def test_no_private_assets_in_public_package(self):
        files = campus.theme_files()
        self.assertEqual(set(files), {campus.DESIGN + name for name in
            ('package.json', 'cordis.patch.yml', 'client.js', 'host.js')})
        client = files[campus.DESIGN + 'client.js'].decode()
        for text in ('ecnu-progress-wave', 'prefers-reduced-motion', '#a6192e', '正在思考'):
            self.assertIn(text, client)
        for text in ('base64,', '/* SHEET */', '/* PALETTE */', 'http://', 'https://',
                     'openTab(', '.submit(', '.cancel(', 'fetch(', 'innerHTML'):
            self.assertNotIn(text, client)

    def test_load_and_unload_touch_only_theme_and_settings(self):
        check = """
const assert = require('node:assert/strict')
let plugin, effects = [], settings = [], css, palette, tokens
global.window = {__ModuleLoader__:{load(spec){plugin=spec.factory(()=>({}))}}}
global.localStorage = {getItem:()=>null}
global.document = {head:{appendChild(el){css=el.textContent}},
  createElement:()=>({dataset:{},remove(){css=null}}),
  body:{dataset:{},removeAttribute(key){assert.equal(key,'data-ecnu-design');tokens=null}}}
"""
        check += campus.public_client().decode()
        check += """
plugin.apply({
  effect(fn){effects.push(fn())},
  theme:{overrideTokens(id,p){palette=p;return ()=>{palette=null}}},
  slots:{inject(n,fn){fn()},register({name}){settings.push(name)}}
})
assert.deepEqual(settings,['settings.general.item'])
assert.ok(css.includes('ecnu-progress-wave') && Object.keys(palette).length>1)
assert.ok(document.body.dataset.ecnuDesign.includes('motion'))
for(const undo of effects.reverse()) undo()
assert.equal(css,null)
assert.equal(palette,null)
"""
        subprocess.run(['node', '-'], input=check, text=True, encoding='utf8', check=True)

    def test_unknown_skin_fails_closed(self):
        with tempfile.TemporaryDirectory() as tmp:
            d = Path(tmp) / 'host/dsh-ecnu-design'
            d.mkdir(parents=True)
            (d/'client.js').write_text('unknown-client')
            with self.assertRaises(ValueError):
                campus.theme_files(tmp)

    def test_public_build_does_not_consult_old_installs(self):
        with patch.object(campus.tarfile, 'open', side_effect=AssertionError('legacy archive')):
            self.assertEqual(campus.theme_files(), campus.theme_files())


if __name__ == '__main__':
    unittest.main()
