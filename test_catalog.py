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

    def test_hyphen_training_refresh_and_levels(self):
        import json
        self.register("student@example.com")
        detail=self.client.post("/catalog/create",data={"organ":"Teste","board":"Quadrix"}).headers["Location"]
        prep=self.client.post(detail+"/role",data={"name":"Cargo"}).headers["Location"]
        self.client.post(prep+"/syllabus",data={"items":json.dumps([{"bloco":"Básicos","disciplina":"Língua Portuguesa","assunto":"Ortografia","subassunto":"Hífen","original":"Hífen"}])})
        html=self.client.get("/learn/1").get_data(as_text=True)
        self.assertIn("Como estudar",html)
        self.assertIn("antirracismo",html)
        self.assertIn("8 questões disponíveis",html)
        with app.app_context():
            from app import Question
            self.assertEqual(Question.query.count(),24)
        self.assertEqual(self.client.get("/train/1?level=1").status_code,200)
        with self.client.session_transaction() as sess:
            pending=dict(sess["pending"])
        self.client.get("/train/1?level=1")
        with self.client.session_transaction() as sess:
            self.assertEqual(sess["pending"],pending)
        self.client.post("/logout")
        self.assertEqual(self.client.get("/learn/1").status_code,302)
        response=self.client.post("/auth",data={"email":"student@example.com","password":"test-password-123","mode":"login","remember":"1"})
        self.assertTrue(response.headers["Location"].endswith("/learn/1"))
        self.assertIn("Como estudar",self.client.get("/learn/1").get_data(as_text=True))


    def test_auth_page_and_template_compilation(self):
        with app.app_context():
            for name in ("page.html","catalog.html"):
                app.jinja_env.get_template(name)
        response=self.client.get("/auth")
        self.assertEqual(response.status_code,200)
        self.assertIn("Entrar",response.get_data(as_text=True))
