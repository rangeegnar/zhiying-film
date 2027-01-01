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

    def check_proposal_repair(self, mode, packet, saved, proposal):
        from schemas.artifacts import load_schema
        def categories(schema):
            return schema['properties']['decisions']['items']['properties']['category']['enum']

        s = self.a.stagekit
        native = categories(load_schema('decision_log'))
        allowed = [c for c in native if c != 'approval_policy']
        self.assertIn('approval_policy', native)
        self.assertEqual(categories(packet['contracts']['decision_log']), allowed)
        fields = packet['contracts']['proposal_packet']['properties']
        self.assertEqual(set(fields['approval']['properties']), {'status'})
        self.assertIn('render_runtime', fields['production_plan']['required'])
        self.assertIn('user_notes', load_schema('proposal_packet')['properties']['approval']['properties'])
        args = (Path(ROOT), s.manifest_for(self.p), 'proposal', 'decision_log')
        self.assertEqual(categories(s.stage_info(*args, project=self.p)['schema']), allowed)
        self.assertEqual(categories(s.stage_info(*args)['schema']), native)
        self.assertIn('approval_policy', categories(load_schema('decision_log')))
        policy = (self.p/'decision_log.json').read_bytes()
        log = self.p/'artifacts/decision_log.json'
        original = log.read_bytes()
        gate = self.p/'checkpoint_proposal.json'

        def change(key, prev, path, value):
            return s.persist(Path(ROOT), self.p, dict(artifact=key, revision=prev['revision'],
                changes=[dict(path=path, value=value)], review='QA'), True)

        def blocked(result, path):
            self.assertFalse(result['saved'])
            self.assertTrue(result['draft'])
            self.assertIn(path, [issue['path'] for issue in result['issues']])
            self.assertNotIn('checkpoint', result)
            self.assertFalse(gate.exists())
            self.assertEqual((self.p/'decision_log.json').read_bytes(), policy)

        row = dict(self.a.policy(self.p, mode), decision_id='qa', user_approved=False)
        bad = change('decision_log', saved, '/decisions', [row])
        blocked(bad, '/decisions/0/category')
        bad = change('decision_log', bad, '/decisions/0/category', 'unknown')
        self.assertEqual(bad['issues'][0]['allowed'], allowed)
        row.update(category='concept_selection', decision_id='film-mode-qa')
        bad = change('decision_log', bad, '/decisions/0', row)
        blocked(bad, '/decisions/0/decision_id')
        self.assertEqual(log.read_bytes(), original)
        self.assertTrue(change('decision_log', bad, '/decisions', [])['saved'])

        runtime = proposal['production_plan'].pop('render_runtime')
        bad = self.save('proposal_packet', proposal)
        blocked(bad, '/production_plan/render_runtime')
        pending = change('proposal_packet', bad, '/approval/user_notes', 'QA')
        blocked(pending, '/approval')
        pending = change('proposal_packet', pending, '/approval', {'status':'pending'})
        blocked(pending, '/production_plan/render_runtime')
        def estimate(total, verdict):
            item = dict(tool='mock', operation='offline', estimated_usd=total)
            return dict(total_estimated_usd=total, budget_cap_usd=1, line_items=[item], budget_verdict=verdict)

        pending = change('proposal_packet', pending, '/cost_estimate', estimate(2, 'over_budget'))
        blocked(pending, '/cost_estimate')
        pending = change('proposal_packet', pending, '/production_plan/render_runtime', runtime)
        blocked(pending, '/cost_estimate')
        pending = change('proposal_packet', pending, '/cost_estimate/budget_verdict', 'within_budget')
        blocked(pending, '/cost_estimate')
        # Older, schema-valid files must not be copied into the native log.
        log.write_bytes(policy)
        result = change('proposal_packet', pending, '/cost_estimate', estimate(1, 'within_budget'))
        self.assertTrue(result['saved'])
        self.assertFalse(result['checkpoint']['written'])
        self.assertIn('decision_log', result['checkpoint']['reason'])
        self.assertFalse(gate.exists())
        self.assertEqual((self.p/'decision_log.json').read_bytes(), policy)
        self.assertTrue(change('decision_log', result['checkpoint'], '/decisions', [])['saved'])
        self.assertEqual(log.read_bytes(), original)
        packet = self.p/'artifacts/proposal_packet.json'
        valid = packet.read_bytes()
        old = dict(json.loads(valid), cost_estimate=estimate(2, 'within_budget'))
        packet.write_bytes(self.a.encode(old))
        rejected = s.checkpoint(self.p, dict(stage='proposal', review='QA'))
        self.assertFalse(rejected['written'])
        self.assertIn('预算', rejected['reason'])
        self.assertFalse(gate.exists())
        packet.write_bytes(valid)
        return s.checkpoint(self.p, dict(stage='proposal', review='QA'))

    def prepare(self, mode, *, repair=False):
        init = self.call(mode, 'init')
        self.assertEqual(init['stages']['proposal']['primary'], 'proposal_packet')
        self.assertTrue(init['stages']['proposal']['gated'])
        self.assertFalse(init['stages']['research']['gated'])
        research = self.save('research_brief')['checkpoint']
        self.assertEqual(research['status'], 'completed')
        creative = dict(version='1.0', project_id=self.p.name, decisions=[])
        saved = self.save('decision_log', creative, None)
        self.assertTrue(saved['saved'])
        proposal = self.sample('proposal_packet')
        proposal['approval'] = {'status':'pending'}
        proposal['cost_estimate'].update(total_estimated_usd=0, line_items=[])
        cp = (self.check_proposal_repair(mode, research['next_stage'], saved, proposal)
              if repair else self.save('proposal_packet', proposal)['checkpoint'])
        self.assertEqual(cp['status'], 'awaiting_human')

    def complete(self, mode, stage, **kw):
        if mode == 'manual':
            pending = self.call(mode, 'inspect', stage, **kw)
            self.assertEqual(json.loads((self.p/f'checkpoint_{stage}.json').read_text())['status'], 'awaiting_human')
            if stage == 'compose':
                path = self.p/'checkpoint_compose.json'
                before = path.read_bytes()
                edits = self.p/'artifacts/edit_decisions.json'
                original = edits.read_bytes()
                self.a.stagekit.persist(Path(ROOT),self.p,dict(artifact='edit_decisions',
                    revision=self.a.digest(original),changes=[dict(path='/cuts/0/out_seconds',value=7)]),True)
                with self.assertRaisesRegex(ValueError,'edit'):
                    self.call(mode,'confirm',stage,stamp=pending['stamp'],**kw)
                self.assertEqual(path.read_bytes(),before)
                restored = self.a.stagekit.persist(Path(ROOT),self.p,dict(artifact='edit_decisions',
                    revision=self.a.digest(edits.read_bytes()),data=json.loads(original)),False)
                self.assertTrue(restored['saved'])
            result = self.call(mode, 'confirm', stage, stamp=pending['stamp'], **kw)
        else:
            result = self.call(mode, 'auto', stage, **kw)
        self.assertEqual(result['status'], 'completed')
        cp = json.loads((self.p/f'checkpoint_{stage}.json').read_text())
        self.assertEqual(cp['metadata']['film_approval']['mode'], mode)
        self.assertTrue(cp['human_approved'])
        self.assertTrue(cp['review']['summary'])
        return result

    def revise_before_scenes(self, mode, receipt):
        path = self.p / 'checkpoint_script.json'
        old = path.read_bytes()
        args = dict(artifact='script', review='Timing QA',
                    revision=self.a.digest((self.p/'artifacts/script.json').read_bytes()),
                    changes=[dict(path='/title', value='QA revision')])
        saved = self.a.stagekit.persist(Path(ROOT), self.p, args, True)
        self.assertEqual(saved['checkpoint']['status'], 'revision_required')
        self.assertEqual(old, path.read_bytes())
        update = dict(review=args['review'], previous=receipt['scriptStamp'], revision=saved['revision'], voice=True)
        self.assertEqual(update['previous'], self.a.digest(old))
        op = 'inspect' if mode == 'manual' else 'auto'
        for bad in [dict(previous='other'),dict(revision='other'),dict(review=' ')]:
            with self.assertRaises(ValueError):
                self.call(mode, op, 'script', **(update | bad))
            self.assertEqual(old, path.read_bytes())
        if mode == 'manual':
            pending = self.call(mode, op, 'script', **update)
            self.assertEqual(json.loads(path.read_bytes())['status'], 'awaiting_human')
            with self.assertRaises(ValueError):
                self.call(mode, 'confirm', 'script', **update, stamp=update['previous'])
            self.assertFalse(json.loads(path.read_bytes())['human_approved'])
            result = self.call(mode, 'confirm', 'script', **update, stamp=pending['stamp'])
        else:
            result = self.call(mode, op, 'script', **update)
        self.assertEqual(result['scriptStamp'], self.a.digest(path.read_bytes()))
        sections = json.loads(path.read_bytes())['artifacts']['script']['sections']
        self.assertEqual(result['voiceSlots'], [
            dict(id=s['id'], startMs=round(s['start_seconds']*100)*10,
                 endMs=round(s['end_seconds']*100)*10, text=s['text'].strip()) for s in sections])
        self.assertNotEqual(update['previous'], result['scriptStamp'])
        self.assertTrue(any(f.read_bytes() == old for f in (self.p/'history').glob('checkpoint_script_*.json')))
        self.assertEqual(json.loads(path.read_bytes())['review']['summary'], args['review'])
        self.assertFalse(self.a.stagekit.stale_reviews(self.p))
        with self.assertRaises(ValueError):
            self.call(mode, op, 'script', **update)

    def flow(self, mode):
        self.prepare(mode, repair=True)
        # A matching legacy snapshot is not sufficient if its own cap was exceeded.
        path = self.p/'artifacts/proposal_packet.json'
        original = path.read_bytes()
        packet = json.loads(original)
        packet['cost_estimate']['budget_cap_usd'] = 0
        snapshot = json.loads((self.p/'checkpoint_proposal.json').read_bytes())
        snapshot['artifacts']['proposal_packet']['cost_estimate'] = packet['cost_estimate']
        path.write_bytes(self.a.encode(packet))
        with self.assertRaisesRegex(ValueError, '预算'):
            self.a.verify_snapshot(self.p, snapshot)
        path.write_bytes(original)
        self.complete(mode, 'proposal')
        doc = json.loads((self.p/'artifacts/proposal_packet.json').read_text())
        self.assertEqual(doc['approval']['status'], 'approved')
        self.assertNotIn('approved_budget_usd', doc['approval'])
        for stage, name in [('script','script'),('scene_plan','scene_plan'),('assets','asset_manifest')]:
            data = self.sample(name)
            if stage == 'scene_plan':
                data['scenes'][0]['description'] = 'Compare Table 2 with the baseline.'
            result = self.save(name,data)
            self.assertEqual(result['checkpoint']['status'], 'awaiting_human')
            kw = {}
            if stage == 'scene_plan':
                with self.assertRaisesRegex(ValueError, '脚本检查点'):
                    self.call(mode, 'inspect' if mode=='manual' else 'auto', stage, scriptStamp=receipt['scriptStamp'])
                kw['scriptStamp'] = self.a.digest((self.p/'checkpoint_script.json').read_bytes())
                # The native sample covers 10 seconds. A longer target is valid
                # for free composition but cannot use the quick draft path.
                kw['duration'] = 11 if mode == 'manual' else 10
                kw['paperRefs'] = {'Table 2':dict(id='f1-'+'a'*16+'-03',page=2,mentions=[])}
            receipt = self.complete(mode, stage, **kw)
            if stage == 'scene_plan':
                self.assertEqual(receipt.get('draftTimingMismatch', False), mode == 'manual')
                self.assertEqual('shot.figure' in receipt['action'], mode == 'auto')
                if mode == 'manual':
                    self.assertIn('openmontage_draft', receipt['action'])
                    self.assertIn('完整初稿', receipt['action'])
                self.assertNotIn('draftTimingMismatch', (self.p/'checkpoint_scene_plan.json').read_text())
                self.assertEqual(receipt['paperSources'],[
                    dict(source='Table 2',page=2,figure='f1-'+'a'*16+'-03',shots=[1])])
                self.assertNotIn('paperSources',(self.p/'checkpoint_scene_plan.json').read_text())
            else:
                self.assertNotIn('paperSources',receipt)
            if stage == 'script':
                self.assertIn('openmontage_draft', receipt['next_stage']['draft_hint'])
                self.revise_before_scenes(mode, receipt)
        edits = dict(self.sample('edit_decisions'), render_runtime='remotion')
        self.assertEqual(self.save('edit_decisions', edits)['checkpoint']['status'], 'completed')
        self.delivery_revisions(mode)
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
        if mode == 'manual':
            review['output_path'] = str(self.a.ROOT / self.movie)
        self.a.write(self.p/'artifacts/final_review.json', self.a.encode(review))
        receipt = self.complete(mode, 'compose', **kw)
        self.assertEqual(receipt['file'], self.movie)
        self.assertFalse((self.p/'checkpoint_publish.json').exists())
        log = json.loads((self.p/'decision_log.json').read_text())
        self.assertEqual([d['selected'] for d in log['decisions'] if d['category']=='approval_policy'], [mode])

    def delivery_revisions(self, mode):
        s = self.a.stagekit
        for stage, name, field, value in [
                ('scene_plan','scene_plan','/scenes/0/description','Different scene'),
                ('assets','asset_manifest','/assets/0/path','assets/other.mp4'),
                ('edit','edit_decisions','/cuts/0/out_seconds',6)]:
            doc = self.p/'artifacts'/(name+'.json')
            before = doc.read_bytes()
            cp = self.p/('checkpoint_'+stage+'.json')
            original = cp.read_bytes()
            changed = s.persist(Path(ROOT),self.p,dict(artifact=name,revision=self.a.digest(before),
                changes=[dict(path=field,value=value)],review='new QA'),True)
            self.assertTrue(changed['saved'])
            self.assertEqual(changed['checkpoint']['status'],'revision_required')
            self.assertEqual(s.checkpoint(self.p,dict(stage=stage,review='new QA'))['status'],'revision_required')
            with self.assertRaisesRegex(ValueError,stage):
                self.call(mode,'inspect' if mode=='manual' else 'auto','compose',movie=self.movie)
            for op in ('assemble','preview','render'):
                with self.assertRaisesRegex(ValueError,stage):
                    s.require_delivery(self.p,op)
            self.assertFalse((self.p/'checkpoint_compose.json').exists())
            restored = s.persist(Path(ROOT),self.p,dict(artifact=name,revision=changed['revision'],
                data=json.loads(before)),False)
            self.assertTrue(restored['saved'])
            s.require_delivery(self.p,'render')
            self.assertEqual(cp.read_bytes(),original)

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
        with self.assertRaisesRegex(ValueError, '下游'):
            self.call('auto','auto','script', previous=self.a.digest(saved[self.p/'checkpoint_script.json']),
                      revision=self.a.digest((self.p/'artifacts/script.json').read_bytes()))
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
