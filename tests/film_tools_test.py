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


class PacketSize(unittest.TestCase):
    def test_revisions_cannot_reuse_an_old_approval(self):
        with tempfile.TemporaryDirectory() as t:
            p=Path(t)
            (p/'artifacts').mkdir()
            f=p/'artifacts/script.json'
            record={'status':'completed','artifacts':{'script':{'v':1}}}
            f.write_text('{"v":1}')
            self.assertIsNone(stagekit.revision_notice(p,'script',record))
            f.write_text('{"v":2}')
            result=stagekit.revision_notice(p,'script',record)
            self.assertFalse(result['written'])
            self.assertEqual(result['status'],'revision_required')
            self.assertEqual(record['artifacts']['script']['v'],1)
            self.assertEqual(json.loads(f.read_text()),{'v':2})

    def test_slot_metadata_excludes_dialogue_and_preserves_source(self):
        with tempfile.TemporaryDirectory() as t:
            p = Path(t)
            (p/'artifacts').mkdir()
            self.assertEqual(stagekit.script_windows(p), [])
            raw=json.dumps({'sections':[dict(id='row1',start_seconds=0.123,end_seconds=1.908,text='private')]})
            f=p/'artifacts/script.json'
            f.write_text(raw)
            self.assertEqual(stagekit.script_windows(p),[dict(id='row1',startMs=120,endMs=1910)])
            self.assertEqual(raw,f.read_text())

    def test_utf8_budget_keeps_json_intact_and_links_large_sources(self):
        stage = dict(guide='需' * 9000, skill='skills/example.md',
                     contracts={'small':{'type':'object'}, 'big':{'enum':['图' * 14500]}})
        report = dict(paper={'text':'x'*2300}, first_stage=stage)
        stagekit.fit_packet(stage, report)
        self.assertNotIn('guide',stage)
        self.assertEqual(stage['read_skill'],stage['skill'])
        self.assertEqual(stage['schema_files'],{'big':'schemas/artifacts/big.schema.json'})
        self.assertIn('small',stage['contracts'])
        self.assertLess(len(json.dumps(report,ensure_ascii=False).encode()),44000)

    def test_small_packets_remain_inline(self):
        stage=dict(guide='short',skill='skills/example.md',contracts={'abc':{}})
        initial=stage.copy()
        stagekit.fit_packet(stage)
        self.assertEqual(stage,initial)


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
            with patch.dict(os.environ, npm_config_prefix=str(root / 'tools')):
                self.assertFalse(run()['cached'])
                self.assertTrue(run()['cached'])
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
        from copy import deepcopy
        changed = deepcopy(m)
        stages = stagekit.stage_contract(changed)
        self.assertEqual(stages['assets']['inputs'], {'scene_plan':'scene_plan', 'script':'script'})
        self.assertEqual(stages['compose']['primary'], 'render_report')
        changed['stages'].insert(1, dict(name='extra', produces=['new_brief'],
                                        required_artifacts_in=['research_brief'], human_approval_default=True))
        changed['stages'][2]['required_artifacts_in'].append('new_brief')
        updated = stagekit.stage_contract(changed)
        self.assertEqual(list(updated)[1], 'extra')
        self.assertTrue(updated['extra']['gated'])
        self.assertEqual(updated['proposal']['inputs']['new_brief'], 'extra')
        changed['stages'][1]['produces'] = []
        with self.assertRaisesRegex(ValueError, 'new_brief'):
            stagekit.stage_contract(changed)
        row = stagekit.stage_info(Path(ROOT), m, 'script', 'script', True)
        self.assertIn('script', row['produces'])
        self.assertTrue(row['human_approval_default'])
        self.assertIn('measured', json.dumps(row['schema']))
        self.assertIn('guide', row)
        self.assertNotIn('guide', stagekit.stage_info(Path(ROOT), m, 'research'))
        with self.assertRaises(ValueError):
            stagekit.stage_info(Path(ROOT), m, '../', 'script')


class JsonPatch(unittest.TestCase):
    def test_only_named_extra_draft_keys_can_be_removed(self):
        from film_artifacts import problems, edit
        item = dict(type='object', properties={'keep':{}, 'note':{}}, additionalProperties=False)
        schema = dict(type='object', properties={'rows':dict(type='array', items=item)})
        doc = {'rows':[{'keep':1, 'a/b~':2, 'extra':3}, {'keep':4, 'a/b~':5}]}
        issues,_ = problems(schema, doc)
        paths = [i['path'] for i in issues if i.get('removable')]
        self.assertEqual(paths, ['/rows/0/a~1b~0','/rows/0/extra','/rows/1/a~1b~0'])
        drop = dict(path=paths[0], remove=True)
        with self.assertRaises(ValueError):
            edit(doc, schema, [drop])
        for bad in (dict(drop, remove=1), dict(drop, remove=False), dict(drop, value=None),
                    dict(issue=1, remove=True), dict(path='/rows/0/keep', remove=True),
                    dict(path='/rows/0', remove=True), dict(path='/rows/2/extra', remove=True)):
            with self.assertRaises(ValueError):
                edit(doc, schema, [bad], draft=True)
        for conflict in (drop, dict(path='/rows/0', value={})):
            with self.assertRaises(ValueError):
                edit(doc, schema, [drop,conflict], draft=True)
        self.assertEqual(doc['rows'][0], {'keep':1, 'a/b~':2, 'extra':3})
        edit(doc, schema, [dict(path=p, remove=True) for p in paths]+
             [dict(path='/rows/0/note', value=None)], draft=True)
        self.assertEqual(doc, {'rows':[{'keep':1,'note':None},{'keep':4}]})
        self.assertFalse(problems(schema,doc)[0])

    def test_never_guess_removals_for_pattern_keys_or_typed_additions(self):
        from film_artifacts import problems
        for schema in (dict(patternProperties={'^ok':{}}, additionalProperties=False),
                       dict(additionalProperties={'type':'string'})):
            issues,_ = problems(schema, {'ok1':0,'bad':1})
            self.assertTrue(issues)
            self.assertFalse(any(i.get('removable') for i in issues))

    def test_required_item_keys_are_explicit_and_patchable(self):
        from film_artifacts import problems, edit
        schema = {'type':'object','required':['rows'],
            'properties':{'rows':{'type':'array','items':{'type':'object',
                'required':['start_seconds','end_seconds','x/y~z']}}}}
        doc = {'rows':[{},{}]}
        index = stagekit.field_index({'sample':schema})
        self.assertEqual(index['sample.rows[]'],['start_seconds','end_seconds','x/y~z'])
        issues,_ = problems(schema,doc)
        self.assertEqual(len(issues),6)
        self.assertEqual(issues[-1]['path'],'/rows/1/x~1y~0z')
        self.assertEqual(doc['rows'],[{},{}])
        edit(doc,schema,[dict(path=i['path'],value=j) for j,i in enumerate(issues)])
        self.assertFalse(problems(schema,doc)[0])
        self.assertEqual(doc['rows'][1]['x/y~z'],5)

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
            extra = submit(revision=ok['revision'], changes=[dict(path='/sections/0/typo', value=5)])
            self.assertTrue(extra['draft'])
            self.assertTrue(extra['issues'][0]['removable'])
            self.assertIn('remove', extra['action'])
            remove = [dict(path=extra['issues'][0]['path'], remove=True)]
            self.assertTrue(submit(revision=ok['revision'], changes=remove)['conflict'])
            with self.assertRaises(ValueError):
                submit(revision=extra['revision'], changes=[dict(path='/sections/0/text', remove=True)])
            self.assertEqual(dest.read_bytes(), old)
            ok = submit(revision=extra['revision'], changes=remove)
            self.assertTrue(ok['validated'])
            self.assertEqual(dest.read_bytes(), old)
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

    def test_interrupted_publish_retains_all_blocks_but_never_authorizes_old_html(self):
        from film_assemble import assemble, pending, write
        for first in (True, False):
            for after in (True, False):
                with self.subTest(first=first, after=after), tempfile.TemporaryDirectory() as d:
                    p = Path(d).resolve()
                    index, state = p/'hyperframes/index.html', p/'.film-drafts/assembly.json'
                    rev = None if first else assemble(p, dict(blocks=[dict(id='a',source='old')]))['revision']
                    stage = assemble(p, dict(revision=rev, draft=True, blocks=[dict(id='a',source='new')]))

                    def interrupt(path, data):
                        if path != index or after:
                            write(path, data)
                        if path == index:
                            raise SystemExit

                    edit = dict(revision=stage['revision'], blocks=[dict(id='b',source='{{0}}',rows=[['!']])])
                    with patch('film_assemble.write', interrupt), self.assertRaises(SystemExit):
                        assemble(p, edit)
                    self.assertTrue(pending(p, verify=True))
                    self.assertEqual(index.read_bytes() if index.exists() else None,
                                     b'new!' if after else (None if first else b'old'))
                    saved = state.read_bytes()
                    conflict = assemble(p, edit)
                    self.assertTrue(conflict['conflict'])
                    self.assertEqual(state.read_bytes(), saved)
                    # A checked revision is enough: no need to regenerate any blocks.
                    finish = dict(revision=conflict['revision'], blocks=[])
                    if after:
                        index.write_bytes(b'manual')
                        with self.assertRaises(ValueError):
                            assemble(p, finish)
                        self.assertEqual((index.read_bytes(), state.read_bytes()), (b'manual', saved))
                        index.write_bytes(b'new!')
                    self.assertFalse(assemble(p, finish)['draft'])
                    self.assertEqual(index.read_bytes(), b'new!')
                    self.assertFalse(pending(p, verify=True))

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


def brief():
    existing = [dict(title='T', source='QA', angle='Test', what_it_covers='A') for _ in range(3)]
    return dict(version='1.0', topic='QA', research_date='2026-01-01',
                landscape=dict(existing_content=existing, saturated_angles=['x'], underserved_gaps=['y']),
                data_points=[dict(claim='x', source_url='https://example.org/', credibility='primary_source')]*3,
                audience_insights=dict(common_questions=['a','b','c'], misconceptions=[], knowledge_level='x'),
                angles_discovered=[dict(name='x', hook='x', type='evergreen', why_now='test')]*3,
                sources=[dict(url='https://example.org/', title='x', used_for='testing')]*5)


class Checks(unittest.TestCase):
    def test_only_direct_posix_render_uses_cooperative_timeout(self):
        from subprocess import CompletedProcess
        with patch.dict(os.environ, FILM_ENGINE_ROOT=ROOT or str(ADAPTER),
                        FILM_HYPERFRAMES='cli.mjs',FILM_NODE='node',FILM_NATIVE=''), \
                patch.object(sys, 'path', [str(ADAPTER.parents[1]/'host'),*sys.path]):
            import workflow, native_render
            done = CompletedProcess([],0,'report','warning')
            with patch.object(native_render,'run_posix_render',return_value=done) as render, \
                    patch.object(workflow.subprocess,'run',return_value=done) as regular:
                cli = workflow.BIN/'hyperframes'
                for command in ([cli,'lint','.'],[cli,'validate','.'],[workflow.BIN/'ffmpeg','render']):
                    workflow.run(command)
                render.assert_not_called()
                self.assertEqual(regular.call_count,3)
                self.assertEqual(workflow.run([cli,'render','.'],620),('report','warning'))
                if os.name=='posix':
                    self.assertEqual(render.call_args.args[0],['node','cli.mjs','render','.'])
                    self.assertEqual(render.call_args.kwargs['timeout'],620)
                    self.assertEqual(regular.call_count,3)
                else:
                    render.assert_not_called()
                    self.assertEqual(regular.call_count,4)
                # A plugin upgrade must not break a desktop without this helper.
                regular.reset_mock()
                with patch.dict(sys.modules, native_render=None):
                    self.assertEqual(workflow.run([cli,'render','.'],620),('report','warning'))
                self.assertEqual(regular.call_args.kwargs['timeout'],620)

    def test_failed_hyperframes_checks_keep_report_and_runtime_error(self):
        from subprocess import CompletedProcess
        with patch.dict(os.environ,FILM_ENGINE_ROOT=ROOT or str(ADAPTER)):
            import workflow
        out = 'first finding\n'+'长'*2400+'\nlast finding'
        err = 'warning '*500+'runtime failure'
        result = CompletedProcess([],1,out,err)
        with patch.dict(os.environ,FILM_NATIVE='',FILM_HYPERFRAMES='cli.mjs',FILM_NODE='node'), \
                patch.object(workflow.subprocess,'run',return_value=result):
            for action in ('lint','validate'):
                with self.subTest(action=action):
                    with self.assertRaises(ValueError) as exc:
                        workflow.run([workflow.BIN/'hyperframes',action,'.'])
                    message = str(exc.exception)
                    self.assertLessEqual(len(message),1000)
                    for part in (action,'first finding','last finding','runtime failure'):
                        self.assertIn(part,message)
            # Do not expose stdout for unrelated tools, or rewrite successful reports.
            with self.assertRaises(ValueError) as exc:
                workflow.run([workflow.BIN/'ffprobe','-v','error'])
            self.assertNotIn('finding',str(exc.exception))
            result.returncode = 0
            self.assertEqual(workflow.run([workflow.BIN/'hyperframes','validate','.']),(out,err))

    def test_preview_ranges(self):
        with patch.dict(os.environ, {'FILM_ENGINE_ROOT':ROOT or str(ADAPTER)}):
            from workflow import preview_times
        self.assertEqual(preview_times([1.05,0,0.4],2), '0,0.4,1.05')
        self.assertEqual(preview_times([-0.0,1000.001,1000.002],1200), '0,1000.001,1000.002')
        for points in ([], [0]*25, [True], [1,1], [-1], [2], [float('nan')]):
            with self.assertRaises(ValueError):
                preview_times(points,2)

    def test_preview_checks_slots_and_reuses_frames_when_grid_is_incomplete(self):
        with patch.dict(os.environ, {'FILM_ENGINE_ROOT':ROOT or str(ADAPTER)}):
            import workflow
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp).resolve()
            p = root/'projects'/'demo'
            (p/'hyperframes').mkdir(parents=True)
            (p/'hyperframes/index.html').write_bytes(b'fixture')
            args = dict(times=[9.125, *range(9)], duration=10)
            def check(last, pages):
                def run(cmd, *rest):
                    if cmd[1] == 'snapshot':
                        folder = cmd[-1]
                        for i, point in enumerate([*range(9), last]):
                            (folder/f'frame-{i:02d}-at-{point}s.png').write_bytes(b'frame')
                        for page in pages:
                            (folder/f'contact-sheet-{page}.jpg').write_bytes(b'grid')
                    return 'ok', ''
                with patch.multiple(workflow, ROOT=root, BASE=p.parent, run=run):
                    return workflow.preview(args,p)
            for last in (0,9.25):
                with self.assertRaisesRegex(ValueError,'抽帧'):
                    check(last,[1,2])
            self.assertNotIn('extra_frames',check(9.125,[1,2]))
            for pages, missing in [([1],slice(9,None)),([2],slice(9)),([],slice(None))]:
                result = check(9.125,pages)
                self.assertEqual(len(result['sheets']),len(pages))
                self.assertEqual(result['extra_frames'],result['frames'][missing])
                self.assertIn('extra_frames',result['next'])

    @unittest.skipUnless(ROOT, 'requires local OpenMontage')
    def test_native_checkpoint_does_not_approve_or_overwrite(self):
        from lib.checkpoint import init_project, read_checkpoint
        from film_artifacts import save
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            for manual in (True, False):
                project = root / ('test-' + str(int(manual)))
                flow = 'animated-explainer'
                init_project(project.name, title='test', pipeline_type=flow, pipeline_dir=root)
                (project/'.dsh-openmontage').write_text(flow)
                a = dict(stage='research', review='QA checks', manual=manual)
                with self.assertRaises(ValueError):
                    stagekit.checkpoint(project, a)
                with self.assertRaises(ValueError):
                    stagekit.checkpoint(project, dict(a, human_approved=True))
                result = save(project, dict(artifact='research_brief', data=brief()))
                self.assertTrue(result['saved'], result)
                if manual:
                    cp = stagekit.checkpoint(project, a)
                else:
                    saved = stagekit.persist(Path(ROOT),project,dict(artifact='research_brief',
                        data=brief(),revision=result['revision'],review='QA checks'),False)
                    cp = saved['checkpoint']
                    self.assertEqual(cp['next_stage']['name'],'proposal')
                    self.assertIn('decision_log',cp['next_stage']['contracts'])
                    self.assertEqual(cp['next_stage']['save_order'],['decision_log','proposal_packet'])
                    self.assertEqual(cp['next_stage']['submit_review_with'],'proposal_packet')
                    self.assertIn('pending',cp['next_stage']['submission_rule'])
                self.assertTrue(cp['written'])
                self.assertEqual(cp['status'], 'awaiting_human' if manual else 'completed')
                prev = read_checkpoint(root, project.name, 'research')
                self.assertFalse(prev['human_approved'])
                self.assertFalse(stagekit.checkpoint(project, dict(a, manual=False))['written'])
                self.assertEqual(read_checkpoint(root, project.name, 'research'), prev)
                self.assertFalse((project / project.name).exists())
                if manual:
                    with self.assertRaisesRegex(ValueError, '上游'):
                        stagekit.checkpoint(project, dict(a, stage='proposal'))


if __name__ == '__main__':
    unittest.main()
