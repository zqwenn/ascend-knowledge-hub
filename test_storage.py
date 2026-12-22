import io
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
import zipfile

from register_trajectory import distill
from capture import capture
from test_trajectory import sample
from trajectory_storage import build, fetch, public_url
from reproduce import summarize


class Storage(unittest.TestCase):
    def test_verified_offline_only(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            capture(sample(),root/"train")
            (root/"train"/"private.log").write_text("not for publication")
            report,_=distill(root/"train")
            item=dict(report,repo="ms",num=1,card="a"*64,version="e"*64,path="knowledge/cases/demo.md")
            blob,m=build(item,root/"train")
            self.assertEqual(m["profile"],"verify-only")
            self.assertEqual(blob,build(item,root/"train")[0])
            dest=root/"clean"
            with zipfile.ZipFile(io.BytesIO(blob)) as archive:
                self.assertFalse(any("private" in p for p in archive.namelist()))
                archive.extractall(dest)
            def run(mode):
                return subprocess.run([sys.executable,"-I","reproduce.py",mode],cwd=dest,capture_output=True)
            self.assertEqual(run("verify").returncode,0)
            self.assertNotEqual(run("run").returncode,0)
            (dest/"report.json").write_text("{}")
            self.assertNotEqual(run("verify").returncode,0)

    def test_download_rejects_wrong_bytes(self):
        with self.assertRaises(ValueError):
            public_url("../key")
        with patch("trajectory_storage.urlopen",return_value=io.BytesIO(b"bad")):
            with self.assertRaises(ValueError):
                fetch("f"*64)

    def test_summary_retains_failures_without_raw_samples(self):
        data=[]
        for i in range(44,52):
            arms=[dict(name=name,correct=name!="reciprocal",samples=[v]*31)
                  for name,v in [("dot",100),("reuse",80),("reciprocal",60)]]
            data.append(dict(seed=i,arms=arms,trials=31,min_gain=.05,min_wins=22))
        self.assertEqual(summarize(data)[0],[44,100,80,60,31,31,3])
        with self.assertRaises(ValueError):
            summarize(data[:-1])
        data[2]["arms"][0]["samples"][0]=float("nan")
        with self.assertRaises(ValueError):
            summarize(data)
