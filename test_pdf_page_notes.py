"""Regression tests for side notes, using only an in-memory database."""
import os
import unittest
from io import BytesIO
os.environ["DATABASE_URL"]="sqlite:///:memory:"
os.environ["DB_CONNECTION_SOURCE"]="auto"
os.environ.setdefault("SECRET_KEY","test-key-only")
from app import app,db,User
from pypdf import PdfWriter

class PDFPageNotesTest(unittest.TestCase):
    def setUp(self):
        app.config.update(TESTING=True,WTF_CSRF_ENABLED=False,SESSION_COOKIE_SECURE=False)
        self.client=app.test_client()
        with app.app_context():
            if db.engine.url.get_backend_name()!="sqlite" or db.engine.url.database!=":memory:":
                raise RuntimeError("Test requires an isolated in-memory database.")
            db.drop_all()
            db.create_all()
        response=self.client.post("/auth",data={"email":"notes@example.com","password":"test-password-123","mode":"register"})
        self.assertLess(response.status_code,400)
        writer=PdfWriter()
        for _ in range(2):writer.add_blank_page(width=595,height=842)
        raw=BytesIO();writer.write(raw)
        with app.app_context():
            user=User.query.filter_by(email="notes@example.com").one()
            table=db.metadata.tables["study_pdf"]
            result=db.session.execute(table.insert().values(user_id=user.id,title="PDF de teste",data=raw.getvalue(),pages=2))
            self.pid=result.inserted_primary_key[0]
            db.session.commit()
        self.path="/pdfs/"+str(self.pid)

    def post_note(self,page,text,version):
        return self.client.post(self.path+"/notes/"+str(page),json={"text":text,"version":version})

    def test_notes_per_page_persist_and_conflict(self):
        page=self.client.get(self.path)
        self.assertEqual(page.status_code,200)
        self.assertIn("pdf_page_notes.js",page.get_data(as_text=True))
        initial=self.client.get(self.path+"/notes/1").json
        self.assertEqual((initial["text"],initial["version"]),("",0))
        self.assertEqual(initial["style"]["fontSize"],24)
        r=self.post_note(1,"Resumo da primeira página.\nMacete: atenção!",0)
        self.assertEqual(r.status_code,200)
        self.assertEqual(r.json["version"],1)
        self.assertEqual(self.post_note(2,"Outra página",0).status_code,200)
        self.assertEqual(self.client.get(self.path+"/notes/1").json["text"],"Resumo da primeira página.\nMacete: atenção!")
        stale=self.post_note(1,"Texto de uma aba antiga",0)
        self.assertEqual(stale.status_code,409)
        self.assertEqual(stale.json["version"],1)
        self.assertEqual(self.client.get(self.path+"/page/1").json,{"items":[]})
        download=self.client.get(self.path+"/notes-export")
        self.assertEqual(download.status_code,200)
        self.assertIn("Outra página",download.data.decode("utf-8-sig"))
        self.assertEqual(self.post_note(3,"Página inexistente",0).status_code,404)
        self.assertEqual(self.post_note(1,"",1).json["version"],2)
        self.assertEqual(self.client.get(self.path+"/notes/2").json["text"],"Outra página")

    def test_typography_preserves_existing_text_and_versions(self):
        self.assertEqual(self.post_note(1,"Texto existente",0).status_code,200)
        url=self.path+"/notes/1"
        initial=self.client.get(url).json
        style=dict(initial["style"],fontSize=38,font="serif",bold=True,italic=True,color="#b91c1c")
        saved=self.client.post(url,json={"text":initial["text"],"version":1,"style":style})
        self.assertEqual(saved.status_code,200)
        self.assertEqual(saved.json["version"],2)
        self.assertEqual(saved.json["text"],"Texto existente")
        self.assertEqual(self.client.get(url).json["style"],style)
        self.assertEqual(self.client.get(self.path+"/notes/2").json["style"]["fontSize"],24)
        self.assertEqual(self.post_note(1,"Texto novo",1).status_code,409)
        self.assertEqual(self.post_note(1,"Texto novo",2).status_code,200)
        self.assertEqual(self.client.get(url).json["style"],style)
        bad=self.client.post(url,json={"text":"Texto novo","version":3,"style":dict(style,fontSize=1000)})
        self.assertEqual(bad.status_code,400)
        self.assertEqual(self.client.get(url).json["version"],3)

    def test_video_panel_and_authorized_search(self):
        from unittest.mock import patch
        html=self.client.get(self.path).get_data(as_text=True)
        self.assertIn('id="pdf-video-panel"',html)
        self.assertIn('pdf_video_panel.js',html)
        endpoint=self.path+"/video-search"
        self.assertEqual(self.client.post(endpoint,json={"query":"Direito Constitucional"}).status_code,400)
        results=[{"id":"C3AE9hbSYUU","title":"Aula de teste","channel":"Canal teste"}]
        with patch("pdf_video_search.search",return_value=results) as search:
            response=self.client.post(endpoint,json={"query":"Direito Constitucional","consent":True})
            self.assertEqual(response.status_code,200)
            self.assertEqual(response.json["videos"],results)
            search.assert_called_once_with("Direito Constitucional")
            self.assertEqual(self.client.post(endpoint,json={"query":"x"*301,"consent":True}).status_code,400)
            self.client.post("/logout")
            self.assertEqual(self.client.post(endpoint,json={"query":"Direito Constitucional","consent":True}).status_code,401)

    def test_access_and_restore(self):
        self.assertEqual(self.post_note(1,"Preservar",0).status_code,200)
        self.assertEqual(self.client.post(self.path+"/delete").status_code,302)
        self.assertEqual(self.client.get(self.path+"/notes/1").status_code,404)
        self.assertEqual(self.client.post(self.path+"/restore").status_code,302)
        self.assertEqual(self.client.get(self.path+"/notes/1").json["text"],"Preservar")
        self.client.post("/logout")
        self.client.post("/auth",data={"email":"other-notes@example.com","password":"test-password-123","mode":"register"})
        self.assertEqual(self.client.get(self.path+"/notes/1").status_code,404)
        self.assertEqual(self.post_note(1,"Não autorizado",1).status_code,404)
        self.assertEqual(self.client.get(self.path+"/notes-export").status_code,404)

if __name__=="__main__":
    unittest.main()
