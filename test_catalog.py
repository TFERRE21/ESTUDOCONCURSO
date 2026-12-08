import os
import unittest
os.environ["DATABASE_URL"]="sqlite:///:memory:"
os.environ.setdefault("SECRET_KEY","test-key-only")
from app import app,db

class CatalogTest(unittest.TestCase):
    def setUp(self):
        app.config.update(TESTING=True,WTF_CSRF_ENABLED=False,SESSION_COOKIE_SECURE=False)
        self.client=app.test_client()
        with app.app_context():
            db.drop_all()
            db.create_all()
    def register(self,email):
        return self.client.post("/auth",data={"email":email,"password":"test-password-123","mode":"register"})
    def test_catalog_flow(self):
        self.assertEqual(self.register("first@example.com").status_code,302)
        response=self.client.post("/catalog/create",data={"organ":"Órgão de teste","state":"DF","status":"Não verificado"})
        detail=response.headers["Location"]
        response=self.client.post(detail+"/role",data={"name":"Cargo de teste"})
        prep=response.headers["Location"]
        self.assertEqual(self.client.get(prep).status_code,200)
        self.client.post(prep+"/syllabus",data={"items":'[{"bloco":"Básicos","disciplina":"Português","assunto":"Sintaxe","subassunto":"Sujeito","original":"Sujeito"}]'})
        self.assertIn("Sujeito",self.client.get(prep).get_data(as_text=True))
        self.client.post(prep+"/enroll")
        self.assertIn("Cargo de teste",self.client.get("/my-contests").get_data(as_text=True))
        self.assertEqual(self.client.post("/learn/1",data={"studied":"on","minutes":"20"}).status_code,302)
        self.assertIn("100%",self.client.get(prep).get_data(as_text=True))
        self.client.post("/logout")
        self.register("second@example.com")
        self.assertEqual(self.client.get(prep).status_code,404)
        self.assertEqual(self.client.get("/learn/1").status_code,404)
        self.assertEqual(self.client.get("/train/1").status_code,404)

    def test_weight_sheet_and_materials(self):
        import json
        self.register("weight@example.com")
        detail=self.client.post("/catalog/create",data={"organ":"Órgão de teste"}).headers["Location"]
        prep=self.client.post(detail+"/role",data={"name":"Cargo"}).headers["Location"]
        items=[{"bloco":"Básicos","disciplina":subject,"assunto":"Legislação","subassunto":title,"original":title} for subject,title in [("Português","Sintaxe"),("Legislação","Lei Complementar 840")]]
        self.client.post(prep+"/syllabus",data={"items":json.dumps(items)})
        html=self.client.get(prep).get_data(as_text=True)
        self.assertIn("Planilha estratégica",html)
        self.assertIn("Não informado",html)
        self.assertEqual(self.client.post(prep+"/weight",data={"subject":"Legislação","points":"30","source":"https://example.org/edital"}).status_code,302)
        self.assertEqual(self.client.post(prep+"/weight",data={"subject":"Português","points":"10","source":"https://example.org/edital"}).status_code,302)
        html=self.client.get(prep).get_data(as_text=True)
        self.assertIn("75.0%",html)
        self.assertIn("25.0%",html)
        self.assertEqual(self.client.post(prep+"/weight",data={"subject":"Português","points":"nan","source":"https://example.org/edital"}).status_code,400)
        self.assertEqual(self.client.get("/learn/2").status_code,200)
        self.assertIn("LC 840/2011",self.client.get("/learn/2").get_data(as_text=True))
        self.assertEqual(self.client.post("/learn/2/resource",data={"title":"Apostila","url":"https://example.org/material.pdf"}).status_code,302)
        self.assertIn("Apostila",self.client.get("/learn/2").get_data(as_text=True))
        self.client.post("/logout")
        self.client.post("/auth",data={"email":"weight@example.com","password":"test-password-123","mode":"login"})
        self.assertIn("Apostila",self.client.get("/learn/2").get_data(as_text=True))
        self.assertIn("75.0%",self.client.get(prep).get_data(as_text=True))
        self.client.post("/logout")
        self.register("other@example.com")
        self.assertEqual(self.client.post(prep+"/weight",data={"subject":"Português","points":"20","source":"https://example.org/edital"}).status_code,404)
        self.assertEqual(self.client.post("/learn/2/resource",data={"title":"Outro","url":"https://example.org"}).status_code,404)
