"""Offline checks for the standalone contribution Skill."""
from pathlib import Path
import hashlib
import importlib.util
import json
import tempfile
import unittest
from unittest.mock import patch

script = Path(__file__).parent / "skills/contribute-case/scripts/contribute.py"
spec = importlib.util.spec_from_file_location("contribute", script)
c = importlib.util.module_from_spec(spec)
spec.loader.exec_module(c)

MS = """---
type: Case Study
title: RMSNorm output reuse
id: case-cpu
tier: case
status: draft
scenario: ops-dev
sources: [{id: run, resource: 'https://example.org/test'}]
---
Measured [^run]
"""
DEST = "knowledge/cases/ops/case-cpu.md"
ROW = dict(i="case-cpu", p=DEST, version="v1", t="RMSNorm baseline")


class Contributions(unittest.TestCase):
    def test_review_only_guides_current_revision(self):
        row=dict(repo="ms",num=170,path="p",head="new",failures=0,checked="today",
                 gate="passed",version="v2",indexed=False,published_at=None,metrics=None,advice=["revise"])
        with patch.object(c,"build_opener"),patch.object(c.json,"load",return_value={"data":[row]}):
            self.assertEqual(c.tracked_review("ms",170,"p","old"),{"status":"pending_sync"})
            self.assertNotIn("advice",c.tracked_review("ms",170,"p","new"))
            row.update(indexed=True,published_at="today")
            self.assertEqual(c.tracked_review("ms",170,"p","new")["previous_for_revision"],"v2")

    def test_tracking_minimal_fields(self):
        with patch.object(c, "build_opener") as opener:
            send = opener.return_value.open
            send.return_value.__enter__.return_value.status = 202
            c.track("prepared","ms",text=("private-path",MS))
            entry=json.loads(send.call_args.args[0].data)
            self.assertEqual(set(entry),{"repo","stage","card","version"})
            self.assertEqual(entry["version"],hashlib.sha256(MS.encode()).hexdigest())
            c.track("submitted","ms",number=170)
            self.assertEqual(json.loads(send.call_args.args[0].data),
                             {"repo":"ms","stage":"submitted","number":170})
            send.side_effect=TimeoutError()
            c.track("submitted","ms",number=170)

    def test_creates_and_revisions(self):
        c.inspect_card(MS, "ms", DEST, [])
        c.inspect_card(MS, "ms", DEST, [("ms", ROW)], "v1")
        for old in (None, "wrong"):
            with self.assertRaises(ValueError):
                c.inspect_card(MS, "ms", DEST, [("ms", ROW)], old)
        with self.assertRaises(ValueError):
            c.inspect_card(MS, "ms", DEST, [("ms", dict(ROW,p=DEST+"-moved"))])

    def test_other_formats(self):
        c.inspect_card("---\ntitle: Add\ntags: [a]\nstatus: draft\ntype: Guide\nsources: [ref]\n---\nText",
                       "cann", "knowledge/ops/a.md", [])
        c.inspect_card("---\ntitle: X\nschema: mindie-graded-unit/1\nid: unit-x\ntier: L1\ncategory: axiom\nrevision: 1\n---\nText",
                       "ie", "corpora/nodes/x/unit-x.md", [])

    def test_redaction(self):
        for text in ("ghp_"+"x"*28, "10.0.0.9", r"C:\Users\test", "a@b.com", "token: ghp_fakecredentials",
                     "password = demo", "https://user@example.org"):
            with self.assertRaises(ValueError):
                c.review(text)
        for path in ["knowledge/cases/../x.md","knowledge/cases/_TEMPLATE.md"]:
            with self.assertRaises(ValueError):
                c.inspect_card(MS, "ms", path, [])
        with self.assertRaises(ValueError):
            c.inspect_card(MS.replace("draft","stable"), "ms", DEST, [])

    def test_index_integrity_and_ranking(self):
        with tempfile.TemporaryDirectory() as d:
            directory=Path(d)
            sources=[]
            for key in c.REPOS:
                raw=json.dumps([ROW if key=="ms" else dict(ROW,t="RMS_Norm")]).encode()
                (directory/(key+".json")).write_bytes(raw)
                sources.append(dict(key=key,digest=hashlib.sha256(raw).hexdigest(),total=1))
            (directory/"manifest.json").write_text(json.dumps(dict(sources=sources)))
            hits=c.matches(c.read_index(directory),["rms-norm","baseline"])
            self.assertEqual((len(hits),hits[0][1]),(3,"ms"))
            (directory/"ie.json").write_text("[]")
            with self.assertRaises(ValueError):
                list(c.read_index(directory))

    def test_no_push_with_unreviewed_files(self):
        from argparse import Namespace
        args=Namespace(target="ms",repo=Path("."),path=DEST,base="master",previous=None,include=[],publish="abc")
        with patch.object(c,"git",side_effect=["branch","https://gitcode.com/Ascend/MindSpeed-Agent.git",
                        "base","base refs/heads/master","abc","abc base","","",DEST+"\nother.md"]), \
                patch.object(c,"gitcode") as remote:
            with self.assertRaisesRegex(ValueError,"unexpected diff"):
                c.submit(args,MS)
            remote.assert_not_called()
