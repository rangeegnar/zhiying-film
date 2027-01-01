"""Optional native-library checks: python -IB tests/film_paper_smoke.py (no account)."""
import json
import os
import shutil
import subprocess
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

import pymupdf as pdf

sys.path.insert(0, str(Path(__file__).resolve().parents[1]/'plugins/dsh-openmontage'))
import film_figures
from film_artifacts import digest


class Paper(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        self.p = self.root/'projects'/'fixture'
        for folder in ('artifacts', 'input', 'hyperframes'):
            (self.p/folder).mkdir(parents=True)
        self.source = self.p/'input'/'test.pdf'

    def paper(self):
        with pdf.open() as doc:
            for _ in range(2):
                page = doc.new_page(width=400, height=500)
                pix = pdf.Pixmap(pdf.csRGB, (0, 0, 120, 96), False)
                pix.set_rect(pix.irect, (232, 30, 35))
                page.insert_image((60, 40, 360, 280), pixmap=pix)
                page.insert_text((60, 305), 'Figure 1. Raster')
            page = doc.new_page(width=400, height=500)
            page.draw_rect((85, 90, 315, 215), color=None, fill=(0, .2, 1))
            page.insert_text((85, 241), 'Fig. 2: Vector')
            page.set_rotation(90)
            doc.save(self.source)

    def read_pdf(self, **options):
        with patch.dict(os.environ, FILM_ENGINE_ROOT=str(self.root)):
            import workflow
        with patch.object(workflow, 'ROOT', self.root), patch.object(workflow, 'BASE', self.p.parent):
            return workflow.extract(self.source, self.p, **options)

    def extract(self):
        return self.read_pdf(find_figures=True)

    def test_disabled_by_default_preserves_text_and_skips_even_cached_figures(self):
        self.paper()
        def text_only():
            with patch.object(film_figures, 'prepare', side_effect=AssertionError), \
                 patch.object(film_figures, 'note_mentions', side_effect=AssertionError):
                result = self.read_pdf()
            self.assertEqual(result.pop('figures'), dict(disabled=True, count=0))
            self.assertIn('Raster', (self.root/result['text']).read_text(encoding='utf-8'))
            return result
        original = text_only()
        self.assertFalse((self.p/'assets'/'figures').exists())
        self.assertFalse(list((self.p/'artifacts').glob('figures-*.json')))
        enabled = self.extract()
        index = enabled.pop('figures')
        self.assertEqual(index['count'], 2)
        self.assertEqual(original, enabled)
        self.assertEqual(text_only(), original)
        self.assertTrue((self.root/index['sheet']).is_file())
        self.assertTrue(self.extract()['figures']['cached'])

    def test_readonly_pdf_contact_sheet_and_reuse(self):
        self.paper()
        sha = digest(self.source.read_bytes())
        paper = self.extract()
        info = paper['figures']
        self.assertEqual(paper['sha256'], sha)
        self.assertEqual(info['count'], 2)  # repeated raster removed
        self.assertEqual(info['skipped'], 0)
        stem = 'f1-'+sha[:16]
        self.assertEqual(info['index'], f'projects/fixture/artifacts/figures-{stem}.json')
        self.assertEqual(info['sheet'], f'projects/fixture/assets/figures/{stem}-sheet.png')
        self.assertIn('Fig. 2', (self.root/paper['text']).read_text())
        self.assertTrue((self.root/info['sheet']).is_file())
        items = json.loads((self.root/info['index']).read_bytes())['items']
        for item in items:
            self.assertEqual(item['file'], 'assets/figures/'+item['id']+'.png')
            self.assertEqual(digest((self.p/item['file']).read_bytes()), item['sha256'])
        self.assertEqual([(x['kind'], x['page']) for x in items], [('image', 1), ('vector', 3)])
        self.assertEqual(items[0]['caption'], 'Figure 1. Raster')
        self.assertEqual(items[1]['caption'], 'Fig. 2: Vector')
        self.assertLess(items[1]['width'], items[1]['height'])
        with patch.object(film_figures, '_extract', side_effect=AssertionError):
            self.assertTrue(self.extract()['figures']['cached'])
        png = self.p/items[0]['file']
        png.write_bytes(b'broken')
        self.assertTrue(self.extract()['figures']['unavailable'])
        self.assertEqual(png.read_bytes(), b'broken')
        self.assertEqual(digest(self.source.read_bytes()), sha)

    def test_inline_figure_numbers_map_to_ids_without_changing_cached_artwork(self):
        self.paper()
        with pdf.open(self.source) as doc:
            page = doc.new_page()
            page.insert_text((45,55),'See Fig. 2 and Figure 1. Ignore Fig. 10. PRIVATE')
            doc.saveIncr()
        first = self.extract()['figures']
        index = self.root/first['index']
        source = index.read_bytes()
        a,b = json.loads(source)['items']
        self.assertEqual(first['references'],{'1':dict(id=a['id'],page=1,mentions=[4]),
                                              '2':dict(id=b['id'],page=3,mentions=[4])})
        self.assertNotIn('PRIVATE',json.dumps(first))
        again = self.extract()['figures']
        self.assertTrue(again['cached'])
        self.assertEqual(again['references'],first['references'])
        self.assertEqual(index.read_bytes(),source)

    def test_plot_and_table_on_same_page_keep_distinct_sources_for_draft(self):
        with pdf.open() as doc:
            page = doc.new_page(width=400, height=500)
            page.draw_rect((60,60,240,170), color=None, fill=(0,.2,1))
            page.insert_text((60,195),'Figure 1: Overview')
            page.draw_rect((60,220,240,290))
            page.insert_text((70,256),'A      B')
            page.insert_text((60,312),'Table 1: Results')
            page = doc.new_page()
            page.insert_text((45,55),'Compare Table 1 and Fig. 1.')
            doc.save(self.source)
        first = self.extract()['figures']
        refs = first['references']
        self.assertEqual(set(refs),{'1','Table 1'})
        self.assertEqual(self.extract()['figures']['references'],refs)
        self.assertTrue(all(v['mentions']==[2] for v in refs.values()))
        rows = film_figures.scene_sources([dict(description='Table 1'),dict(description='Fig. 1')],refs)
        assets = film_figures.selected(self.p,rows)
        self.assertEqual([assets[row['figure']][0]['caption'] for row in rows],
                         ['Table 1: Results','Figure 1: Overview'])
        self.assertNotIn('Results',json.dumps(rows))

    def test_no_images_and_bounded_pages(self):
        with pdf.open() as doc:
            for _ in range(3):
                page = doc.new_page()
                page.insert_text((45, 55), 'Only text')
            doc.save(self.source)
        with patch.object(film_figures, 'MAX_PAGES', 1):
            paper = self.extract()
        self.assertEqual(paper['pages'], 3)
        self.assertEqual(paper['figures']['limit'], 'pages')
        self.assertEqual(paper['figures']['count'], 0)
        self.assertNotIn('sheet', paper['figures'])

    def mixed(self):
        self.paper()
        index = self.root/self.extract()['figures']['index']
        items = json.loads(index.read_bytes())['items']
        scenes = [dict(id=str(n), start_seconds=n, end_seconds=n+1) for n in range(5)]
        sections = [dict(scene, text='Fixture') for scene in scenes]
        shots = [dict(id=s['id'],background='#001122',layers=[]) for s in scenes]
        shots[0].update(figure=items[0]['id'])
        shots[1].update(figure=items[1]['id'],background='#030303')
        shots[2].update(figure=items[0]['id'],figureBox=[100,100,600,400])
        shots[3]['layers']=[dict(color='#FFFFFF',move=[0,10,300,200],path='M0 0 L8 0 0 8 Z')]
        shots[4].update(figure=items[1]['id'],layers=[
            dict(label='label',move=[30,80,90,80],color='#ffee88')])
        return sections,scenes,dict(duration=5,format='1920×1080',shots=shots,needsAudio=False)

    def review(self, target, args):
        import workflow
        # Use the same PATH tools as the encoder, without a desktop install.
        run = workflow.run
        def invoke(cmd, seconds=40):
            return run([shutil.which(cmd[0].name), *cmd[1:]], seconds, self.root)
        with patch.multiple(workflow, ROOT=self.root, BASE=self.p.parent, run=invoke):
            result = workflow.inspect_video(args, self.p, target)
        sheet = pdf.Pixmap(str(self.root/result['review_sheet']))
        self.assertEqual((sheet.width, sheet.height), (1600, 900))
        return result

    def test_draft_real_ffmpeg_mixed_shots(self):
        import film_draft
        sections,scenes,args = self.mixed()
        target = self.root/'draft.mp4'
        def run(cmd,timeout,cwd):
            subprocess.run(cmd, cwd=cwd, timeout=timeout, check=True)
        hashes = film_draft.produce(self.p,sections,scenes,args,'ffmpeg',run,target)
        self.assertEqual(len(hashes),2)
        def pixel(t):
            return subprocess.check_output(['ffmpeg','-v','error','-ss',str(t),'-i',target,
                '-frames:v','1','-vf','crop=2:2:960:540','-pix_fmt','rgb24','-f','rawvideo','-'])[:3]
        red,blue,small,plain,annotated = map(pixel,(.4,1.4,2.4,3.4,4.4))
        self.assertGreater(red[0],200)
        self.assertGreater(min(blue[2],annotated[2]),230)
        self.assertLess(max(small+plain),65)
        first = self.review(target, args)
        self.assertTrue(first['technical_pass'])
        again = self.review(target, dict(args, needsAudio=True))
        self.assertIn('缺失音轨', again['issues'])
        self.assertEqual(first['review_sheet'], again['review_sheet'])
        args['shots'][0]['figure']='../x'
        with self.assertRaises(ValueError):
            film_draft.produce(self.p,sections,scenes,args,'ffmpeg',run,target)

    def test_two_views_of_one_figure_crop_only_the_second_shot(self):
        import film_draft, film_refine
        with pdf.open() as doc:
            page=doc.new_page(width=600,height=400)
            for n,color in enumerate(((1,0,0),(0,1,0),(0,0,1))):
                page.draw_rect((50+n*170,40,220+n*170,160),color=None,fill=color)
            page.insert_text((50,186),'Figure 1. Three panels')
            doc.save(self.source)
        report=self.extract()['figures']
        item, = json.loads((self.root/report['index']).read_bytes())['items']
        key=item['id']
        sections=[dict(id='a',text='Fixture',start_seconds=0,end_seconds=5)]
        scenes=[dict(id='s1',start_seconds=0,end_seconds=2),dict(id='s2',start_seconds=2,end_seconds=5)]
        args=dict(format='1080×1920',duration=5,needsAudio=False,shots=[
            dict(id='s1',background='#202020',figure=key),
            dict(id='s2',background='#202020',figure=key,figureCrop=[525,15,510,360])])
        def run(cmd,timeout,cwd):
            subprocess.run(cmd,cwd=cwd,timeout=timeout,check=True)
        target=self.root/'panels.mp4'
        hashes=film_draft.produce(self.p,sections,scenes,args,'ffmpeg',run,target)
        self.assertEqual(hashes,{key:item['sha256']})
        def green_width(t):
            row=subprocess.check_output(['ffmpeg','-loglevel','error','-ss',str(t),'-i',target,
                '-frames:v','1','-vf','crop=1080:2:0:820','-pix_fmt','rgb24','-f','rawvideo','-'])
            return sum(row[i+1]>210 and max(row[i],row[i+2])<50 for i in range(0,3240,3))
        self.assertTrue(300 < green_width(1) < 330)
        self.assertGreater(green_width(3),950)
        rough=film_refine.save_motion(self.p,'rough-v1.mp4',sections,scenes,args,hashes)
        saved=json.loads(rough.read_bytes())
        self.assertEqual(saved['shots'],args['shots'])
        parts,_=film_refine.build(sections,scenes,saved,figures=film_figures.selected(self.p,saved['shots']))
        self.assertNotIn('525 15 510 360',parts['scene1'])
        self.assertIn('525 15 510 360',parts['scene2'])
        self.assertEqual(digest((self.p/item['file']).read_bytes()),item['sha256'])

    def test_editable_seed_reuses_enhances_and_rebuilds(self):
        import film_refine
        import film_figures
        from film_assemble import assemble
        sections, scenes, args = self.mixed()
        assets = film_figures.selected(self.p, args['shots'])
        hashes = {k:v[0]['sha256'] for k,v in assets.items()}
        seed = film_refine.save_motion(self.p,'rough-v1.mp4',sections,scenes,args,hashes)
        source = json.loads(seed.read_bytes())
        a,b = list(assets)
        request = dict(fromRough='rough-v1.mp4',blocks=[
            dict(id='detail1',source='<circle id="mark" cx="50" cy="50" r="10"/>'),
            dict(id='rebuild2',source='<rect id="fresh" width="100%" height="100%" fill="green"/>'),
            dict(id='rebuild5',source='<rect width="100%" height="100%" fill="navy"/>')])
        cli = Path(shutil.which('hyperframes')).parent
        import workflow
        def install(req):
            with patch.object(workflow,'BASE',self.p.parent):
                return film_refine.install(self.p,req,source,sections,scenes,cli)
        for invalid in ('voice','scene1','detail2','rebuild2','rebuild0','rebuild6'):
            with self.assertRaises(ValueError):
                install(dict(request,blocks=request['blocks']+[dict(id=invalid,source='bad')]))
        source['figureHashes'][a]='f'*64
        with self.assertRaises(ValueError):
            install(request)
        source['figureHashes'][a]=hashes[a]
        result = install(request)
        dest = self.p/'hyperframes'
        html = (dest/'index.html').read_text()
        self.assertIn('id="mark"',html)
        self.assertIn('id="fresh"',html)
        self.assertIn('data-start="1"',html)
        self.assertIn('Fixture',html)
        self.assertEqual(html.count(a+'.png'),2)
        self.assertEqual((dest/(a+'.png')).read_bytes(),assets[a][1])
        self.assertFalse((dest/(b+'.png')).exists())
        self.assertNotIn(b+'.png',html)
        self.assertNotIn('>label</text>',html)
        self.assertTrue(assemble(self.p,dict(revision='stale',blocks=[]))['conflict'])
        changed = request['blocks'][1]['source'].replace('green','olive')
        update = dict(revision=result['revision'],blocks=[dict(id='rebuild2',source=changed)])
        self.assertTrue(assemble(self.p,update)['published'])
        self.assertEqual((dest/'index.html').read_text(),html.replace('green','olive'))

    def test_inherited_figure_survives_edits_until_last_reference_is_removed(self):
        import film_refine
        from film_assemble import assemble
        sections, scenes, args = self.mixed()
        import workflow
        images = film_figures.selected(self.p, args['shots'])
        a, b = images
        hashes = {k:v[0]['sha256'] for k,v in images.items()}
        data = film_refine.save_motion(self.p,'rough-v1.mp4',sections,scenes,args,hashes)
        req = dict(fromRough='rough-v1.mp4', blocks=[
            dict(id='rebuild2', source='<rect/>'), dict(id='rebuild5', source='<circle/>')])
        dest = self.p/'hyperframes'
        png = dest/(a+'.png')
        state = self.p/'.film-drafts/assembly.json'
        cli = Path(shutil.which('hyperframes')).parent
        with patch.object(workflow, 'BASE', self.p.parent):
            first = film_refine.install(self.p,req,json.loads(data.read_bytes()),sections,scenes,cli)
            self.assertEqual(workflow.composition(self.p), dest)
            original = (dest/'index.html').read_bytes()
            self.assertEqual(original.count((a+'.png').encode()), 2)
            previous = state.read_bytes()
            png.write_bytes(images[b][1])  # a different, valid PNG at the same path
            look = dict(revision=first['revision'], blocks=[dict(id='look',source='.sub{color:white}')])
            with self.assertRaisesRegex(ValueError, '论文图'):
                assemble(self.p, look)
            with patch.object(workflow,'run',side_effect=AssertionError('started external tool')):
                with self.assertRaisesRegex(ValueError, '论文图'):
                    workflow.preview(dict(times=[1]), self.p)
                with self.assertRaisesRegex(ValueError, '论文图'):
                    workflow.render(dict(needsAudio=False), self.p, self.p/'renders/test.mp4')
            self.assertEqual(state.read_bytes(), previous)
            self.assertEqual((dest/'index.html').read_bytes(), original)
            self.assertEqual(png.read_bytes(), images[b][1])
            self.assertEqual(film_figures.load(self.p,a)[1], images[a][1])
            png.write_bytes(images[a][1])
            changed = assemble(self.p, look)
            one = assemble(self.p, dict(revision=changed['revision'],
                           blocks=[dict(id='scene1',source='<svg>')]))
            self.assertEqual(json.loads(state.read_bytes())['figureHashes'], {a:hashes[a]})
            png.unlink()
            with self.assertRaisesRegex(ValueError, '论文图'):
                workflow.composition(self.p)
            with self.assertRaisesRegex(ValueError, '论文图'):
                assemble(self.p, dict(revision=one['revision'],blocks=[],figureIds=[a]))
            self.assertFalse(png.exists())
            assemble(self.p, dict(revision=one['revision'],blocks=[dict(id='scene3',source='<svg>')]))
            self.assertFalse(json.loads(state.read_bytes()).get('figureHashes'))
            self.assertEqual(workflow.composition(self.p),dest)

    def test_deferred_rebuild_releases_only_the_last_paper_reference(self):
        import film_refine
        from film_assemble import assemble
        sections,scenes,args = self.mixed()
        import workflow
        images = film_figures.selected(self.p,args['shots'])
        a,b = images
        hashes = {k:v[0]['sha256'] for k,v in images.items()}
        data = film_refine.save_motion(self.p,'rough-v1.mp4',sections,scenes,args,hashes)
        req = dict(fromRough='rough-v1.mp4',blocks=[dict(id='look',source='.clip{}')],draft=True)
        dest = self.p/'hyperframes'
        state = self.p/'.film-drafts/assembly.json'
        with patch.object(workflow,'BASE',self.p.parent):
            first = film_refine.install(self.p,req,json.loads(data.read_bytes()),sections,scenes,
                                        Path(shutil.which('hyperframes')).parent)
            one = assemble(self.p,dict(revision=first['revision'],blocks=[dict(id='rebuild1',source='<g/>')]))
            self.assertEqual(json.loads(state.read_bytes())['figureHashes'],hashes)
            self.assertEqual((dest/'index.html').read_text().count(a+'.png'),1)
            assemble(self.p,dict(revision=one['revision'],blocks=[dict(id='rebuild3',source='<g/>')]))
            self.assertEqual(json.loads(state.read_bytes())['figureHashes'],{b:hashes[b]})
            self.assertNotIn(a+'.png',(dest/'index.html').read_text())
            self.assertEqual((dest/(a+'.png')).read_bytes(),images[a][1])
            self.assertEqual(workflow.composition(self.p),dest)

    def test_old_assembly_uses_the_index_not_the_current_copy_as_its_baseline(self):
        from film_assemble import assemble
        _,_,args = self.mixed()
        import workflow
        key = args['shots'][0]['figure']
        other = args['shots'][1]['figure']
        dest = self.p/'hyperframes'
        state = self.p/'.film-drafts/assembly.json'
        block = dict(id='custom', source=f'<img src="{key}.png">')
        assemble(self.p,dict(blocks=[block],figureIds=[key]))
        legacy = json.loads(state.read_bytes())
        del legacy['figureHashes']
        state.write_text(json.dumps(legacy))
        with patch.object(workflow,'BASE',self.p.parent):
            self.assertEqual(workflow.composition(self.p),dest)
            (dest/(key+'.png')).write_bytes(film_figures.load(self.p,other)[1])
            for pattern in ('figures','figures-f1-*.json','.film-drafts'):
                with self.subTest(omitted=pattern), tempfile.TemporaryDirectory(dir=self.p.parent) as folder:
                    project = Path(folder).resolve()
                    shutil.copytree(self.p,project,dirs_exist_ok=True,ignore=shutil.ignore_patterns(pattern))
                    if pattern == '.film-drafts':
                        # No Film assembly state: a hand-written composition is not ours to bind.
                        self.assertEqual(workflow.composition(project),project/'hyperframes')
                        continue
                    with patch.object(workflow,'run',side_effect=AssertionError('started external tool')):
                        with self.assertRaisesRegex(ValueError,'论文图'):
                            workflow.preview(dict(times=[1]),project)
                        with self.assertRaisesRegex(ValueError,'论文图'):
                            workflow.render(dict(needsAudio=False),project,project/'renders/test.mp4')
                    with self.assertRaisesRegex(ValueError,'论文图'):
                        assemble(project,dict(blocks=[],revision=digest(state.read_bytes())))
            with self.assertRaisesRegex(ValueError, '论文图'):
                workflow.composition(self.p)
            with self.assertRaisesRegex(ValueError, '论文图'):
                assemble(self.p,dict(blocks=[],revision=digest(state.read_bytes())))
            # A legacy project with no surviving reference is still editable.
            changed = dict(id='custom',source='<div>original artwork</div>')
            assemble(self.p,dict(blocks=[changed],revision=digest(state.read_bytes())))
            self.assertEqual(workflow.composition(self.p),dest)

    def test_candidate_budget(self):
        self.paper()
        with patch.object(film_figures, 'MAX_IMAGES', 1):
            report = self.extract()['figures']
        self.assertEqual((report['count'], report['limit']), (1, 'count'))

    def test_free_composition_can_use_a_figure_without_a_draft(self):
        from film_assemble import assemble
        _,_,args = self.mixed()
        key = args['shots'][0]['figure']
        target = self.p/'hyperframes'/(key+'.png')
        data = film_figures.load(self.p,key)[1]
        blocks = [dict(id='custom',source=f'<img src="{key}.png">')]
        with self.assertRaises(ValueError):
            assemble(self.p,dict(figureIds=['../input/test.pdf'],blocks=blocks))
        self.assertFalse(target.exists())
        result = assemble(self.p,dict(figureIds=[key],blocks=blocks))
        self.assertTrue(result['published'])
        self.assertEqual(target.read_bytes(),data)
        target.write_bytes(b'hand-edited')
        with self.assertRaisesRegex(ValueError, '论文图'):
            assemble(self.p,dict(revision=result['revision'],blocks=[]))
        with self.assertRaises(ValueError):
            assemble(self.p,dict(revision=result['revision'],figureIds=[key],blocks=blocks))
        self.assertEqual(target.read_bytes(),b'hand-edited')

    def test_missing_mixer_timestamps_preserve_voice_slots_and_silence(self):
        import film_draft
        sections,scenes,args = self.mixed()
        for s in sections:
            s['start_seconds'] += .15
        audio = self.p/'assets/audio'/('cloud-'+'1'*28+'.mp3')
        audio.parent.mkdir()
        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','sine=r=48000:f=600:d=0.5',audio], check=True)
        args.update(needsAudio=True, tracks={s['id']:dict(text=s['text'], seconds=.55,
                    file=audio.relative_to(self.root).as_posix()) for s in sections})
        target = self.root/'timing.mp4'
        def run(cmd,timeout,cwd):
            # Reproduce intermittent missing amix timestamps after the first
            # clip without relying on FFmpeg thread scheduling in this test.
            i = cmd.index('-filter_complex')+1
            self.assertIn(',apad=',cmd[i])
            cmd[i] = cmd[i].replace(',apad=', ",asetpts='if(gte(N,36000),NAN,PTS)',apad=", 1)
            subprocess.run(cmd, cwd=cwd, timeout=timeout, check=True)
        film_draft.produce(self.p,sections,scenes,args,'ffmpeg',run,target)
        data = subprocess.check_output(['ffmpeg','-v','error','-i',target,'-ac','1','-ar','48000','-f','s16le','-'])
        pcm = memoryview(data).cast('h')
        self.assertAlmostEqual(len(pcm)/48000, 5, delta=.04)
        for i in range(5):
            slot = pcm[i*48000:(i+1)*48000]
            self.assertLess(max(map(abs,slot[:4800])), 100)
            self.assertGreater(max(map(abs,slot[9600:28800])), 1000)
            self.assertLess(max(map(abs,slot[33600:])), 100)

    def test_figure_inputs_keep_audio_stream_and_portrait_duration(self):
        import film_draft
        sections,scenes,args = self.mixed()
        args['shots'][2].pop('figureBox')
        audio = self.p/'assets/audio'/('cloud-'+'0'*28+'.mp3')
        audio.parent.mkdir()
        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','anullsrc=r=48000:cl=mono',
                        '-t','0.5',audio], check=True)
        # Film's cloud.js emits portable, slash-separated paths on every host.
        args.update(format='1080×1920', needsAudio=True,
                    tracks={s['id']:dict(text=s['text'], seconds=.55, file=audio.relative_to(self.root).as_posix())
                            for s in sections})
        target = self.root/'silent-test.mp4'
        def run(cmd,timeout,cwd):
            subprocess.run(cmd, cwd=cwd, timeout=timeout, check=True)
        film_draft.produce(self.p,sections,scenes,args,'ffmpeg',run,target)
        meta = json.loads(subprocess.check_output(['ffprobe','-v','error','-show_entries',
            'stream=codec_type,width,height,duration','-of','json',target]))
        video,audio = meta['streams']
        self.assertEqual((video['width'],video['height'],audio['codec_type']),(1080,1920,'audio'))
        for track in (video,audio):
            self.assertAlmostEqual(float(track['duration']),5,delta=.05)
        result = self.review(target, args)
        self.assertTrue(result['decode_ok'])
        self.assertFalse(result['technical_pass'])
        self.assertIn('音轨静音或音量过低', result['issues'])


if __name__ == '__main__':
    unittest.main()
