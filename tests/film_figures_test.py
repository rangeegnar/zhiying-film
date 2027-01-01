"""Geometry and file contracts; no native engine or private PDF required."""
from base64 import b64decode
import json
from pathlib import Path, PureWindowsPath
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'plugins/dsh-openmontage'))
import film_figures as figures


class Candidates(unittest.TestCase):
    def test_two_columns_keep_own_captions_axes_and_bounds(self):
        marks = [('fill-image', (20, 55, 260, 190)),
                 ('stroke-path', (340, 45, 340, 190)),
                 ('stroke-path', (340, 190, 580, 190)),
                 ('stroke-path', (350, 70, 570, 155)),
                 ('fill-image', (0, 0, 28, 26))]
        text = [(20, 203, 230, 221, 'Fig. 1. First', 0, 0),
                (320, 193, 359, 201, '0 ms', 1, 0),
                (315, 216, 561, 235, '图 2：结果', 2, 0)]
        left, right = figures.regions(600, 800, marks, text)
        self.assertEqual(left['caption'], 'Fig. 1. First')
        self.assertEqual(right['caption'], '图 2：结果')
        self.assertLess(right['bbox'][0], 320)
        self.assertGreater(right['bbox'][3], 201)
        self.assertLess(right['bbox'][3], 216)
        self.assertEqual([left['kind'], right['kind']], ['image', 'vector'])

    def test_not_a_page_background_or_a_link(self):
        self.assertEqual(figures.regions(600, 800, [
            ('fill-path', (0, 0, 600, 800)), ('fill-text', (2, 10, 440, 80)),
            ('fill-image', (15, 10, 20, 13))], []), [])
        item, = figures.regions(600, 800, [('fill-image', (0, 0, 600, 800))], [])
        self.assertEqual(item['kind'], 'page')
        self.assertFalse(item['caption'])
        self.assertEqual(item['bbox'], [0, 0, 600, 800])

    def test_caption_can_be_above_and_is_not_a_filename(self):
        item, = figures.regions(400, 640, [('fill-image', (42, 140, 310, 325))],
                                [(44, 105, 290, 121, 'Figure 3. ../example', 0, 0)])
        self.assertEqual(item['caption'], 'Figure 3. ../example')
        self.assertGreater(item['bbox'][1], 121)


class References(unittest.TestCase):
    def test_table_between_a_figure_and_its_own_caption_is_not_a_second_figure(self):
        marks = [('fill-path',(340,145,520,275)),('stroke-path',(346,335,516,426))]
        text = [(314,289,540,312,'Figure 5: Trend',0,0),
                (314,438,540,460,'Table 1: Limits',1,0)]
        plot, grid = figures.regions(600,800,marks,text)
        self.assertEqual([plot['caption'],grid['caption']],['Figure 5: Trend','Table 1: Limits'])
        self.assertLess(grid['bbox'][3],438)
        rows = [dict(id=str(i),page=i,caption=c) for i,c in enumerate(
            ('Figure 1: Intro',plot['caption'],grid['caption'],'表 10：对照','表三：结果'),1)]
        refs = figures.numbered(rows)
        self.assertEqual(set(refs),{'1','5','Table 1','Table 10','Table 三'})
        figures.note_mentions(refs, 'Table 1: Caption\nSee Table 10 and FIG. 1. 参见表三。',6)
        figures.note_mentions(refs, 'stable 1, 表 1(a), Table 1–2, Table 1a, see TABLE 1.',7)
        self.assertEqual({k:v['mentions'] for k,v in refs.items()},
                         {'1':[6],'5':[],'Table 1':[7],'Table 10':[6],'Table 三':[6]})
        refs = figures.numbered(rows+[dict(id='6',page=6,caption='表1：重号')])
        self.assertNotIn('Table 1',refs)
        self.assertEqual(refs['1']['id'],'1')

    def test_chinese_measurements_do_not_introduce_table_references(self):
        refs = figures.numbered([dict(id='a',page=1,caption='图1：趋势'),
                                 dict(id='b',page=2,caption='表1：总量')])
        plain = '每个点代表1个样本，图表 1 只作示意。'
        mixed = '按图1讲解。每格代表 1 万人。'
        explicit = ('参见表1','见表 1','See Table 1.')
        for page,text in enumerate((plain,mixed,*explicit),3):
            figures.note_mentions(refs,text,page)
        self.assertEqual(refs['1']['mentions'],[4])
        self.assertEqual(refs['Table 1']['mentions'],[5,6,7])
        self.assertEqual(figures.scene_sources([dict(description=plain)],refs),[])
        rows = figures.scene_sources([dict(description=mixed),dict(overlay_notes=explicit[0]),
                                      dict(information_role='参见表1(a)，图表1，表 10')],refs)
        self.assertEqual(rows,[dict(source='Figure 1',page=1,figure='a',shots=[1]),
                               dict(source='Table 1',page=2,figure='b',shots=[2])])

    def test_scene_candidates_are_explicit_grouped_and_do_not_echo_project_text(self):
        chart, grid = ('f1-'+'1'*16+suffix for suffix in ('-01','-02'))
        refs = figures.numbered([dict(id=chart,page=3,caption='Fig. 1: PRIVATE'),
                                 dict(id=grid,page=7,caption='Table 1: SECRET')])
        scenes = [dict(description='PRIVATE 表1',overlay_notes='Table 1'),
                  dict(information_role='Fig. 1, Figure 10, Table 1(a)'),
                  dict(description='see Fig. 1.1',required_assets=['表 1']),
                  dict(id='Figure 1',description='No reference',overlay_notes=None)]
        self.assertEqual(figures.scene_sources(scenes,refs),[
            dict(source='Table 1',page=7,figure=grid,shots=[1,3]),
            dict(source='Figure 1',page=3,figure=chart,shots=[2])])
        self.assertEqual(figures.scene_sources(scenes,{}),[])
        self.assertEqual(figures.scene_sources([{}],refs),[])

    def test_inline_mentions_are_exact_bounded_and_not_source_text(self):
        entries = [dict(id=str(i),page=i,caption=caption) for i,caption in enumerate([
            'Figure 1. Signal', 'Fig. 10: Rate', 'Figure S1. Other', '图 2-1：波形',
            '图三：对比', 'Figure 5(a): Detail', '', 'Figure 1.2: Separate'],1)]
        refs = figures.numbered(entries)
        self.assertEqual(set(refs), {'1','10','S1','2-1','三','1.2'})
        figures.note_mentions(refs, '   Figure 1. Signal\n见图10，另见图三。See Fig. 10 and Fig. S1.', 1)
        figures.note_mentions(refs, 'config 1; see Fig. 100, Fig. 1a, 图 1(b), Figure S12, Fig. 1.21, Fig. 1–3.', 2)
        figures.note_mentions(refs, 'x'*(24000-len(' Fig. 1'))+' Fig. 10', 2)
        figures.note_mentions(refs, 'Compare FIG. 1 and figure 1.2. 如图 2-1 所示。PRIVATE', 3)
        self.assertEqual({k:v['mentions'] for k,v in refs.items()},
                         {'1':[3],'10':[1],'S1':[1],'2-1':[3],'三':[1],'1.2':[3]})
        self.assertNotIn('PRIVATE',json.dumps(refs))
        self.assertNotIn('Signal',json.dumps(refs))
        for page in range(4,80):
            figures.note_mentions(refs, 'See Fig. 1.',page)
        self.assertEqual(refs['1']['mentions'],[3,4,5])
        figures.note_mentions(refs, 'See Fig. 10.',figures.MAX_PAGES+1)
        self.assertEqual(refs['10']['mentions'],[1])

    def test_conflicting_numbers_are_not_guessed(self):
        rows = [dict(id=str(i),page=i,caption=s) for i,s in enumerate(
            ['Fig. 2: Left','Figure 2: Right','图 2：另一个实验','Fig. 20: Unique'],1)]
        self.assertEqual(figures.numbered(rows),{'20':dict(id='4',page=4,mentions=[])})


class AssetIsolation(unittest.TestCase):
    png = b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAIAAACQd1PeAAAACXBIWXMAAA7EAAAO'
                    'xAGVKw4bAAAADElEQVR4nGP4//8/AAX+Av4N70a4AAAAAElFTkSuQmCC')

    def source(self, project, sha, count=1):
        from film_artifacts import digest, encode
        stem = 'f1-'+sha[:16]
        index = project/f'artifacts/figures-{stem}.json'
        folder = project/'assets/figures'
        folder.mkdir(parents=True, exist_ok=True)
        index.parent.mkdir(exist_ok=True)
        (folder/(stem+'-sheet.png')).write_bytes(self.png)
        items = []
        for n in range(1,count+1):
            key = f'{stem}-{n:02d}'
            (folder/(key+'.png')).write_bytes(self.png)
            items.append(dict(id=key,sha256=digest(self.png),page=n,caption=f'Figure {n}. Example'))
        index.write_bytes(encode(dict(source_sha256=sha, pages_scanned=count, skipped=0,
                                      limit=None, items=items, sheet_sha256=digest(self.png))))
        return index, items

    def test_mixed_or_duplicate_rows_cannot_redirect_cached_paper_references(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp).resolve()/'projects/demo'
            index, (a,) = self.source(project,'a'*64)
            other, (b,) = self.source(project,'b'*64)
            doc = json.loads(index.read_bytes())
            for extra in (b, dict(a,sha256='0'*64), dict(a,id='../other')):
                with self.subTest(extra=extra['id']):
                    broken = json.dumps(dict(doc,items=[a,extra])).encode()
                    index.write_bytes(broken)
                    with patch.object(figures,'read',wraps=figures.read) as reads:
                        report = figures.prepare(None,project,'a'*64)
                    self.assertTrue(report.get('unavailable'))
                    self.assertNotIn('references',report)
                    self.assertNotIn(other,[call.args[0] for call in reads.call_args_list])
                    with self.assertRaises(ValueError):
                        figures.load(project,a['id'])
                    self.assertEqual(figures.load(project,b['id'])[1],self.png)
                    self.assertEqual(index.read_bytes(),broken)

    def test_each_index_is_read_once_per_operation_not_cached_between_edits(self):
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp).resolve()/'projects/demo'
            first, (a,b) = self.source(project,'a'*64,2)
            second, (c,) = self.source(project,'b'*64)
            shots = [dict(figure=i['id']) for i in (a,c,b,a)]
            with patch.object(figures,'read',wraps=figures.read) as reads:
                self.assertTrue(figures.prepare(None,project,'a'*64)['cached'])
                self.assertEqual([x.args[0] for x in reads.call_args_list].count(first),1)
                reads.reset_mock()
                self.assertEqual(list(figures.selected(project,shots)),[i['id'] for i in (a,c,b)])
                paths = [x.args[0] for x in reads.call_args_list]
                self.assertEqual((paths.count(first),paths.count(second)),(1,1))
            first.write_bytes(b'{}')
            with self.assertRaises(ValueError):
                figures.selected(project,shots)

    def test_cached_windows_project_reports_portable_paths_without_rewriting_the_index(self):
        from film_artifacts import digest, encode
        project = PureWindowsPath('D:/Film 资料/projects/demo')
        sha = 'a'*64
        stem = 'f1-'+sha[:16]
        key = stem+'-01'
        png = self.png
        item = dict(id=key, file=rf'assets\figures\{key}.png', sha256=digest(png))
        index = dict(source_sha256=sha, pages_scanned=1, skipped=0, limit=None,
                     items=[item], sheet_sha256=digest(png))
        files = {project/f'artifacts/figures-{stem}.json': encode(index),
                 project/f'assets/figures/{key}.png': png,
                 project/f'assets/figures/{stem}-sheet.png': png}
        with patch.object(figures, 'read', side_effect=files.get), patch.object(figures, 'write') as write:
            report = figures.prepare(None, project, sha)
            write.assert_not_called()
        self.assertTrue(report['cached'])
        self.assertEqual(report['index'], f'projects/demo/artifacts/figures-{stem}.json')
        self.assertEqual(report['sheet'], f'projects/demo/assets/figures/{stem}-sheet.png')

    def test_partial_legacy_restore_requires_both_sources_or_removing_the_reference(self):
        from film_assemble import assemble, pending
        from film_artifacts import digest
        stem = 'f1-'+'b'*16
        key = stem+'-01'
        for remaining in ('artifacts/figures-'+stem+'.json', 'assets/figures/'+key+'.png'):
            with self.subTest(remaining=remaining), tempfile.TemporaryDirectory() as tmp:
                project = Path(tmp).resolve()
                html = project/'hyperframes/index.html'
                state = project/'.film-drafts/assembly.json'
                block = dict(id='art', source=f'<img src="{key}.png">')
                first = assemble(project, dict(blocks=[block]))
                self.assertNotIn('figureHashes',json.loads(state.read_bytes()))
                present = project/remaining
                present.parent.mkdir(parents=True)
                present.write_bytes(b'{}')
                copy = html.parent/(key+'.png')
                copy.write_bytes(b'not the source')
                with self.assertRaisesRegex(ValueError, '恢复.*移除'):
                    pending(project,verify=True)
                with self.assertRaisesRegex(ValueError, '恢复.*移除'):
                    assemble(project,dict(blocks=[], revision=first['revision']))
                self.assertEqual(digest(state.read_bytes()),first['revision'])
                self.assertEqual(digest(html.read_bytes()),first['published'])
                changed = dict(id='art',source='<svg/>')
                assemble(project,dict(blocks=[changed],revision=first['revision']))
                self.assertFalse(pending(project,verify=True))
                self.assertEqual(copy.read_bytes(),b'not the source')
                self.assertEqual(present.read_bytes(),b'{}')

    def test_explicit_references_from_rows_are_pinned_once_across_draft_and_publish(self):
        from film_assemble import assemble
        from film_artifacts import digest
        with tempfile.TemporaryDirectory() as tmp:
            project = Path(tmp).resolve()
            _, (entry,) = self.source(project,'a'*64)
            key, data = entry['id'], self.png
            source = project/'assets/figures'/(key+'.png')
            block = dict(id='art',source='<img src="{{0}}.png">',rows=[[key],[key]])
            with patch.object(figures,'read',wraps=figures.read) as reads:
                draft = assemble(project,dict(blocks=[block],figureIds=[key,key],draft=True))
                self.assertEqual(sum(call.args[0]==source for call in reads.call_args_list),1)
            png = project/'hyperframes'/(key+'.png')
            state = project/'.film-drafts/assembly.json'
            self.assertEqual(json.loads(state.read_bytes())['figureHashes'], {key:digest(data)})
            png.write_bytes(b'changed')
            publish = dict(blocks=[], revision=draft['revision'])
            with self.assertRaisesRegex(ValueError, '论文图'):
                assemble(project,publish)
            self.assertFalse((project/'hyperframes/index.html').exists())
            self.assertEqual(digest(state.read_bytes()), draft['revision'])
            png.write_bytes(data)
            with patch.object(figures,'read',wraps=figures.read) as reads:
                published = assemble(project,publish)
                self.assertEqual(sum(call.args[0]==png for call in reads.call_args_list),1)
            png.unlink()
            replaced = dict(id='art', source='<svg/>')
            updated = assemble(project,dict(blocks=[replaced],revision=published['revision']))
            self.assertTrue(updated['published'])
            self.assertFalse(json.loads(state.read_bytes()).get('figureHashes'))

    def test_id_never_selects_a_path_or_a_corrupted_asset(self):
        with tempfile.TemporaryDirectory() as tmp:
            p = Path(tmp).resolve()
            for value in ('../other.png', 'https://example.org', 'f1-1234-01', None, 'f1-'+'a'*16+'-01'):
                with self.assertRaises(ValueError):
                    figures.load(p, value)
            stem = 'f1-' + 'b'*16
            key = stem + '-01'
            (p/'artifacts').mkdir()
            (p/'assets/figures').mkdir(parents=True)
            index = p/'artifacts'/('figures-'+stem+'.json')
            png = p/'assets/figures'/(key+'.png')
            png.write_bytes(b'not a figure')
            index.write_text(json.dumps(dict(source_sha256='b'*64, items=[
                dict(id=key, file='../../out.png', sha256='0'*64)])))
            with self.assertRaises(ValueError):
                figures.load(p, key)
            png.unlink()
            png.symlink_to(index)
            with self.assertRaises(ValueError):
                figures.load(p, key)


if __name__ == '__main__':
    unittest.main()
