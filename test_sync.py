import unittest
from unittest.mock import patch
import sync


class IndexTest(unittest.TestCase):
    def row(self, key, fields, path="knowledge/x.md"):
        return sync.parse(key, path, ("---\r\ntitle: Demo\r\n" + fields + "\r\n---\r\nprivate body").encode())

    def test_only_public_metadata(self):
        row = self.row("ms", "type: Case Study\nsources: [{resource: hidden}]\nconditions: {chips: [A3]}")
        self.assertTrue(row["c"] and row["ref"])
        self.assertEqual(row["h"], ["A3"])
        self.assertNotIn("private", str(row))
        self.assertNotIn("hidden", str(row))

    def test_explicit_cases(self):
        self.assertFalse(self.row("ms", "type: Reference", "knowledge/cases/x.md")["c"])
        self.assertTrue(self.row("cann", "type: Optimization", "knowledge/ops/cases/x.md")["c"])
        self.assertFalse(self.row("cann", "type: Runbook")["c"])

    def test_infer_core(self):
        row = self.row("ie", "category: sop\ntier: L2\nprovenance: {evidence_refs: [ref]}")
        self.assertTrue(row["ref"])
        self.assertFalse(row["c"])
        self.assertEqual(row["l"], "L2")

    def test_malformed(self):
        with self.assertRaises(ValueError):
            sync.parse("cann", "p", b"# Note")

    def test_reject_torn_snapshot(self):
        manifest = b'{"sources":[{"key":"ms","url":"https://gitcode.com/Ascend/MindSpeed-Agent","digest":"invalid"}]}'
        with patch("sync.fetch", side_effect=[manifest, b"[]", b"license"]):
            with self.assertRaises(ValueError):
                sync.restore("ms", None)


    def test_deltas(self):
        before = [{"p": "a"}, {"p": "b"}, {"p": "z"}]
        after = [{"p": "b", "t": "changed"}, {"p": "c"}, {"p": "z"}]
        self.assertEqual(sync.changes(before, after), {"added": 1, "removed": 1, "updated": 1})
