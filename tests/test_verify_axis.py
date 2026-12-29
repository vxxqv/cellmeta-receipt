from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from cellmeta_receipt.cli import main

FX = Path(__file__).resolve().parents[1] / "fixtures"


class VerifyAxisTest(unittest.TestCase):
    def test_binding_and_sidecar_hash(self):
        with TemporaryDirectory() as temp:
            axis = Path(temp) / "axis.tsv"
            receipt = Path(temp) / "receipt.json"
            axis.write_bytes(b"cell-1\ncell-2\ncell-3\ncell-4\n")
            args = [str(FX / "before.json"), str(axis), "--binding", "keyed"]
            with redirect_stdout(StringIO()) as output:
                self.assertEqual(main(["check-axis", *args]), 0)
            receipt.write_text(output.getvalue())
            replay = ["verify-axis", "--receipt", str(receipt), *args]
            with redirect_stdout(StringIO()):
                self.assertEqual(main(replay), 0)
                self.assertEqual(main(replay[:-1] + ["positional"]), 1)
                self.assertEqual(main(replay + ["--expected-observations", str(axis)]), 1)
            axis.write_bytes(axis.read_bytes().replace(b"\n", b"\r\n"))
            with redirect_stdout(StringIO()) as result:
                self.assertEqual(main(replay), 1)
            self.assertEqual(json.loads(result.getvalue())["mismatchedFields"], ["inputs"])
