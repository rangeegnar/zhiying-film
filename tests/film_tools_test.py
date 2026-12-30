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


class JsonPatch(unittest.TestCase):
    def test_pointer_is_not_a_path_or_a_wildcard(self):
        from film_artifacts import assign
        obj = {'a/b': [{'~': 2}]}
        assign(obj, '/a~1b/0/~0', 3)
        self.assertEqual(obj, {'a/b': [{'~': 3}]})
        for path in ('../file', '/a~1b/*', '/a~1b/-1', '/a~1b/00', '/missing/a', '/~2'):
            with self.assertRaises(ValueError):
                assign(obj, path, None)

    @unittest.skipUnless(ROOT, 'requires local OpenMontage')
    def test_draft_repair_no_approval_and_conflicts(self):
        from film_artifacts import save
        doc = dict(version='1.0', title='test', total_duration_seconds=3, sections=[
            dict(id=str(i), text='line', start_seconds=i, end_seconds=i+1, delivery_cues={'pace':pace})
            for i, pace in enumerate(('bad', 'fast', 'bad'))])
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            def submit(**args):
                return save(p, dict(artifact='script', **args), 'changes' in args)
            dest = p/'artifacts/script.json'
            result = submit(data=doc)
            self.assertTrue(result['draft'])
            self.assertFalse(dest.exists())
            self.assertEqual(result['issues'][0]['count'], 2)
            fix = [dict(issue=1, value='slow')]
            ok = submit(revision=result['revision'], changes=fix)
            self.assertTrue(ok['validated'])
            self.assertEqual([s['delivery_cues']['pace'] for s in json.loads(dest.read_bytes())['sections']],
                             ['slow', 'fast', 'slow'])
            self.assertTrue(submit(revision=result['revision'], changes=fix)['conflict'])
            old = dest.read_bytes()
            bad = submit(revision=ok['revision'], changes=[dict(path='/title', value=5)])
            self.assertFalse(bad['saved'])
            self.assertEqual(dest.read_bytes(), old)
            dest.write_text('{}')
            self.assertTrue(submit(revision=bad['revision'], changes=fix)['conflict'])
            with self.assertRaises(ValueError):
                save(p, dict(artifact='proposal_packet', data={'approval':{'status':'approved'}}))
            with self.assertRaises(ValueError):
                save(p, dict(artifact='../script', data={}))
            dest.unlink()
            dest.symlink_to(p/'outside')
            with self.assertRaises(ValueError):
                submit(data=doc)
            self.assertFalse((p/'outside').exists())


class Assembly(unittest.TestCase):
    def test_draft_publish_one_block_and_conflicts(self):
        from film_assemble import assemble, pending
        with tempfile.TemporaryDirectory() as d:
            p = Path(d)
            dest = p/'hyperframes/index.html'
            head = dict(id='header', source='<html>\n')
            scene = dict(id='scene', source='<i id="{{0}}">{{1}}</i>', rows=[['a','{{0}}'],['b','B']])
            foot = dict(id='end', source='</html>')
            draft = assemble(p, dict(blocks=[head, scene], draft=True))
            self.assertTrue(pending(p))
            self.assertFalse(dest.exists())
            first = assemble(p, dict(blocks=[foot], revision=draft['revision']))
            self.assertFalse(pending(p))
            self.assertEqual(dest.read_text(), '<html>\n<i id="a">{{0}}</i><i id="b">B</i></html>')
            scene['rows'][1][1] = 'C'
            updated = assemble(p, dict(blocks=[scene], revision=first['revision']))
            self.assertEqual(updated['updated'], ['scene'])
            self.assertEqual(dest.read_text(), '<html>\n<i id="a">{{0}}</i><i id="b">C</i></html>')
            self.assertTrue(assemble(p, dict(blocks=[foot], revision=first['revision']))['conflict'])
            dest.write_text('manual')
            with self.assertRaises(ValueError):
                assemble(p, dict(blocks=[head], revision=updated['revision']))
            self.assertEqual(dest.read_text(), 'manual')

    def test_invalid_rows_names_order_and_limits(self):
        from film_assemble import assemble, expand
        with tempfile.TemporaryDirectory() as d:
            for args in [dict(blocks=[dict(id='x', source='ok')], order=[]),
                         dict(blocks=[dict(id='../x', source='ok')]),
                         dict(blocks=[dict(id='x', source='{{0}}', rows=[['x','y']])])]:
                with self.assertRaises(ValueError):
                    assemble(Path(d), args)
            with self.assertRaises(ValueError):
                expand(dict(source='{{0}}{{0}}', rows=[['z'*10]]), 15)


if __name__ == '__main__':
    unittest.main()
