import os
import unittest
from unittest.mock import patch
os.environ["DATABASE_URL"]="sqlite:///:memory:"
os.environ.setdefault("SECRET_KEY","test-key-only")
from app import app,db

class QuestionCenterTest(unittest.TestCase):
    def setUp(self):
        app.config.update(TESTING=True,WTF_CSRF_ENABLED=False,SESSION_COOKIE_SECURE=False)
        self.client=app.test_client()
        with app.app_context():
            db.drop_all()
            db.create_all()
        self.client.post("/auth",data={"email":"battery@example.com","password":"test-password-123","mode":"register"})
    def test_empty_battery_recovery_partial_batch_and_answer(self):
        with patch.dict(os.environ,{"AI_PROVIDER":"groq","GROQ_API_KEY":"test-not-real"}):
            response=self.client.post("/questions",data={"stage":1,"board":"Quadrix","fmt":"CE","level":"Misto","consent":"1"})
            self.assertEqual(response.status_code,302)
            path=response.headers["Location"].split("?")[0]
            page=self.client.get(path)
            self.assertEqual(page.status_code,200)
            self.assertIn("if(true&&stats.generated<50)generate()",page.get_data(as_text=True))
            self.assertEqual(self.client.get(path+"/state").json["generated"],0)
            valid={"statement":"Na ortografia, a palavra micro-ondas tem hífen.","options":[],"answer":"C","explanation":"O prefixo termina na mesma vogal que inicia o segundo elemento, por isso emprega-se hífen."}
            with patch("learning._json",return_value={"questions":[valid,valid,{"answer":"X"}]}):
                data=self.client.post(path+"/generate",json={}).json
            self.assertTrue(data["ok"])
            self.assertEqual(data["generated"],1)
            state=self.client.get(path+"/state").json
            self.assertNotIn("answer",state["question"])
            qid=state["question"]["id"]
            result=self.client.post(path+"/answer",json={"id":qid,"choice":"C"}).json
            self.assertEqual(result["correct"],1)
            self.assertEqual(result["question"]["answer"],"C")
            result=self.client.post(path+"/answer",json={"id":qid,"choice":"E"}).json
            self.assertEqual(result["correct"],1)
            self.assertEqual(result["answered"],1)
            self.client.post("/logout")
            self.client.post("/auth",data={"email":"other@example.com","password":"test-password-123","mode":"register"})
            self.assertEqual(self.client.get(path+"/state").status_code,404)
