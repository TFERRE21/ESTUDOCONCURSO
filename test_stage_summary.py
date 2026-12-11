"""Consolidation regression tests, with no production database access."""
import unittest
from datetime import date,datetime
from types import SimpleNamespace
from stage_summary import summarize_stages,stage_metrics

def legacy(i,q=None,c=None,status="Pendente",notes="",day=None):
    return SimpleNamespace(activity_id=i,questions=q,correct=c,status=status,notes=notes,studied_on=day,
        review_on=None,minutes=10,updated=datetime(2026,12,11,12))

class StageSummaryTests(unittest.TestCase):
    def test_daily_practice_appears_once(self):
        groups={272:[1,2,3]}
        old={1:legacy(1,20,18,"Concluído","Primeira nota",date(2026,12,11)),2:legacy(2,30,None,"Concluído","Outra nota",date(2026,12,10))}
        rows=summarize_stages(groups,old,{},set())
        self.assertEqual(len(rows),1)
        s=rows[272]
        self.assertEqual((s.questions,s.correct,s.scored,s.status),(50,18,20,"Em andamento"))
        self.assertEqual(s.review_on,date(2027,1,11))
        self.assertEqual(stage_metrics(rows,date(2027,1,11))["percent"],90)
        self.assertEqual(len(s.original),2)
        self.assertIn("Outra nota",s.notes)
        override=SimpleNamespace(status="Concluído",studied_on=s.studied_on,questions=s.questions,correct=s.correct,scored=s.scored,
            minutes=s.minutes,notes=s.notes,review_on=s.review_on,updated=datetime(2026,12,11,13))
        rows=summarize_stages(groups,old,{272:override},{(1,s.review_on)})
        m=stage_metrics(rows,date(2027,1,11))
        self.assertEqual((m["completed"],m["total"],m["correct"],m["due"]),(1,50,18,0))
        self.assertEqual(old[1].questions,20)
        self.assertEqual(old[2].questions,30)
        self.assertEqual(len(rows[272].original),2)

    def test_empty_and_completed_stages(self):
        groups={1:[1],2:[2,3]}
        old={1:legacy(1,status="Concluído",day=date(2026,1,31))}
        rows=summarize_stages(groups,old,{},set())
        self.assertEqual(rows[1].review_on,date(2026,2,28))
        self.assertEqual(rows[2].status,"Pendente")
        self.assertEqual(stage_metrics(rows,date(2026,1,31))["first_sequence"],2)

if __name__=="__main__":unittest.main()
