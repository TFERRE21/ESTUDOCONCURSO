import unittest
from datetime import date
from io import BytesIO
from pypdf import PdfReader
import national_sources as ns
import national_content as nc
import pdf_catalog
import nutrition_library

class TestNationalContent(unittest.TestCase):
    def test_official_sources_and_links(self):
        self.assertTrue(ns.official("https://quadrix.org.br/concurso/3074"))
        self.assertTrue(ns.official("https://anexos-r2.selecao.net.br/edital.pdf"))
        self.assertFalse(ns.official("https://quadrix.org.br.evil.example/"))
        self.assertFalse(ns.official("http://quadrix.org.br/"))
        self.assertFalse(ns.official("https://quadrix.org.br:8080/"))
        self.assertFalse(ns.official("https://pciconcursos.com.br/apostilas/"))
        raw=b'<h1>Concursos</h1><a href="/concurso/123">Informacoes</a><a href="https://evil.example/concurso/2">evil</a><a href="/concurso/123">Cargo A - Concurso</a>'
        self.assertEqual(ns.listing_links(raw,"https://quadrix.org.br/?situacao=abertas",r"/concurso/\d+","Quadrix"),[("https://quadrix.org.br/concurso/123","Cargo A - Concurso")])
    def test_open_evidence(self):
        today=date(2026,12,17)
        self.assertEqual(ns.open_evidence("Situação Inscrições abertas. Inscrições 08/12/2026 a 19/01/2027",today),("08/12/2026","19/01/2027"))
        self.assertIsNone(ns.open_evidence("Inscrições abertas. Inscrições 01/11/2026 a 02/11/2026",today))
        self.assertIsNone(ns.open_evidence("Inscrições abertas. Concurso suspenso. Inscrições 08/12/2026 a 19/01/2027",today))
        self.assertIsNone(ns.open_evidence("Inscrições abertas. Inscrições isenção 08/12/2026 a 19/01/2027",today))
    def test_exact_scope_and_roles(self):
        chunk="Cargo Assistente Administrativo. Língua Portuguesa: interpretação de textos. Para todos os cargos: ética no serviço público."
        good={"roles":["Assistente Administrativo"],"topics":[{"subject":"Português","scope":"interpretação de textos","roles":["Assistente Administrativo"],"section":"Conhecimentos"},{"subject":"Ética","scope":"ética no serviço público","roles":["*"],"audience_evidence":"Para todos os cargos"}],"ambiguous":False}
        self.assertEqual(len(nc.parse_chunk(good,chunk)["topics"]),2)
        bad=dict(good,topics=[dict(good["topics"][0],scope="crase")])
        with self.assertRaises(ValueError):nc.parse_chunk(bad,chunk)
        bad=dict(good,topics=[dict(good["topics"][0],roles=["*"],audience_evidence="Cargo Assistente Administrativo")])
        with self.assertRaises(ValueError):nc.parse_chunk(bad,chunk)
        with self.assertRaises(ValueError):nc.parse_chunk(dict(good,ambiguous=True),chunk)
    def test_chunks_and_dedup(self):
        pages=[(1,"A"*5000),(2,"B"*6000),(3,"C"*4000)]
        rows=ns.chunks(pages,3000)
        self.assertTrue(all(len(x)<=3000 for x in rows))
        self.assertTrue(all(any(x in row for row in rows) for x in ("[PÁGINA 1]","[PÁGINA 2]","[PÁGINA 3]")))
        self.assertEqual(nc.material_key("exam","Português","Texto A","Banca"),nc.material_key("exam","português","Texto   A","banca"))
        self.assertNotEqual(nc.material_key("exam","Português","Texto A","Banca"),nc.material_key("other","Português","Texto A","Banca"))
        bundled={(ns.norm(x["subject"]),ns.norm(x["scope"])) for x in nutrition_library.catalog().values()}
        for role in pdf_catalog.ses_roles():
            self.assertTrue(all((ns.norm(row["subject"]),ns.norm(row["title"])) in bundled for n,row in pdf_catalog.ses_stages(role["id"]).items() if n<=25))
    def test_authorial_pdf(self):
        obj={k:["Explicação didática suficiente para teste estrutural. "+str(i) for i in range(n)] for k,n in (("simple",3),("theory",6),("examples",3),("traps",3),("review",4))}
        obj["questions"]=[dict(statement="Enunciado de teste estrutural da questão "+str(i),options=[],answer="C" if i%2 else "E",explanation="Justificativa de teste estrutural para o gabarito indicado.") for i in range(8)]
        data=nc.validate_lesson(obj,"CE")
        raw=nc.pdf_bytes(dict(subject="Língua Portuguesa",topic="Interpretação",scope="Interpretação",contest="Concurso teste",board="Cebraspe",source="https://example.gov.br/edital.pdf"),data)
        reader=PdfReader(BytesIO(raw));self.assertGreaterEqual(len(reader.pages),3)
        txt="".join(p.extract_text() for p in reader.pages)
        self.assertIn("Gabarito comentado",txt);self.assertIn("Questões autorais",txt)
        self.assertFalse(any(p.get("/Annots") for p in reader.pages))
        with self.assertRaises(ValueError):nc.validate_lesson(dict(obj,questions=obj["questions"][:3]),"CE")

if __name__=="__main__":unittest.main()
