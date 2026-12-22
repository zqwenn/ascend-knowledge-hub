import json
from pathlib import Path
import tempfile
import unittest
from register_trajectory import distill, bind
from capture import capture, compare, validate
from distill import summary


def sample(i=1):
    def arm(name,times):
        return dict(name=name,correct=True,samples=times,max_abs=0,tail_max_abs=0)
    return dict(task="a"*64,seed=i,environment={"device":"cpu"},code="b"*64,receipt=f"{i:064x}",
                trials=3,warmup=1,min_gain=.05,min_wins=2,arms=[arm("old",[10,10,10]),arm("new",[8,9,12])])


class Trajectories(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.base=Path(tmp.name)/"base"
        self.tests=Path(tmp.name)/"tests"
        self.path=capture(sample(),self.base)

    def test_integrity(self):
        self.assertEqual(self.path,capture(sample(),self.base))
        self.path.write_text(json.dumps(sample(2)))
        with self.assertRaises(ValueError):
            distill(self.base)

    def test_rejects_unstructured_and_invalid(self):
        for delta in ({"prompt":"private"},{"environment":{"path":"/secret"}},{"min_gain":float("nan")},{"trials":1}):
            with self.assertRaises(ValueError):
                validate(dict(sample(),**delta))

    def test_rejects_mixed_protocol(self):
        capture(dict(sample(2),min_gain=.2),self.tests)
        with self.assertRaises(ValueError):
            distill(self.base,self.tests)

    def test_distinct_receipts(self):
        capture(sample(),self.tests)
        with self.assertRaises(ValueError):
            distill(self.base,self.tests)

    def test_regression(self):
        capture(dict(sample(2),seed=1),self.tests)
        self.assertEqual(distill(self.base,self.tests)[0]["decision"],"more_tests")
        capture(sample(3),self.tests)
        self.assertEqual(distill(self.base,self.tests)[0]["decision"],"supported")
        bad=sample(4)
        bad["arms"][1]["correct"]=False
        capture(bad,self.tests)
        self.assertEqual(distill(self.base,self.tests)[0]["decision"],"revise")

    def test_wins_and_precision(self):
        d=sample()
        d["arms"][0]["samples"]=[1,10,10]
        self.assertEqual(compare(d,0,1)["reason"],"wins")
        d["arms"][1]["correct"]=False
        self.assertEqual(compare(d,0,1)["reason"],"precision")

    def test_link(self):
        report,_=distill(self.base)
        receipt=sample()["receipt"]
        text="---\nid: unit\nsources: [{resource: 'urn:sha256:"+receipt+"'}]\n---\nbody"
        args=(report,"ms",1,"knowledge/cases/ops/unit.md")
        self.assertEqual(bind(*args,text)["decision"],"candidate")
        with self.assertRaises(ValueError):
            bind(*args,text.replace(receipt,"0"*64)+receipt)

    def test_steps(self):
        data={k:v for k,v in sample().items() if k in ("seed","task","environment","code","receipt")}
        data["steps"]=[dict(action=a,outcome=o,artifact="e"*64) for a,o in
                       [("build","fail"),("patch","pass"),("verify","inconclusive")]]
        capture(data,self.tests)
        report,_=distill(self.tests)
        self.assertEqual(report["decision"],"more_tests")
        self.assertIn("build fail",summary(report))
        self.assertNotIn("artifact",json.dumps(report))
