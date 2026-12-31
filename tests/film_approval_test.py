"""Offline Film policy tests. Native contracts only, never invoke a renderer or a model."""
import ast
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = os.environ.get('FILM_TEST_ROOT')
ENGINE = Path(__file__).resolve().parents[1] / 'plugins/film/dsh-film-engine'


@unittest.skipUnless(ROOT, 'requires installed OpenMontage')
class FilmApproval(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # Extract just the upstream data builder; do not run its suite or import pytest.
        source = Path(ROOT) / 'tests/contracts/test_phase0_contracts.py'
        code = ast.parse(source.read_text(encoding='utf-8'))
        sample = next(x for x in code.body if isinstance(x, ast.FunctionDef) and x.name == 'sample_artifact')
        env = {}
        exec(compile(ast.Module(body=[sample], type_ignores=[]), str(source), 'exec'), env)
        cls.sample = staticmethod(env['sample_artifact'])
        sys.path.insert(0, str(ENGINE))
        sys.path.append(ROOT)
        os.environ.setdefault('FILM_ENGINE_ROOT', ROOT)
        import approval
        cls.a = approval

    def setUp(self):
        from lib.checkpoint import init_project
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.p = init_project('film-123456789abc', title='QA', pipeline_type='animated-explainer',
                              pipeline_dir=Path(t.name))
        (self.p/'.dsh-openmontage').write_text('animated-explainer')
        (self.p/'.film-session').write_text('qa')
        self.movie = 'film-library/' + self.p.name + '/cut-v1.mp4'

    def call(self, mode, op, stage='proposal', **kw):
        kw.setdefault('review','QA')
        return self.a.advance(self.p, dict(mode=mode, op=op, stage=stage, owner='qa', pipeline='animated-explainer', **kw))

    def save(self, name, data=None, review='QA'):
        return self.a.stagekit.persist(Path(ROOT), self.p,
            dict(artifact=name, data=data or self.sample(name), review=review), False)

    def prepare(self, mode):
        init = self.call(mode, 'init')
        self.assertEqual(init['stages']['proposal']['primary'], 'proposal_packet')
        self.assertTrue(init['stages']['proposal']['gated'])
        self.assertFalse(init['stages']['research']['gated'])
        self.assertEqual(self.save('research_brief')['checkpoint']['status'], 'completed')
        creative = dict(version='1.0', project_id=self.p.name, decisions=[])
        self.assertTrue(self.save('decision_log', creative, None)['saved'])
        proposal = self.sample('proposal_packet')
        proposal['approval'] = {'status':'pending'}
        proposal['cost_estimate'].update(total_estimated_usd=0, line_items=[])
        result = self.save('proposal_packet', proposal)
        self.assertEqual(result['checkpoint']['status'], 'awaiting_human')

    def complete(self, mode, stage, **kw):
        if mode == 'manual':
            pending = self.call(mode, 'inspect', stage, **kw)
            self.assertEqual(json.loads((self.p/f'checkpoint_{stage}.json').read_text())['status'], 'awaiting_human')
            result = self.call(mode, 'confirm', stage, stamp=pending['stamp'], **kw)
        else:
            result = self.call(mode, 'auto', stage, **kw)
        self.assertEqual(result['status'], 'completed')
        cp = json.loads((self.p/f'checkpoint_{stage}.json').read_text())
        self.assertEqual(cp['metadata']['film_approval']['mode'], mode)
        self.assertTrue(cp['human_approved'])
        self.assertTrue(cp['review']['summary'])

    def flow(self, mode):
        self.prepare(mode)
        self.complete(mode, 'proposal')
        doc = json.loads((self.p/'artifacts/proposal_packet.json').read_text())
        self.assertEqual(doc['approval']['status'], 'approved')
        self.assertNotIn('approved_budget_usd', doc['approval'])
        for stage, name in [('script','script'),('scene_plan','scene_plan'),('assets','asset_manifest')]:
            result = self.save(name)
            self.assertEqual(result['checkpoint']['status'], 'awaiting_human')
            self.complete(mode, stage)
        edits = dict(self.sample('edit_decisions'), render_runtime='remotion')
        self.assertEqual(self.save('edit_decisions', edits)['checkpoint']['status'], 'completed')
        report = self.sample('render_report')
        report['outputs'][0]['path'] = self.movie
        self.assertTrue(self.save('render_report', report, None)['saved'])
        kw = dict(review='QA', movie=self.movie)
        first = 'inspect' if mode == 'manual' else 'auto'
        self.assertIn('final_review', self.call(mode, first, 'compose', **kw)['reason'])
        review = dict(version='1.0', output_path=self.movie, status='revise', checks=dict(
            technical_probe=dict(valid_container=True), visual_spotcheck=dict(frames_sampled=12),
            audio_spotcheck=dict(issues=[]), promise_preservation=dict(issues=[]), subtitle_check=dict(issues=[])))
        self.assertTrue(self.save('final_review', review, None)['saved'])
        self.assertIn('终审未通过', self.call(mode, first, 'compose', **kw)['reason'])
        review['status']='pass'
        self.a.write(self.p/'artifacts/final_review.json', self.a.encode(review))
        self.complete(mode, 'compose', **kw)
        self.assertFalse((self.p/'checkpoint_publish.json').exists())
        log = json.loads((self.p/'decision_log.json').read_text())
        self.assertEqual([d['selected'] for d in log['decisions'] if d['category']=='approval_policy'], [mode])

    def test_auto_full(self):
        self.flow('auto')
        # A local patch consumes only its own notice. Resume and downstream
        # gates must still see an invalidated script even after a scene save.
        from lib import checkpoint
        saved = {p: p.read_bytes() for p in self.p.glob('checkpoint_*.json')}
        for stage, field in [('script', 'title'), ('scene_plan', 'style_playbook')]:
            raw = (self.p/'artifacts'/f'{stage}.json').read_bytes()
            args = dict(artifact=stage, revision=self.a.digest(raw),
                        changes=[dict(path='/'+field, value='fixture-change')])
            with patch.object(checkpoint, 'read_checkpoint', wraps=checkpoint.read_checkpoint) as reads:
                result = self.a.stagekit.persist(Path(ROOT), self.p, args, True)
            self.assertTrue(result['saved'])
            self.assertEqual(result['checkpoint']['stage'], stage)
            self.assertEqual(result['checkpoint']['status'], 'revision_required')
            self.assertFalse(result['checkpoint']['written'])
            reads.assert_called_once_with(self.p.parent, self.p.name, stage)
        self.assertEqual([r['stage'] for r in self.a.stagekit.stale_reviews(self.p)], ['script', 'scene_plan'])
        blocked = self.a.stagekit.checkpoint(self.p, dict(stage='edit', review='QA'))
        self.assertEqual((blocked['stage'], blocked['status']), ('script', 'revision_required'))
        self.assertEqual(saved, {p: p.read_bytes() for p in self.p.glob('checkpoint_*.json')})

    def test_manual_full(self):
        self.flow('manual')

    def test_no_cross_mode_or_stale_approval(self):
        self.prepare('manual')
        with self.assertRaisesRegex(ValueError, '会话'):
            self.a.advance(self.p, dict(mode='manual', op='init', owner='wrong'))
        with self.assertRaisesRegex(ValueError, '项目流程'):
            self.a.advance(self.p, dict(mode='manual', op='init', owner='qa', pipeline='animation'))
        from copy import deepcopy
        changed = deepcopy(self.a.stagekit.manifest_for(self.p))
        changed['stages'][0]['produces'].append('extra_input')
        changed['stages'][1]['required_artifacts_in'].append('extra_input')
        with self.assertRaisesRegex(ValueError, 'extra_input'):
            self.a.stagekit.check_priors(self.p, 'animated-explainer', changed, 'proposal')
        with self.assertRaisesRegex(ValueError, '上游'):
            self.a.stagekit.checkpoint(self.p, dict(stage='script', review='QA'))
        pending = self.call('manual', 'inspect')
        prior = self.p/'checkpoint_research.json'
        prior.rename(self.p/'backup')
        with self.assertRaisesRegex(ValueError, 'research'):
            self.call('manual', 'confirm', stamp=pending['stamp'])
        (self.p/'backup').rename(prior)
        self.assertEqual(self.call('manual', 'inspect')['stamp'], pending['stamp'])
        with self.assertRaises(ValueError):
            self.call('auto', 'auto')
        with self.assertRaises(ValueError):
            self.call('manual', 'auto')
        with self.assertRaises(ValueError):
            self.call('manual', 'confirm', stamp='wrong')
        with self.assertRaises(ValueError):
            self.call('manual', 'confirm', stamp=pending['stamp'], review='changed')
        artifact = self.p/'artifacts/proposal_packet.json'
        packet = json.loads(artifact.read_text())
        packet['cost_estimate']['total_estimated_usd'] += 1
        self.a.write(artifact, self.a.encode(packet))
        with self.assertRaisesRegex(ValueError, '变化'):
            self.call('manual', 'confirm', stamp=pending['stamp'])
        self.assertFalse(json.loads((self.p/'checkpoint_proposal.json').read_text())['human_approved'])


if __name__ == '__main__':
    unittest.main()
