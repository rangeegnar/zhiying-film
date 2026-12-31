"""Optional native-library checks: python -IB tests/film_paper_smoke.py (no account)."""
import json
import os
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

    def extract(self):
        with patch.dict(os.environ, FILM_ENGINE_ROOT=str(self.root)):
            import workflow
        with patch.object(workflow, 'ROOT', self.root), patch.object(workflow, 'BASE', self.p.parent):
            return workflow.extract(self.source, self.p)

    def test_readonly_pdf_contact_sheet_and_reuse(self):
        self.paper()
        sha = digest(self.source.read_bytes())
        paper = self.extract()
        info = paper['figures']
        self.assertEqual(paper['sha256'], sha)
        self.assertEqual(info['count'], 2)  # repeated raster removed
        self.assertEqual(info['skipped'], 0)
        self.assertIn('Fig. 2', (self.root/paper['text']).read_text())
        self.assertTrue((self.root/info['sheet']).is_file())
        items = json.loads((self.root/info['index']).read_bytes())['items']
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
        args['shots'][0]['figure']='../x'
        with self.assertRaises(ValueError):
            film_draft.produce(self.p,sections,scenes,args,'ffmpeg',run,target)

    def test_candidate_budget(self):
        self.paper()
        with patch.object(film_figures, 'MAX_IMAGES', 1):
            report = self.extract()['figures']
        self.assertEqual((report['count'], report['limit']), (1, 'count'))

    def test_figure_inputs_keep_audio_stream_and_portrait_duration(self):
        import film_draft
        sections,scenes,args = self.mixed()
        args['shots'][2].pop('figureBox')
        audio = self.p/'assets/audio'/('cloud-'+'0'*28+'.mp3')
        audio.parent.mkdir()
        subprocess.run(['ffmpeg','-v','error','-f','lavfi','-i','anullsrc=r=48000:cl=mono',
                        '-t','0.5',audio], check=True)
        args.update(format='1080×1920', needsAudio=True,
                    tracks={s['id']:dict(text=s['text'], seconds=.55, file=str(audio.relative_to(self.root)))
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


if __name__ == '__main__':
    unittest.main()
