import unittest
from io import BytesIO
from pypdf import PdfReader,PdfWriter
from pypdf.annotations import FreeText

import nutrition_library
import pdf_catalog


class PDFCatalogTests(unittest.TestCase):
    def test_25_roles_and_same_48_steps(self):
        roles=pdf_catalog.ses_roles()
        self.assertEqual(len(roles),25)
        self.assertEqual(len({r["id"] for r in roles}),25)
        stage_map=pdf_catalog.ses_stages(20)
        self.assertEqual(list(stage_map),list(range(1,49)))
        for n,row in nutrition_library.catalog().items():
            self.assertEqual((row["subject"],row["scope"]),(stage_map[n]["subject"],stage_map[n]["title"]))
            raw=nutrition_library.pdf_for(n)
            reader=pdf_catalog.validate_pdf(raw)
            self.assertFalse(any(p.get("/Annots") for p in reader.pages))

    def test_clean_pdf_removes_private_objects_and_metadata_without_mutating_source(self):
        w=PdfWriter()
        w.add_blank_page(width=400,height=600)
        w.add_blank_page(width=600,height=400)
        w.add_annotation(0,FreeText(text="PRIVATE NOTE",rect=(20,20,200,80)))
        w.add_metadata({"/Author":"PRIVATE AUTHOR"})
        buf=BytesIO()
        w.write(buf)
        source=buf.getvalue()
        clean,pages=pdf_catalog.clean_pdf(source)
        reader=PdfReader(BytesIO(clean))
        self.assertEqual(pages,2)
        self.assertEqual(len(reader.pages),2)
        self.assertEqual(reader.pages[1].mediabox.width,600)
        self.assertFalse(reader.pages[0].get("/Annots"))
        self.assertNotIn("/Author",reader.metadata)
        self.assertTrue(PdfReader(BytesIO(source)).pages[0].get("/Annots"))

    def test_contest_cargo_and_stage_validation(self):
        row=pdf_catalog.ses_stages(20)[1]
        self.assertEqual(pdf_catalog.shared_copy_location("ses",20,1,row["subject"])["cargo"],20)
        self.assertEqual(pdf_catalog.shared_copy_location("seedf",0,1,"Português")["cargo"],0)
        with self.assertRaises(ValueError):
            pdf_catalog.shared_copy_location("seedf",20,1,"Português")
        with self.assertRaises(ValueError):
            pdf_catalog.shared_copy_location("ses",20,1,"INVALID")
        with self.assertRaises(KeyError):
            pdf_catalog.ses_stages(0)
        with self.assertRaises(ValueError):
            pdf_catalog.validate_pdf(b"invalid")


if __name__=="__main__":
    unittest.main()
