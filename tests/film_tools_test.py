"""Fast, offline tests; set FILM_TEST_ROOT for native schema integration."""
from pathlib import Path
import json
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

ADAPTER = Path(__file__).resolve().parents[1] / 'plugins/dsh-openmontage'
sys.path.insert(0, str(ADAPTER))
import stagekit

ROOT = os.environ.get('FILM_TEST_ROOT')
if ROOT:
    sys.path.append(ROOT)


class Preflight(unittest.TestCase):
    def test_cache_invalidation_and_no_error_caching(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d).resolve()
            store = root / 'cache'
            counter = []
            def probe():
                counter.append(1)
                return {'runtimes': {'ffmpeg': True}}
            def run(refresh=False):
                return stagekit.preflight(root, refresh, probe=probe, store=store)
            self.assertFalse(run()['cached'])
            self.assertTrue(run()['cached'])
            (root / '.env').write_text('PRIVATE_TEST_MARKER=1234')
            self.assertFalse(run()['cached'])
            self.assertNotIn('PRIVATE_TEST_MARKER', (store/'menu.json').read_text())
            self.assertFalse(run(True)['cached'])
            with patch.object(stagekit, 'MENU_TTL', 0):
                self.assertFalse(run()['cached'])
            self.assertEqual(len(counter), 4)
            self.assertIn('unavailable', stagekit.preflight(root, True, store=store, probe=lambda: 1/0))
            self.assertFalse(run()['cached'])
            (store/'menu.json').write_text('not json')
            self.assertIn('unavailable', stagekit.preflight(root, store=store, probe=lambda: 1/0))
            self.assertFalse(run()['cached'])

    def test_schema_keeps_fields_called_title_or_description(self):
        doc = {'title':'x','properties':{'title':{'const':'a'},'description':{'type':'string'}}}
        self.assertEqual(stagekit.contract(doc), {'properties':doc['properties']})


@unittest.skipUnless(ROOT, 'requires local OpenMontage')
class Stage(unittest.TestCase):
    def test_engine_manifest_and_current_contract(self):
        from lib.pipeline_loader import load_pipeline_readonly
        m = load_pipeline_readonly('animated-explainer')
        row = stagekit.stage_info(Path(ROOT), m, 'script', 'script', True)
        self.assertIn('script', row['produces'])
        self.assertTrue(row['human_approval_default'])
        self.assertIn('measured', json.dumps(row['schema']))
        self.assertIn('guide', row)
        self.assertNotIn('guide', stagekit.stage_info(Path(ROOT), m, 'research'))
        with self.assertRaises(ValueError):
            stagekit.stage_info(Path(ROOT), m, '../', 'script')


if __name__ == '__main__':
    unittest.main()
