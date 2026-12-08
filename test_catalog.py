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
