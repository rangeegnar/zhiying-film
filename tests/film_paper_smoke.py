"""Optional native-library checks: python -IB tests/film_paper_smoke.py (no account)."""
import json
import os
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

    def test_candidate_budget(self):
        self.paper()
        with patch.object(film_figures, 'MAX_IMAGES', 1):
            report = self.extract()['figures']
        self.assertEqual((report['count'], report['limit']), (1, 'count'))


if __name__ == '__main__':
    unittest.main()
