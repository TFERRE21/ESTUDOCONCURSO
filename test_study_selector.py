"""Regression: contest/role navigation and independent study progress."""
import os
import re
import unittest
os.environ["DATABASE_URL"]="sqlite:///:memory:"
os.environ["DB_CONNECTION_SOURCE"]="auto"
os.environ.setdefault("SECRET_KEY","ci-test-selector")
from app import app,db

class StudySelectorTest(unittest.TestCase):
    def setUp(self):
        app.config.update(TESTING=True,WTF_CSRF_ENABLED=False,SESSION_COOKIE_SECURE=False)
        with app.app_context():
            if db.engine.url.get_backend_name()!="sqlite" or db.engine.url.database!=":memory:":
                raise RuntimeError("Requires isolated in-memory DB")
            db.drop_all();db.create_all()
            app.extensions["national_motor"]["seed_ses"]()
            t=db.metadata.tables
            def add(table,**values):
                return db.session.execute(t[table].insert().values(**values)).inserted_primary_key[0]
            lead=add("national_lead",key="a"*64,url="https://example.gov.br/edital",title="Concurso de teste",board="Cebraspe",state="aberto")
            self.eid=add("national_exam",key="b"*64,lead_id=lead,title="Concurso de teste",board="Cebraspe",url="https://example.gov.br/edital",official_pdf="https://example.gov.br/edital.pdf",fingerprint="c"*64,state="programa extraído")
            self.rid=add("national_role",exam_id=self.eid,key="d"*64,name="Cargo de teste A")
            self.other=add("national_role",exam_id=self.eid,key="e"*64,name="Cargo de teste B")
            mid=add("national_material",key="f"*64,exam_id=self.eid,subject="Português",scope="Assunto de teste",state="pendente")
            for rid in (self.rid,self.other):
                add("national_step",role_id=rid,material_id=mid,ordinal=1,section="Gerais")
            db.session.commit()
        self.a=app.test_client();self.b=app.test_client()
        for client,email in ((self.a,"selector-a@example.com"),(self.b,"selector-b@example.com")):
            self.assertLess(client.post("/auth",data={"email":email,"password":"test-password-123","mode":"register"}).status_code,400)

    def open(self,client,path):
        result=client.get(path)
        self.assertEqual(result.status_code,200)
        return result.get_data(as_text=True)

    def options(self,html,field):
        return re.search(r'<select id="plan-'+field+r'"[^>]*>(.*?)</select>',html,re.S).group(1)

    def test_pdf_portal_groups_documents_and_roles(self):
        with app.app_context():
            tables=db.metadata.tables
            exam=tables["national_exam"];role=tables["national_role"];lead=tables["national_lead"]
            lid=db.session.execute(db.select(exam.c.lead_id).where(exam.c.id==self.eid)).scalar_one()
            second=db.session.execute(exam.insert().values(key="g"*64,lead_id=lid,title="Concurso de teste",board="Cebraspe",url="https://example.gov.br/edital",official_pdf="https://example.gov.br/edital2.pdf",fingerprint="h"*64,state="extraindo")).inserted_primary_key[0]
            rid=db.session.execute(role.insert().values(exam_id=second,key="i"*64,name="Cargo de outro documento")).inserted_primary_key[0]
            db.session.commit()
            cards=app.extensions["national_motor"]["catalog_groups"]()
            self.assertEqual(len(cards),1)
            self.assertEqual(cards[0]["documents"],2)
            self.assertEqual(cards[0]["roles"],3)
        portal=self.open(self.a,"/pdfs")
        self.assertIn("Concurso de teste",portal)
        self.assertEqual(portal.count(f'href="/pdfs/nacional/edital/{lid}"'),1)
        grouped=self.open(self.a,f"/pdfs/nacional/edital/{lid}")
        self.assertIn("Cargo de teste A",grouped)
        self.assertIn("Cargo de outro documento",grouped)
        landing=self.open(self.a,"/study-sheet")
        self.assertEqual(self.options(landing,"contest").count("Concurso de teste"),1)
        self.assertEqual(self.a.get(f"/study-sheet/select?contest=national:{self.eid}&role={rid}").location,f"/study-sheet/national/{rid}")
        role_page=self.open(self.a,f"/study-sheet/national/{rid}")
        self.assertIn("Cargo de outro documento",self.options(role_page,"role"))

    def test_bb_historical_contest_and_already_seeded_material(self):
        import bb_catalog as bb
        with app.app_context():
            motor=app.extensions["national_motor"]
            motor["seed_bb"]();card=motor["bb_card"]()
            motor["seed_bb"]();self.assertEqual(card,motor["bb_card"]())
            self.assertEqual((card["roles"],card["steps"],card["ready"]),(2,215,2))
            t=db.metadata.tables["national_role"]
            ids=dict(db.session.execute(db.select(t.c.name,t.c.id).where(t.c.exam_id==card["id"])).all())
        landing=self.open(self.a,"/study-sheet")
        self.assertIn("Banco do Brasil",self.options(landing,"contest"))
        self.assertNotIn('id="metric-total"',landing)
        portal=self.open(self.a,"/pdfs")
        self.assertIn("Banco do Brasil",portal)
        for name,rid in ids.items():
            path=f"/study-sheet/national/{rid}"
            self.assertEqual(self.a.get(f"/study-sheet/select?contest=national:{card['id']}&role={rid}").location,path)
            page=self.open(self.a,path)
            self.assertIn(name,page)
            self.assertIn("Edital verticalizado (PDF)",page)
            self.assertIn("Vendas e Negociação" if name==bb.COMMERCIAL else "Tecnologia da Informação",page)
            self.assertNotIn("Probabilidade e Estatística" if name==bb.COMMERCIAL else "Vendas e Negociação",page.split('<select id="filter-subject"')[-1].split("</select>")[0])
            self.assertEqual(self.open(self.a,f"/pdfs/nacional/cargo/{rid}").count("Etapa 1 —"),1)
            pdf=self.a.get(f"/pdfs/nacional/cargo/{rid}/edital-verticalizado.pdf")
            self.assertEqual(pdf.status_code,200)
            self.assertTrue(pdf.data.startswith(b"%PDF"))
        path=f"/study-sheet/national/{ids[bb.COMMERCIAL]}"
        page=self.open(self.a,path)
        version=re.search(r'data-stage="1" data-version="([^"]+)"',page).group(1)
        save=self.a.post(path+"/stage/1",json=dict(status="Concluído",studied_on="2026-12-18",questions="8",correct="7",minutes="30",notes="Meu BB pessoal",version=version,reviewed=False))
        self.assertEqual(save.status_code,200)
        self.assertEqual(save.json["metrics"]["completed"],1)
        self.assertNotIn("Meu BB pessoal",self.open(self.b,path))
        self.assertNotIn("Meu BB pessoal",self.open(self.a,f"/study-sheet/national/{ids[bb.TECHNOLOGY]}"))

    def test_selection_and_progress_scope(self):
        landing=self.open(self.a,"/study-sheet")
        self.assertIn("Selecione o concurso",self.options(landing,"contest"))
        self.assertNotIn("Monitor em Gestão Educacional",self.options(landing,"role"))
        self.assertNotIn('id="metric-total"',landing)
        self.assertNotIn('id="continuous-table"',landing)
        self.assertIn("Concurso de teste",self.options(landing,"contest"))
        self.assertEqual(self.a.get("/study-sheet/select?contest=seedf&role=monitor").location,"/study-sheet/seedf")
        self.assertEqual(self.a.get("/study-sheet?stage=1").location,"/study-sheet/seedf?stage=1")
        seedf=self.open(self.a,"/study-sheet/seedf")
        self.assertIn('id="metric-total"',seedf)
        self.assertIn("Monitor em Gestão Educacional",self.options(seedf,"role"))
        self.assertNotIn("Nutricionista",self.options(seedf,"role"))
        self.assertIn("Concurso de teste",self.options(seedf,"contest"))
        ses=self.open(self.a,"/study-sheet/ses/20")
        self.assertIn("Nutricionista",self.options(ses,"role"))
        self.assertNotIn("Monitor em Gestão Educacional",self.options(ses,"role"))
        self.assertEqual(self.a.get("/study-sheet/select?contest=ses&role=20").location,"/study-sheet/ses/20")
        self.assertEqual(self.a.get("/study-sheet/select?contest=seedf&role=20").status_code,400)
        path=f"/study-sheet/national/{self.rid}"
        page=self.open(self.a,path)
        self.assertIn("Cargo de teste A",self.options(page,"role"))
        self.assertIn("Cargo de teste B",self.options(page,"role"))
        self.assertNotIn("Nutricionista",self.options(page,"role"))
        self.assertIn("Assunto de teste",page)
        self.assertNotIn("Registrar erro",page)
        self.assertEqual(self.a.get(f"/study-sheet/select?contest=national:{self.eid}&role={self.rid}").location,path)
        version=re.search(r'data-stage="1" data-version="([^"]+)"',page).group(1)
        save=self.a.post(path+"/stage/1",json=dict(status="Concluído",studied_on="2026-12-17",questions="10",correct="9",minutes="20",notes="Progresso individual",version=version,reviewed=False))
        self.assertEqual(save.status_code,200)
        self.assertEqual(save.json["metrics"]["total"],10)
        self.assertEqual(save.json["metrics"]["completed"],1)
        self.assertIn("Progresso individual",self.open(self.a,path))
        for client,url in ((self.b,path),(self.a,f"/study-sheet/national/{self.other}"),(self.a,"/study-sheet/ses/20"),(self.a,"/study-sheet/seedf")):
            self.assertNotIn("Progresso individual",self.open(client,url))

if __name__=="__main__":unittest.main()
