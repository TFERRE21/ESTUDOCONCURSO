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


    def test_free_contest_search_without_api_key(self):
        from unittest.mock import patch
        from io import BytesIO
        self.register("search@example.com")
        rss=b'<rss><channel><item><title>Concurso de teste</title><link>https://news.google.com/rss/articles/test</link><pubDate>Tue, 08 Dec 2026 12:00:00 GMT</pubDate><source>Fonte de teste</source></item></channel></rss>'
        with patch.dict(os.environ,{"AI_PROVIDER":"groq","GROQ_API_KEY":""}):
            self.assertIn("Pesquisar gratuitamente",self.client.get("/contest-search").get_data(as_text=True))
            with patch("learning.urllib.request.urlopen",return_value=BytesIO(rss)):
                response=self.client.post("/contest-search",data={"query":"Distrito Federal"})
        self.assertEqual(response.status_code,200)
        self.assertIn("Concurso de teste",response.get_data(as_text=True))

    def test_groq_json_response(self):
        import json
        from io import BytesIO
        from unittest.mock import patch
        import learning
        raw=json.dumps({"choices":[{"finish_reason":"stop","message":{"content":json.dumps({"ok":True})}}]}).encode()
        with patch.dict(os.environ,{"AI_PROVIDER":"groq","GROQ_API_KEY":"test-not-real"}):
            with patch("learning.urllib.request.urlopen",return_value=BytesIO(raw)) as call:
                self.assertEqual(learning._json("Teste",{}),{"ok":True})
                self.assertTrue(call.call_args.args[0].full_url.startswith("https://api.groq.com/"))


    def test_study_center_history_and_flashcards(self):
        import json
        from unittest.mock import patch
        self.register("coach@example.com")
        detail=self.client.post("/catalog/create",data={"organ":"Teste","board":"Quadrix"}).headers["Location"]
        prep=self.client.post(detail+"/role",data={"name":"Cargo"}).headers["Location"]
        self.client.post(prep+"/enroll")
        self.client.post(prep+"/syllabus",data={"items":json.dumps([{"bloco":"Básicos","disciplina":"Português","assunto":"Sintaxe","subassunto":"Sujeito","original":"Sujeito"}])})
        with app.app_context():
            app.jinja_env.get_template("study_center.html")
        self.assertEqual(self.client.get("/study-center?item=1").status_code,200)
        with patch.dict(os.environ,{"AI_PROVIDER":"groq","GROQ_API_KEY":"test-only"}), patch("study_center.coach",return_value={"title":"Aula salva","sections":[{"heading":"Teoria","text":"Identifique o verbo."}]}):
            response=self.client.post("/study-center",data={"item":1,"mode":"tutor","prompt":"Como identificar o sujeito?","consent":"1"},follow_redirects=True)
            self.assertIn("Aula salva",response.get_data(as_text=True))
        with patch.dict(os.environ,{"AI_PROVIDER":"groq","GROQ_API_KEY":"test-only"}), patch("study_center.cards",return_value=[("Pergunta","Resposta")]):
            from app import db
            with app.app_context():
                db.session.execute(db.metadata.tables["ai_usage"].delete())
                db.session.commit()
            response=self.client.post("/study-center",data={"item":1,"mode":"cards","consent":"1"},follow_redirects=True)
            self.assertIn("Pergunta",response.get_data(as_text=True))
        response=self.client.post("/study-center/card/1",data={"rating":"good"},follow_redirects=True)
        self.assertNotIn("<strong>Pergunta</strong>",response.get_data(as_text=True))
        self.client.post("/logout")
        self.register("other-coach@example.com")
        self.assertEqual(self.client.get("/study-center?item=1").status_code,404)
        self.assertEqual(self.client.post("/study-center/card/1",data={"rating":"again"}).status_code,404)
        self.assertNotIn("Aula salva",self.client.get("/study-center").get_data(as_text=True))


    def test_session_refresh_and_account_identity(self):
        from app import User
        response=self.client.post("/auth",data={"email":"session@example.com","password":"test-password-123","mode":"register","remember":"1"})
        self.assertEqual(response.status_code,302)
        self.assertIn("Expires=",response.headers.get("Set-Cookie",""))
        with self.client.session_transaction() as sess:
            self.assertTrue(sess.permanent)
            self.assertIn("account_stamp",sess)
        for _ in range(3):
            self.assertEqual(self.client.get("/").status_code,200)
        with app.app_context():
            u=User.query.filter_by(email="session@example.com").one()
            u.email="different@example.com"
            db.session.commit()
        self.assertEqual(self.client.get("/").status_code,302)
        self.assertIn("sessão anterior",self.client.get("/auth").get_data(as_text=True))

    def test_missing_training_shows_recovery(self):
        self.register("missing@example.com")
        response=self.client.get("/train/99999?level=1")
        self.assertEqual(response.status_code,404)
        self.assertIn("Meus concursos",response.get_data(as_text=True))

    def test_persistent_storage_guard_and_backup(self):
        import sqlite3
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from unittest.mock import patch
        from storage import database_path,backup_sqlite
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            old=root/"instance"
            volume=root/"volume"
            volume.mkdir()
            with patch.dict(os.environ,{"DATA_DIR":"","REQUIRE_PERSISTENT_STORAGE":"1"}):
                with self.assertRaises(RuntimeError):database_path(old)
            old.mkdir()
            source=old/"estudo.sqlite3"
            with sqlite3.connect(source) as con:
                con.execute("CREATE TABLE sample (name TEXT)")
                con.execute("INSERT INTO sample VALUES ('preserved')")
            with patch.dict(os.environ,{"DATA_DIR":str(volume),"ALLOW_NEW_DATABASE":"0"}):
                with self.assertRaises(RuntimeError):database_path(old)
                target=backup_sqlite(source,volume/"estudo.sqlite3")
                self.assertEqual(database_path(old),target)
                with sqlite3.connect(target) as con:self.assertEqual(con.execute("SELECT name FROM sample").fetchone(),("preserved",))
                with self.assertRaises(RuntimeError):backup_sqlite(source,target)
