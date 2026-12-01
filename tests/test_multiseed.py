import sys
import unittest
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'src'))
from audit_multiseed import audit
from replay_multiseed import build_plan

class MultiseedTests(unittest.TestCase):
    def test_archived_summaries(self):
        rows=audit()
        self.assertEqual(len(rows),6)
        self.assertEqual(sum(r['runs'] for r in rows),30)
        for scenario in ('s1','s2_combined'):
            selected=max((r for r in rows if r['scenario']==scenario),key=lambda r:r['validation_mean'])
            self.assertEqual(selected['model'],'LR')
    def test_replay_plan(self):
        plans=build_plan('test')
        self.assertEqual(sum(len(p['jobs']) for p in plans),30)
        names=[j['name'] for p in plans for j in p['jobs']]
        self.assertEqual(len(set(names)),30)
        for p in plans:
            self.assertNotIn('AptReport',p['nodes'])
            for j in p['jobs']:
                self.assertEqual(j['train']['randomSeed'],j['embedding']['randomSeed'])
                self.assertEqual(j['train']['targetRelationshipType'],'HAS_APT_GROUP')
                self.assertNotIn('HAS_APT_GROUP',j['embedding']['contextRelationshipTypes'])

if __name__=='__main__':unittest.main()
