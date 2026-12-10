import os
import unittest
from unittest.mock import patch
os.environ["DATABASE_URL"]="sqlite:///:memory:"
os.environ.setdefault("SECRET_KEY","test-key-only")
from app import app,db

class QuestionCenterTest(unittest.TestCase):
    def setUp(self):
        app.config.update(TESTING=True,WTF_CSRF_ENABLED=False,SESSION_COOKIE_SECURE=False)
        previous=app.config.get("QUESTION_CENTER_ENABLED",False)
        self.addCleanup(app.config.__setitem__,"QUESTION_CENTER_ENABLED",previous)
        app.config["QUESTION_CENTER_ENABLED"]=True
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
            page=self.client.get(path+"?generate=1")
            self.assertEqual(page.status_code,200)
            self.assertIn("if(true&&stats.generated<50",page.get_data(as_text=True))
            self.assertEqual(self.client.get(path+"/state").json["generated"],0)
            valid={"statement":"Na ortografia, a palavra micro-ondas tem hífen.","options":[],"answer":"C","explanation":"O prefixo termina na mesma vogal que inicia o segundo elemento, por isso emprega-se hífen."}
            with patch("learning._json",return_value={"questions":[valid,valid,{"answer":"X"}]}):
                data=self.client.post(path+"/generate",json={"consent":"1"}).json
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

    def test_groq_model_fallback(self):
        import json
        from io import BytesIO
        from urllib.error import HTTPError
        import learning
        calls=[]
        def response(req,timeout):
            payload=json.loads(req.data)
            calls.append(payload["model"])
            if len(calls)==1:
                raise HTTPError(req.full_url,403,"Forbidden",{},BytesIO(b'{"error":{"code":"model_permission_blocked_project"}}'))
            return BytesIO(json.dumps({"choices":[{"finish_reason":"stop","message":{"content":"{\"ok\":true}"}}]}).encode())
        with patch.dict(os.environ,{"AI_PROVIDER":"groq","GROQ_API_KEY":"test-not-real","GROQ_MODEL":"openai/gpt-oss-120b","GROQ_FALLBACK_MODELS":"openai/gpt-oss-20b"}), patch("learning.urllib.request.urlopen",side_effect=response):
            self.assertEqual(learning._json("Teste",{}),{"ok":True})
        self.assertEqual(calls,["openai/gpt-oss-120b","openai/gpt-oss-20b"])

    def test_groq_invalid_key_does_not_retry(self):
        from io import BytesIO
        from urllib.error import HTTPError
        import learning
        with patch.dict(os.environ,{"AI_PROVIDER":"groq","GROQ_API_KEY":"test-not-real","GROQ_MODEL":"openai/gpt-oss-120b","GROQ_FALLBACK_MODELS":"openai/gpt-oss-20b"}), patch("learning.urllib.request.urlopen",side_effect=HTTPError("https://api.groq.com/",401,"Unauthorized",{},BytesIO(b'{}'))) as call:
            with self.assertRaisesRegex(ValueError,"401"):learning._json("Teste",{})
            self.assertEqual(call.call_count,1)

    def test_research_and_import_without_ai(self):
        import json
        with patch.dict(os.environ,{"AI_PROVIDER":"groq","GROQ_API_KEY":""}):
            response=self.client.post("/questions",data={"stage":1,"board":"Quadrix","fmt":"CE","level":"Misto","mode":"research"})
            self.assertEqual(response.status_code,302)
            path=response.headers["Location"].split("?")[0]
            self.assertIn("google.com/search",self.client.get(path).get_data(as_text=True))
            items=[{"statement":"Enunciado autoral utilizado somente neste teste.","answer":"C","explanation":"Comentário de teste.","options":[]}]
            self.assertEqual(self.client.post(path+"/import",data={"source":"https://example.org/prova","permission":"1","items":json.dumps(items)}).status_code,302)
            state=self.client.get(path+"/state").json
            self.assertEqual(state["generated"],1)
            self.assertNotIn("answer",state["question"])
            qid=state["question"]["id"]
            self.assertIn("https://example.org/prova",self.client.post(path+"/answer",json={"id":qid,"choice":"C"}).json["question"]["explanation"])
            self.client.post(path+"/import",data={"source":"https://example.org/prova","permission":"1","items":json.dumps(items)})
            self.assertEqual(self.client.get(path+"/state").json["generated"],1)

    def test_real_questions_no_ai(self):
        import real_questions
        item={"qCode":"Q-7KD4M2P","banca":"QUADRIX","orgao":"Órgão teste","ano":2022,"cargo":"Cargo teste","enunciado":"Enunciado sintético para testar a integração.","opcaoA":"Certo","opcaoB":"Errado","gabarito":"B","comentario":"Comentário sintético."}
        parsed=real_questions.normalize_question(item,"CE")
        self.assertEqual(parsed["answer"],"E")
        self.assertIsNone(real_questions.normalize_question(item,"ABCDE"))
        self.assertIsNone(real_questions.normalize_question(dict(item,anulada=True),"CE"))
        with patch.dict(os.environ,{"QAPI_KEY":"test-only","QAPI_ALLOWED_EMAIL":"battery@example.com","GROQ_API_KEY":""}):
            response=self.client.post("/questions",data={"stage":1,"board":"Quadrix","fmt":"CE","level":"Misto","mode":"real"})
            self.assertEqual(response.status_code,302)
            path=response.headers["Location"].split("?")[0]
            self.assertIn("Questões fornecidas por QAPI",self.client.get(path).get_data(as_text=True))
            with patch("real_questions.page",return_value=([parsed],False,1)) as call:
                result=self.client.post(path+"/real-fetch",json={"consent":"1"}).json
                self.assertTrue(result["ok"])
                self.assertEqual(result["generated"],1)
                self.client.post(path+"/real-fetch",json={"consent":"1"})
                self.assertEqual(call.call_count,1)
            state=self.client.get(path+"/state").json
            self.assertEqual(state["question"]["source_code"],"Q-7KD4M2P")
            self.assertNotIn("answer",state["question"])
            result=self.client.post(path+"/answer",json={"id":state["question"]["id"],"choice":"E"}).json
            self.assertEqual(result["correct"],1)
            self.assertIn("Questões fornecidas por QAPI",result["question"]["explanation"])
            self.assertEqual(self.client.post(path+"/generate",json={"consent":"1"}).status_code,400)

    def test_question_center_disabled_in_production(self):
        app.config["QUESTION_CENTER_ENABLED"]=False
        response=self.client.get("/questions")
        self.assertEqual(response.status_code,302)
        self.assertTrue(response.headers["Location"].endswith("/study-sheet"))
        response=self.client.post("/questions/1/generate",json={"consent":"1"})
        self.assertEqual(response.status_code,410)
        with app.app_context():
            self.assertIn("battery_question",db.metadata.tables)
