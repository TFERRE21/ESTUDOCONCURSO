import unittest
from io import BytesIO
from pypdf import PdfReader
import bb_catalog as bb
import bb_initial
import national_content as nc

class BancoBrasilCatalogTest(unittest.TestCase):
    def test_matrix_and_stage_partition(self):
        self.assertEqual(len(bb.stages(bb.COMMERCIAL)),110)
        self.assertEqual(len(bb.stages(bb.TECHNOLOGY)),105)
        for role in bb.ROLES:
            self.assertEqual(sum(q for _,q,_ in bb.BASIC),25)
            self.assertEqual(sum(p for _,_,p in bb.BASIC),32.5)
            self.assertEqual(sum(q for _,q,_ in bb.SPECIFIC[role]),45)
            self.assertEqual(sum(p for _,_,p in bb.SPECIFIC[role]),67.5)
            rows=bb.stages(role)
            self.assertEqual(len(rows),len({(s["subject"],s["scope"]) for s in rows}))
            self.assertEqual({s["subject"] for s in rows},{x[0] for x in bb.BASIC+bb.SPECIFIC[role]}|{"Redação"})
            self.assertEqual(rows[-1]["subject"],"Redação")
        self.assertEqual(len({(s["subject"],s["scope"]) for r in bb.ROLES for s in bb.stages(r)}),146)

    def test_pdf_and_first_lesson(self):
        for role in bb.ROLES:
            pages=PdfReader(BytesIO(bb.vertical_pdf(role))).pages
            text=" ".join(p.extract_text() for p in pages)
            self.assertIn("2022/001",text)
            self.assertIn("70/100",text)
            self.assertIn("%03d."%len(bb.stages(role)),text)
            self.assertIn("preparação pré-edital",text)
        first=bb.stages(bb.COMMERCIAL)[0]
        data=nc.validate_lesson(bb_initial.LESSON,"ABCDE")
        pdf=nc.pdf_bytes(dict(contest=bb.TITLE,board=bb.BOARD,subject=first["subject"],
                  topic=first["scope"],scope=first["scope"],source=bb.OFFICIAL_PDF),data)
        text=" ".join(p.extract_text() for p in PdfReader(BytesIO(pdf)).pages)
        self.assertIn("Gabarito comentado",text)
        self.assertEqual(len(data["questions"]),8)

if __name__=="__main__":
    unittest.main()
