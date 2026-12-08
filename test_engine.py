import unittest
from engine import level, advance
class EngineTest(unittest.TestCase):
    def test_streak(self):
        self.assertEqual(advance(4,1,True),(0,2))
        self.assertEqual(advance(4,1,False),(0,1))
    def test_mastery(self):
        self.assertEqual(level(2,2,2),"Iniciante")
        self.assertEqual(level(40,39,40,True,True),"Domínio comprovado")
        self.assertEqual(level(40,39,40,False,True),"Especialista")
if __name__=="__main__": unittest.main()
