import json
import unittest
from unittest.mock import patch
from flask import Flask,g
import chatgpt_plan as plan

class ChatGPTPlanTests(unittest.TestCase):
    def setUp(self):
        self.app=Flask(__name__)
        env=patch.dict("os.environ",{"AI_PROVIDER":"chatgpt_plan","ESTUDOCONCURSO_PERSONAL_LOCAL":"1"})
        env.start();self.addCleanup(env.stop)

    def test_scope_required(self):
        with self.assertRaises(ValueError):
            plan._tokens({"scope":"openid email","access_token":"fake","refresh_token":"fake","token_type":"Bearer","expires_in":3600})
    def test_requires_local_post_and_owner(self):
        with self.assertRaises(ValueError):plan.generate("test","test")
        with self.app.test_request_context("/",method="POST"):
            with self.assertRaises(ValueError):plan.generate("test","test")
        with self.app.test_request_context("/",method="GET"):
            g.siwc_owner=True
            with self.assertRaises(ValueError):plan.generate("test","test")
    def test_stream_never_falls_back_to_api_key(self):
        import io
        wire=b'data: {"type":"response.output_text.delta","delta":"OK"}\n\ndata: {"type":"response.completed"}\n\n'
        with self.app.test_request_context("/",method="POST"),patch.object(plan,"_active",return_value=({},{"model":"authorized-model","access_token":"test-oauth-token"})),patch.object(plan,"urlopen",return_value=io.BytesIO(wire)) as call:
            g.siwc_owner=True
            self.assertEqual(plan.generate("test","test"),"OK")
            req=call.call_args.args[0]
            body=json.loads(req.data)
            self.assertEqual(req.full_url,"https://api.openai.com/v1/responses")
            self.assertFalse(body["store"])
            self.assertTrue(body["stream"])
            self.assertEqual(req.get_header("Authorization"),"Bearer test-oauth-token")
            self.assertNotIn("max_output_tokens",body)
    def test_incomplete_stream_is_rejected(self):
        import io
        with self.app.test_request_context("/",method="POST"),patch.object(plan,"_active",return_value=({},{"model":"authorized-model","access_token":"fake"})),patch.object(plan,"urlopen",return_value=io.BytesIO(b'data: {"type":"response.output_text.delta","delta":"partial"}\n\n')):
            g.siwc_owner=True
            with self.assertRaises(ValueError):plan.generate("test","test")

if __name__=="__main__":unittest.main()
