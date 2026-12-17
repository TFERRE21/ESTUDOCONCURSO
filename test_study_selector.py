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

    def test_selection_and_progress_scope(self):
        seedf=self.open(self.a,"/study-sheet")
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
        for client,url in ((self.b,path),(self.a,f"/study-sheet/national/{self.other}"),(self.a,"/study-sheet/ses/20"),(self.a,"/study-sheet")):
            self.assertNotIn("Progresso individual",self.open(client,url))

if __name__=="__main__":unittest.main()
