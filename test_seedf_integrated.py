import json
import unittest
from datetime import date,datetime
from types import SimpleNamespace
from stage_summary import summarize_stages
import seedf_integrated as c

class IntegratedPlanTest(unittest.TestCase):
    def test_plan(self):
        rows=c.stages()
        self.assertEqual(len(rows),221)
        keys=[(r["subject"],r["scope"]) for r in rows]
        self.assertEqual(len(keys),len(set(keys)))
        mapped=[i for r in rows for i in r["legacy"]]
        self.assertEqual(len(mapped),len(set(mapped)))
        self.assertTrue(all(1<=n<=272 for n in mapped))
        self.assertTrue(set([1,2,3,4,5,15,16,20,23,24,25,26]).issubset(mapped))
        self.assertNotIn(21,mapped)  # Former ensino fundamental DCN isn't explicitly in these roles.
        refs=" ".join(r["ref"] for r in rows)
        for section in ["22.2.2.1","22.2.2.2","22.2.2.4","22.2.3.2.1","22.2.3.2.2","22.2.4.4.1","22.2.4.4.2"]:
            self.assertIn(section,refs)
        self.assertEqual(c.metadata()["common"],106)
        self.assertTrue(c.vertical_pdf().startswith(b"%PDF"))

    def test_inherit_and_override(self):
        blank=summarize_stages({1:[1]}, {}, {}, set())[1]
        old=SimpleNamespace(stage=1,status="Concluído",studied_on=date(2026,12,17),questions=20,
            correct=18,scored=20,minutes=25,notes="grifo pessoal",review_on=date(2027,1,17),
            review_done=False,version="legacy:1",updated=datetime(2026,12,17))
        e=c.inherit(blank,dict(legacy=[1],exact=True),{1:old})
        self.assertEqual((e.status,e.questions,e.correct,e.scored,e.notes),("Concluído",20,18,20,"grifo pessoal"))
        self.assertEqual(e.review_on,date(2027,1,17))
        self.assertEqual(blank.status,"Pendente")
        self.assertEqual(c.inherit(blank,dict(legacy=[1],exact=False),{1:old}).status,"Em andamento")
        self.assertEqual(c.inherit(blank,dict(legacy=[1],exact=True),{}).status,"Pendente")
        e.has_override=True
        self.assertIs(c.inherit(e,dict(legacy=[1],exact=True),{1:old}),e)
        self.assertEqual(old.notes,"grifo pessoal")

if __name__=="__main__":unittest.main()
