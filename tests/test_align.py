import json
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest


ROOT = Path(__file__).resolve().parents[1]


class AlignTests(unittest.TestCase):
    def setUp(self):
        work = TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.work = Path(work.name)
        self.metadata = self.work / "observations.json"
        self.baseline = (ROOT / "fixtures" / "before.json").read_bytes()
        self.metadata.write_bytes(self.baseline)
        self.axis = self.work / "axis.tsv"
        self.axis.write_bytes(b"cell-1\r\ncell-2\r\ncell-3\r\ncell-4")
        self.output = self.work / "aligned.json"

    def cli(self, *options):
        env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
        return subprocess.run([sys.executable, "-B", "-m", "cellmeta_receipt", *map(str, options)],
                              capture_output=True, text=True, encoding="utf-8", env=env, timeout=30)

    def align(self, output=None):
        return self.cli("align-axis", self.metadata, self.axis, "--output", output or self.output)

    def test_exact_reordering_is_compatible_with_positional_binding(self):
        before_check = self.cli("check-axis", self.metadata, self.axis, "--binding", "positional")
        self.assertEqual(before_check.returncode, 1, before_check.stderr)

        created = self.align()
        self.assertEqual((created.returncode, created.stdout, created.stderr), (0, "", ""))
        self.assertEqual(self.metadata.read_bytes(), self.baseline)
        before = json.loads(self.baseline)
        after = json.loads(self.output.read_bytes())
        self.assertEqual(after["schemaVersion"], 1)
        self.assertEqual(after["source"], {"kind": "aligned-observation-metadata"})
        self.assertEqual(after["columns"], before["columns"])
        self.assertEqual(after["observations"], sorted(before["observations"], key=lambda row: row["id"]))

        verdict = self.cli("check-axis", self.output, self.axis, "--binding", "positional")
        self.assertEqual(verdict.returncode, 0, verdict.stderr)
        self.assertEqual(json.loads(verdict.stdout)["counts"]["unexpected"], 0)

    def test_literal_ids_and_membership_fail_without_writing(self):
        before = json.loads(self.baseline)
        for row, key in zip(before["observations"], ["001", "1", "é", "e\u0301"], strict=True):
            row["id"] = key
        self.metadata.write_text(json.dumps(before), encoding="utf-8")
        self.axis.write_text("1\n001\ne\u0301\né\n", encoding="utf-8")
        self.assertEqual(self.align().returncode, 0)
        after = json.loads(self.output.read_bytes())
        self.assertEqual([row["id"] for row in after["observations"]], ["1", "001", "e\u0301", "é"])

        self.axis.write_text("1\né\ne\u0301\n01\n", encoding="utf-8")
        no_output = self.work / "blocked.json"
        mismatch = self.align(no_output)
        self.assertEqual(mismatch.returncode, 1)
        self.assertIn("1 axis IDs missing from metadata, 1 metadata IDs outside axis", mismatch.stderr)
        self.assertFalse(no_output.exists())

        self.axis.write_text("1\n1\n", encoding="utf-8")
        invalid = self.align(no_output)
        self.assertEqual(invalid.returncode, 2)
        self.assertFalse(no_output.exists())

    def test_existing_and_concurrent_outputs_are_never_replaced(self):
        self.assertEqual(self.align(self.metadata).returncode, 2)
        self.assertEqual(self.metadata.read_bytes(), self.baseline)
        with ThreadPoolExecutor(max_workers=2) as pool:
            attempts = list(pool.map(self.align, [self.output, self.output]))
        self.assertEqual(sorted(attempt.returncode for attempt in attempts), [0, 2])
        self.assertEqual(len(json.loads(self.output.read_bytes())["observations"]), 4)
        self.assertEqual(list(self.work.glob(".cellmeta-*.json")), [])
