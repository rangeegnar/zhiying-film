"""Check the Film source layout against the actual bundle and first-run profile."""
import json
from pathlib import Path
import sys
import unittest

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/'tools'))
from prepare import sources


class FilmLayout(unittest.TestCase):
    def test_profile_loads_all_three_modules_from_one_bundle(self):
        files = {name: path for path, name in sources()}
        patch = yaml.safe_load(files['profiles/web/cordis.patch.yml'].read_text(encoding='utf8'))
        modules = ['dsh-film-engine', 'dsh-film-command', 'dsh-film-studio']
        entries = [item['name'] for row in patch for item in row.get('insert', [])
                   if Path(item['name']).parent.name in modules]
        prefix = '/home/film/.dsh/'
        self.assertEqual(entries, [prefix + 'local-plugins/film/' + m + '/index.js' for m in modules])
        self.assertFalse(any(name.startswith('local-plugins/film-v') for name in files))

        self.assertIn('local-plugins/film/dsh-film-engine/guides.js', files)
        self.assertIn('local-plugins/film/dsh-film-engine/draft.js', files)
        versions = set()
        for module in modules:
            bundle = 'local-plugins/film/' + module + '/'
            source = ROOT/'plugins/film'/module
            manifest = json.loads(files[bundle+'package.json'].read_bytes())
            self.assertEqual(manifest['name'], module)
            versions.add(manifest['version'])
            for entry in (manifest['main'], manifest['exports'].get('./client')):
                if entry:
                    path = files[bundle + entry.removeprefix('./')]
                    self.assertEqual(path, source/entry)
                    self.assertTrue(path.is_file())
        self.assertEqual(versions, {'1.3.0'})