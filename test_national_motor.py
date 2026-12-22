"""HTTP/DB integration: no network, no Groq calls, isolated in-memory DB."""
import os
import unittest
os.environ["DATABASE_URL"]="sqlite:///:memory:"
os.environ["DB_CONNECTION_SOURCE"]="auto"
os.environ.setdefault("SECRET_KEY","ci-test-motor")
from app import app,db

class TestNationalMotor(unittest.TestCase):
    def setUp(self):
        app.config.update(TESTING=True,WTF_CSRF_ENABLED=False,SESSION_COOKIE_SECURE=False)
        with app.app_context():
            if db.engine.url.get_backend_name()!="sqlite" or db.engine.url.database!=":memory:":raise RuntimeError("Test requires isolated memory database")
            db.drop_all();db.create_all()
            app.extensions["national_motor"]["seed_ses"]()
            app.extensions["national_motor"]["seed_ses"]()
            role=db.metadata.tables["national_role"];step=db.metadata.tables["national_step"]
            self.sid=db.session.execute(db.select(step.c.id).join(role,role.c.id==step.c.role_id).where(role.c.ses_code==1,step.c.ordinal==1)).scalar_one()
            self.assertEqual(db.session.execute(db.select(db.func.count()).select_from(role)).scalar_one(),25)
        self.a=app.test_client();self.b=app.test_client()
        for client,email in ((self.a,"motor-a@example.com"),(self.b,"motor-b@example.com")):
            self.assertLess(client.post("/auth",data={"email":email,"password":"test-password-123","mode":"register"}).status_code,400)
    def test_library_and_unique_private_copies(self):
        self.assertEqual(self.a.get("/pdfs/nacional").status_code,200)
        self.assertEqual(self.a.get("/pdfs/ses/1").status_code,200)
        self.assertIn("Apostila autoral reaproveitada",self.a.get("/pdfs/ses/1").get_data(as_text=True))
        self.assertEqual(self.a.get("/pdfs/ses/20").status_code,200)
        url=f"/pdfs/nacional/etapa/{self.sid}/abrir"
        first=self.a.post(url);self.assertEqual(first.status_code,302);pa=first.location
        self.assertEqual(self.a.post(url).location,pa)
        pb=self.b.post(url).location
        self.assertNotEqual(pa,pb)
        self.assertEqual(self.a.get(pa).status_code,200)
        self.assertEqual(self.b.get(pa).status_code,404)
        self.assertEqual(self.a.post(pa+"/notes/1",json={"text":"Marca privada","version":0}).status_code,200)
        self.assertEqual(self.b.get(pb+"/notes/1").json["text"],"")
        self.assertEqual(self.a.get(pa+"/original").data,self.b.get(pb+"/original").data)
        self.assertEqual(self.a.get(pa+"/export?print=1").status_code,200)
        self.assertNotIn("Apostila autoral reaproveitada",self.a.get("/pdfs/seedf/estudos").get_data(as_text=True))
        self.assertEqual(self.a.post(pa+"/delete").status_code,302)
        self.assertEqual(self.a.get(pa).status_code,404)
        self.assertEqual(self.b.get(pb).status_code,200)
        self.assertEqual(self.a.post(pa+"/restore").status_code,302)
        self.assertEqual(self.a.get(pa+"/notes/1").json["text"],"Marca privada")

    def test_curated_df_publication_and_private_annotations(self):
        import seedf_integrated
        with app.app_context():
            motor=app.extensions["national_motor"]
            motor["seed_seedf_integrated"]()
            motor["seed_seedf_df_materials"]()
            motor["seed_seedf_df_materials"]()
            t=db.metadata.tables
            e,r,st=t["national_exam"],t["national_role"],t["national_step"]
            rid,sid=db.session.execute(db.select(r.c.id,st.c.id).select_from(st.join(r,st.c.role_id==r.c.id).join(e,r.c.exam_id==e.c.id)).where(e.c.key==seedf_integrated.KEY,st.c.ordinal==36)).one()
        health=self.a.get("/health").json["seedf_edital_50_integrado"]
        self.assertEqual(health["df_apostilas_prontas"],10)
        self.assertEqual(health["df_questoes"],204)
        self.assertGreaterEqual(health["df_paginas"],90)
        page=self.a.get(f"/pdfs/nacional/cargo/{rid}")
        self.assertEqual(page.status_code,200)
        self.assertIn("12 questões autorais C/E",page.get_data(as_text=True))
        url=f"/pdfs/nacional/etapa/{sid}/abrir"
        pa=self.a.post(url).location
        pb=self.b.post(url).location
        self.assertNotEqual(pa,pb)
        self.assertEqual(self.a.post(pa+"/notes/1",json={"text":"Minha anotação DF","version":0}).status_code,200)
        with app.app_context():
            app.extensions["national_motor"]["seed_seedf_df_materials"]()
        self.assertEqual(self.a.get(pa+"/notes/1").json["text"],"Minha anotação DF")
        self.assertEqual(self.b.get(pb+"/notes/1").json["text"],"")
        self.assertEqual(self.a.get(pa+"/original").data,self.b.get(pb+"/original").data)
        self.assertEqual(self.a.get(f"/pdfs/nacional/etapa/{sid}/original").status_code,200)

if __name__=="__main__":unittest.main()
