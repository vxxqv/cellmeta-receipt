import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from cellmeta_receipt import InputError, compare, load_snapshot, verify_receipt

FX = Path(__file__).resolve().parents[1] / "fixtures"


class ReplayTest(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.saved = Path(temp.name) / "saved.json"
        data = load_snapshot(FX / "before.json")
        self.actual = compare(data, data)

    def test_field_order_and_whitespace(self):
        reversed_order = dict(reversed(list(self.actual.items())))
        self.saved.write_text(json.dumps(reversed_order, indent=4))
        self.assertTrue(verify_receipt(self.saved, self.actual)["verified"])

    def test_types_and_unknown_keys(self):
        changed = dict(self.actual, compatible=1, privateField="secret")
        changed.pop("details")
        self.saved.write_text(json.dumps(changed))
        result = verify_receipt(self.saved, self.actual)
        self.assertFalse(result["verified"])
        self.assertEqual(result["mismatchedFields"], ["compatible", "details"])
        self.assertEqual(result["extraFieldCount"], 1)
        self.assertNotIn("privateField", str(result))
        self.assertNotIn("secret", str(result))

    def test_reject_unusable_receipts(self):
        for data in ('{"a":1,"a":1}', '[]', '{"a":NaN}', '{"counts":1e999}', 'bad JSON'):
            with self.subTest(data=data), self.assertRaises(InputError):
                self.saved.write_text(data)
                verify_receipt(self.saved, self.actual)
