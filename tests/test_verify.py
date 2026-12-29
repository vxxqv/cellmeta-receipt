from contextlib import redirect_stdout, redirect_stderr
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from cellmeta_receipt.cli import main

FX = Path(__file__).resolve().parents[1] / "fixtures"
PAIR = [str(FX / "before.json"), str(FX / "after-control.json")]
POLICY = ["--policy", str(FX / "allow-row-reorder.json")]


class VerifyTest(unittest.TestCase):
    def run_cli(self, args, code):
        with redirect_stdout(StringIO()) as out:
            self.assertEqual(main(args), code)
        return json.loads(out.getvalue())

    def test_original_policy_needed(self):
        args = ["verify", *PAIR, "--receipt", str(FX / "control-counts.json"), "--counts-only"]
        self.assertTrue(self.run_cli(args + POLICY, 0)["verified"])
        mismatch = self.run_cli(args, 1)
        self.assertFalse(mismatch["verified"])
        self.assertIn("inputs", mismatch["mismatchedFields"])

    def test_incompatible_receipt_can_replay(self):
        with TemporaryDirectory() as temp:
            path = Path(temp) / "saved.json"
            path.write_text(json.dumps(self.run_cli(["check", *PAIR], 1)))
            args = ["verify", *PAIR, "--receipt", str(path)]
            result = self.run_cli(args, 0)
            self.assertTrue(result["verified"])
            self.assertFalse(result["recomputedCompatible"])
            self.assertIn("details", self.run_cli(args + ["--max-details", "0"], 1)["mismatchedFields"])

    def test_errors_omit_input_names(self):
        args = ["verify", *PAIR, "--receipt", "private-file-does-not-exist.json"]
        with redirect_stdout(StringIO()) as out, redirect_stderr(StringIO()) as err:
            self.assertEqual(main(args), 2)
        self.assertEqual(out.getvalue(), "")
        self.assertNotIn("private-file", err.getvalue())
