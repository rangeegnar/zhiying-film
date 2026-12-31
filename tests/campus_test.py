"""Offline assembly and privacy contracts. No installed desktop required."""
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
import tarfile
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'tools'))
import campus


class Campus(unittest.TestCase):
    def test_theme_and_intro_are_two_real_packages(self):
        files = campus.theme_files()
        self.assertEqual(set(files), {campus.DESIGN + name for name in
            ('package.json', 'cordis.patch.yml', 'client.js', 'host.js', campus.FONT, 'LICENSE.txt', 'README.md')})
        client = files[campus.DESIGN + 'client.js'].decode()
        for text in ('ecnu-progress-wave', 'prefers-reduced-motion', '#a6192e', '正在思考', 'data:image/svg+xml;base64,'):
            self.assertIn(text, client)
        for text in ('dsh-ecnu-intro', '/* ART */', '/* RIVER */', '/* SHEET */', '/* PALETTE */', 'https://',
                     'openTab(', '.submit(', '.cancel(', 'fetch(', 'innerHTML'):
            self.assertNotIn(text, client)
        intro = campus.intro_files()
        js = intro[campus.INTRO+'lib/client.js'].decode()
        for text in ('data:image/gif;base64,', 'prefers-reduced-motion', 'shell.overlay'):
            self.assertIn(text, js)
        self.assertNotIn('dsh-ecnu-design', js)
        with tempfile.TemporaryDirectory() as tmp:
            for name, prefix, expected in [('theme', campus.DESIGN, files), ('intro', campus.INTRO, intro)]:
                with tarfile.open(campus.pack(name, Path(tmp))) as pack:
                    self.assertEqual({i.name: pack.extractfile(i).read() for i in pack},
                                     {'package/'+k.removeprefix(prefix): v for k,v in expected.items()})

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
        check += campus.theme_files()[campus.DESIGN+'client.js'].decode()
        check += """
plugin.apply({
  effect(fn){effects.push(fn())},
  theme:{overrideTokens(id,p){palette=p;return ()=>{palette=null}}},
  slots:{inject(n,fn){fn()},register({name}){settings.push(name)}}
})
assert.deepEqual(settings,['sidebar.brand.name','sidebar.brand.mark','settings.general.item',
 'conversation.hero.frame','conversation.hero.brand.mark'])
assert.ok(css.includes('ecnu-progress-wave') && Object.keys(palette).length>1)
assert.ok(document.body.dataset.ecnuDesign.includes('motion'))
for(const undo of effects.reverse()) undo()
assert.equal(css,null)
assert.equal(palette,null)
"""
        subprocess.run(['node', '-'], input=check, text=True, encoding='utf8', check=True)

    def test_unreviewed_art_fails_closed(self):
        with patch.dict(campus.ASSETS, {'themes/ecnu/assets/mark.svg': '0'*64}):
            with self.assertRaises(ValueError):
                campus.theme_files()
        with patch.dict(campus.ASSETS, {'themes/intro/assets/rocket-lion.gif': '0'*64}):
            with self.assertRaises(ValueError):
                campus.intro_files()

    def test_public_build_does_not_consult_old_installs(self):
        with patch.object(campus.tarfile, 'open', side_effect=AssertionError('legacy archive')):
            self.assertEqual(campus.theme_files(), campus.theme_files())


if __name__ == '__main__':
    unittest.main()
