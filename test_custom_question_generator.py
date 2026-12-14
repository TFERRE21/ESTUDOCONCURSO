import unittest
from unittest.mock import patch
from question_center import generate_batch

class CustomQuestionGeneratorTests(unittest.TestCase):
    def test_uses_selected_contest_and_quantity(self):
        ctx={"subject":"Direito Constitucional","topic":"Art. 206","contest":"Concurso escolhido","board":"Quadrix","education":"Superior","level":"Avançado"}
        question={"statement":"O ensino público observa o princípio da gestão democrática.","options":[],"answer":"C","explanation":"O art. 206, VI, da Constituição prevê a gestão democrática do ensino público, na forma da lei."}
        with patch("question_center.learning._json",return_value={"questions":[question]}) as call:
            self.assertEqual(len(generate_batch(ctx,[],"CE",1)),1)
            prompt,data=call.call_args.args
            self.assertEqual(data["contest"],ctx["contest"])
            self.assertEqual(data["quantity"],1)
            self.assertEqual(data["education"],"Superior")
            self.assertNotIn("SEEDF",prompt)
    def test_duplicate_questions_rejected(self):
        question={"statement":"O ensino público observa o princípio da gestão democrática.","options":[],"answer":"C","explanation":"A Constituição Federal prevê esse princípio no art. 206."}
        with patch("question_center.learning._json",return_value={"questions":[question]}):
            with self.assertRaises(ValueError):generate_batch({},[question["statement"]],"CE",1)

if __name__=="__main__":unittest.main()
