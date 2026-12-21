import unittest
from io import BytesIO
from pypdf import PdfReader
import federal_catalog as f
import starter_content as s
import bb_catalog as b

class FederalCatalogTest(unittest.TestCase):
    def test_programmes_and_sources(self):
        self.assertEqual(sum(len(e['roles']) for e in f.EXAMS.values()),7)
        self.assertEqual(set(f.GROUPS),{'rfb','bcb'})
        for slug,e in f.EXAMS.items():
            for rid,name in e['roles'].items():
                rows=f.stages(rid)
                self.assertTrue(rows)
                self.assertTrue(all(x['scope'].strip() and x['subject'] for x in rows))
                self.assertEqual(len({(x['subject'],x['scope']) for x in rows}),len(rows))
                m=f.metadata(f.key(slug),name)
                self.assertEqual(m['total'],len(rows))
                self.assertTrue(m['official_pdf'].startswith('https://'))
                self.assertEqual(m['historical'],slug.startswith('bcb'))
                self.assertTrue(len(PdfReader(BytesIO(f.vertical_pdf(f.key(slug),name))).pages)>=2)
        for rid in ('rfb-a','rfb-t'):
            self.assertEqual(sum(d['questions'] for d in f.PROGRAM[rid] if d['section']=='Conhecimentos básicos'),60)
            self.assertEqual(sum(d['questions'] for d in f.PROGRAM[rid] if d['section']=='Conhecimentos específicos'),80)
    def test_all_bb_primers_generate(self):
        self.assertEqual(len(s.BB),146)
        for subject,scope in s.BB:
            ctx=dict(contest=b.TITLE,board=b.BOARD,subject=subject,topic=scope,scope=scope,source=b.OFFICIAL_PDF,format='ABCDE')
            data=s.pdf(ctx,s.BB[subject,scope])
            reader=PdfReader(BytesIO(data))
            self.assertGreaterEqual(len(reader.pages),3)
            self.assertIn('Apostila inicial',reader.pages[0].extract_text())
    def test_federal_primers(self):
        for (key,subject,scope),facts in s.FEDERAL.items():
            e=f.BY_KEY[key]
            ctx=dict(contest=e['title'],board=e['board'],subject=subject,topic=scope,scope=scope,source=e['pdf'],format='CE' if e['board']=='Cebraspe' else 'ABCDE')
            self.assertGreaterEqual(len(PdfReader(BytesIO(s.pdf(ctx,facts))).pages),3)

if __name__=='__main__':unittest.main()
