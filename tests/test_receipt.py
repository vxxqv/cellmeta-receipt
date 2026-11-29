from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest

from cellmeta_receipt import InputError, compare, load_policy, load_snapshot


ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "fixtures"


class ReceiptTests(unittest.TestCase):
    def setUp(self):
        directory = TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.directory = Path(directory.name)

    def json_file(self, name, payload):
        path = self.directory / name
        path.write_text(json.dumps(payload), encoding="utf-8")
        return path

    def snapshot(self, name, columns, data):
        return load_snapshot(self.json_file(name, {
            "schemaVersion": 1,
            "source": {"kind": "synthetic"},
            "columns": columns,
            "observations": [{"id": key, "values": values} for key, values in data],
        }))

    def policy(self, **policy):
        return load_policy(self.json_file("policy.json", {"schemaVersion": 1, **policy}))

    def cli(self, *args):
        env = {**os.environ}
        env["PYTHONPATH"] = str(ROOT / "src")
        return subprocess.run([sys.executable, "-B", "-m", "cellmeta_receipt", *map(str, args)],
                              capture_output=True, encoding="utf-8", check=False, env=env)

    def test_replay_native_fixture_digests_and_observed_differences(self):
        before = load_snapshot(FIXTURES / "before.json")
        self.assertEqual(before.native_sha256, sha256((FIXTURES / "native/before.h5ad").read_bytes()).hexdigest())
        case_counts = {"after-control": {"row_reordered": 1}, "after-flat": {"kind_changed": 2, "value_changed": 5},
                       "after-legacy": {"category_schema_changed": 1, "value_changed": 2}}
        for name, counts in case_counts.items():
            with self.subTest(name=name):
                candidate = load_snapshot(FIXTURES / f"{name}.json")
                self.assertEqual(candidate.native_sha256, sha256((FIXTURES / f"native/{name}.rds").read_bytes()).hexdigest())
                exact = compare(before, candidate)
                self.assertFalse(exact["compatible"])
                self.assertEqual(exact["counts"]["byKind"], counts)

    def test_literal_null_and_empty_remain_distinct(self):
        columns = [{"name": "note", "kind": "string"}]
        before = self.snapshot("left.json", columns, [("cell-a", ["NA"]), ("cell-b", [""]), ("cell-c", [None])])
        after = self.snapshot("right.json", columns, [("cell-a", [None]), ("cell-b", [None]), ("cell-c", ["NA"])])
        result = compare(before, after)
        self.assertEqual(result["counts"]["unexpected"], 3)
        self.assertEqual([(d["before"]["value"], d["after"]["value"]) for d in result["details"]],
                         [("NA", None), ("", None), (None, "NA")])

    def test_independent_anndatar_conversion_replay_is_compatible(self):
        before = load_snapshot(FIXTURES / "before.json")
        converted = load_snapshot(FIXTURES / "after-anndatar.json")
        native = FIXTURES / "native/after-anndatar.rds"
        self.assertEqual(converted.native_sha256, sha256(native.read_bytes()).hexdigest())
        self.assertEqual(converted.observations, before.observations)
        result = compare(before, converted)
        self.assertTrue(result["compatible"])
        self.assertEqual(result["counts"], {"expected": 0, "unexpected": 0, "byKind": {}})

    def test_native_seurat_replay_fingerprints_and_differences(self):
        folder = FIXTURES / "seurat"
        for baseline, candidate, expected, unexpected in (
            ("before", "converted", 0, 0),
            ("before", "native-before", 0, 0),
            ("native-before", "typed-reorder", 1, 0),
            ("native-before", "lossy", 0, 6),
        ):
            with self.subTest(candidate=candidate):
                before = folder / f"{baseline}.json"
                after = folder / f"{candidate}.json"
                arguments = ["check", before, after]
                if expected:
                    arguments.extend(("--policy", folder / "allow-row-reorder.json"))
                process = self.cli(*arguments)
                self.assertEqual(process.returncode, int(bool(unexpected)), process.stderr)
                observed = json.loads(process.stdout)
                saved = json.loads((folder / f"{candidate}-receipt.json").read_bytes())
                self.assertEqual(observed, saved)
                self.assertEqual(observed["counts"]["expected"], expected)
                self.assertEqual(observed["counts"]["unexpected"], unexpected)
                native_before = folder / ("before.h5ad" if baseline == "before" else f"{baseline}.rds")
                native_after = folder / f"{candidate}.rds"
                self.assertEqual(observed["inputs"]["before"]["nativeSHA256"],
                                 sha256(native_before.read_bytes()).hexdigest())
                self.assertEqual(observed["inputs"]["after"]["nativeSHA256"],
                                 sha256(native_after.read_bytes()).hexdigest())

    def test_declared_rename_and_category_to_string_keep_observed_evidence(self):
        before = self.snapshot("left.json", [{"name": "phase", "kind": "category", "ordered": True,
                                               "levels": ["warm", "cold", "unused"]}], [("cell", ["warm"])])
        after = self.snapshot("right.json", [{"name": "phase_label", "kind": "string"}], [("cell", ["warm"])])
        policy = self.policy(columnMappings=[{"from": "phase", "to": "phase_label",
                                               "allowKind": {"from": "category", "to": "string"}}])
        receipt = compare(before, after, policy)
        self.assertTrue(receipt["compatible"])
        self.assertEqual(receipt["counts"]["expected"], 2)
        self.assertEqual(receipt["details"][1]["before"]["levels"], ["warm", "cold", "unused"])
        altered = self.snapshot("right.json", [{"name": "phase_label", "kind": "string"}], [("cell", ["cold"])])
        self.assertEqual(compare(before, altered, policy)["counts"]["unexpected"], 1)

    def test_exact_numbers_and_literal_integer_conversion(self):
        baseline = self.snapshot("left.json", [{"name": "id", "kind": "integer"}], [("cell", ["90071992547409931234"])])
        candidate = self.snapshot("right.json", [{"name": "id", "kind": "number"}], [("cell", ["90071992547409931234.00"])])
        rule = self.policy(columnMappings=[{"from": "id", "allowKind": {"from": "integer", "to": "number"}}])
        self.assertTrue(compare(baseline, candidate, rule)["compatible"])
        changed = self.snapshot("right.json", [{"name": "id", "kind": "number"}], [("cell", ["90071992547409931235"])])
        self.assertFalse(compare(baseline, changed, rule)["compatible"])
        text = self.snapshot("text.json", [{"name": "id", "kind": "string"}], [("cell", ["001"])])
        integer = self.snapshot("int.json", [{"name": "id", "kind": "integer"}], [("cell", ["1"])])
        permission = self.policy(columnMappings=[{"from": "id", "allowKind": {"from": "string", "to": "integer"}}])
        result = compare(text, integer, permission)
        self.assertEqual(result["counts"], {"expected": 1, "unexpected": 1, "byKind": {"kind_changed": 1, "value_changed": 1}})

    def test_expected_levels_are_checked_even_when_observed_baseline_is_unchanged(self):
        original = [{"name": "grade", "kind": "category", "ordered": True, "levels": ["a", "b", "unused"]}]
        desired = [{"name": "grade", "kind": "category", "ordered": False, "levels": ["b", "a"]}]
        baseline = self.snapshot("before.json", original, [("cell", ["a"])])
        candidate = self.snapshot("after.json", desired, [("cell", ["a"])])
        policy = self.policy(columnMappings=[{"from": "grade", "expectCategory": {"ordered": False, "levels": ["b", "a"]}}])
        receipt = compare(baseline, candidate, policy)
        self.assertTrue(receipt["compatible"])
        self.assertEqual(receipt["details"][0]["kind"], "category_schema_changed")
        unchanged = compare(baseline, baseline, policy)
        self.assertFalse(unchanged["compatible"])
        self.assertEqual(unchanged["details"][0]["kind"], "category_policy_mismatch")

    def test_added_and_removed_keys_do_not_imply_shared_reorder(self):
        columns = [{"name": "group", "kind": "string"}]
        before = self.snapshot("l.json", columns, [("A", ["x"]), ("c-1", ["x"]), ("c-2", ["x"])])
        after = self.snapshot("r.json", columns, [("c-1", ["x"]), ("A ", ["x"]), ("c-2", ["x"])])
        report = compare(before, after)
        self.assertEqual(report["counts"]["byKind"], {"missing_observation": 1, "added_observation": 1})
        self.assertEqual(report["details"][0]["observation"], "A")
        self.assertEqual(report["details"][1]["observation"], "A ")

    def test_counts_only_omits_identifiers_without_weakening_the_gate(self):
        columns = [{"name": "private-column", "kind": "string"}]
        before = self.snapshot("l.json", columns, [("private-cell", ["private-original"])])
        after = self.snapshot("r.json", columns, [("private-cell", ["private-change"])])
        result = compare(before, after, counts_only=True)
        self.assertNotIn("details", result)
        self.assertNotIn("private-", json.dumps(result))
        self.assertEqual(result["detailsOmitted"], 1)
        self.assertEqual(result["counts"]["unexpected"], 1)
        self.assertFalse(result["compatible"])
        none = compare(before, after, max_details=0)
        self.assertEqual(none["details"], [])
        self.assertEqual(none["counts"], result["counts"])

    def test_invalid_metadata_is_rejected(self):
        integer = [{"name": "score", "kind": "integer"}]
        cases = [
            (integer, [("a", [1])], "must be a string"),
            (integer, [("a", ["01"])], "canonical integer"),
            (integer, [("a", ["+1"])], "canonical integer"),
            (integer, [("a", [None]), ("a", [None])], "duplicate observation"),
            (integer, [("a\0", [None])], "literal identifier"),
            (integer, [("a", [])], "one value per column"),
            (integer * 2, [], "column names must be distinct"),
            ([{"name": "x", "kind": "number"}], [("a", ["Infinity"])], "finite decimal"),
            ([{"name": "x", "kind": "category", "ordered": False, "levels": ["a", "a"]}], [], "distinct strings"),
            ([{"name": "x", "kind": "category", "ordered": False, "levels": ["a"]}], [("a", ["b"])], "outside the declared"),
        ]
        for columns, rows, message in cases:
            with self.subTest(message=message):
                with self.assertRaisesRegex(InputError, message):
                    self.snapshot("bad.json", columns, rows)
        bad_json = self.directory / "duplicate.json"
        bad_json.write_text('{"schemaVersion":1,"schemaVersion":1}', encoding="utf-8")
        with self.assertRaisesRegex(InputError, "duplicate JSON key"):
            load_snapshot(bad_json)

    def test_invalid_policy_does_not_overwrite_mapping_evidence(self):
        columns = [{"name": "left", "kind": "string"}, {"name": "right", "kind": "string"}]
        observed = self.snapshot("same.json", columns, [("cell", ["a", "b"])])
        collision = self.policy(columnMappings=[{"from": "left", "to": "right"}])
        with self.assertRaisesRegex(InputError, "maps multiple source columns"):
            compare(observed, observed, collision)
        absent = self.policy(columnMappings=[{"from": "missing"}])
        with self.assertRaisesRegex(InputError, "absent source column"):
            compare(observed, observed, absent)
        wrong_source_type = self.policy(columnMappings=[{"from": "left", "allowKind": {"from": "integer", "to": "number"}}])
        with self.assertRaisesRegex(InputError, "baseline declares"):
            compare(observed, observed, wrong_source_type)
        with self.assertRaisesRegex(InputError, "requires expectCategory"):
            self.policy(columnMappings=[{"from": "left", "allowKind": {"from": "string", "to": "category"}}])

    def test_counts_only_keeps_invalid_snapshot_and_policy_details_out_of_diagnostics(self):
        before = FIXTURES / "before.json"
        invalid_snapshot = json.loads(before.read_bytes())
        duplicate = {**invalid_snapshot["observations"][0], "id": "private-id"}
        invalid_snapshot["observations"] = [duplicate, duplicate]
        bad_snapshot = self.json_file("private-snapshot.json", invalid_snapshot)
        policy = self.json_file("private-policy.json", {
            "schemaVersion": 1, "columnMappings": [{"from": "private-column"}],
        })
        for inputs, detail in (
            ((bad_snapshot, before), "private-id"),
            ((before, before, "--policy", policy), "private-column"),
            ((self.directory / "private-missing-file.json", before), "private-missing-file"),
        ):
            with self.subTest(detail=detail):
                detailed = self.cli("check", *inputs)
                aggregate = self.cli("check", *inputs, "--counts-only")
                self.assertEqual(detailed.returncode, 2)
                self.assertEqual(aggregate.returncode, 2)
                self.assertEqual(detailed.stdout, "")
                self.assertEqual(aggregate.stdout, "")
                self.assertIn(detail, detailed.stderr)
                self.assertEqual(aggregate.stderr, "cellmeta-receipt: invalid comparison input or options\n")

    def test_cli_exit_codes_and_exact_replay(self):
        before = FIXTURES / "before.json"
        control = FIXTURES / "after-control.json"
        flat = FIXTURES / "after-flat.json"
        strict = self.cli("check", before, control)
        self.assertEqual(strict.returncode, 1, strict.stderr)
        self.assertEqual(json.loads(strict.stdout)["details"][0]["kind"], "row_reordered")
        args = ("check", before, control, "--policy", FIXTURES / "allow-row-reorder.json")
        positive = self.cli(*args)
        self.assertEqual(positive.returncode, 0, positive.stderr)
        self.assertEqual(positive.stdout, self.cli(*args).stdout)
        self.assertEqual(json.loads(positive.stdout)["details"][0]["status"], "expected")
        failure = self.cli("check", before, flat, "--counts-only")
        self.assertEqual(failure.returncode, 1, failure.stderr)
        self.assertEqual(json.loads(failure.stdout)["counts"]["unexpected"], 7)
        invalid = self.cli("check", before, flat, "--max-details", "1001")
        self.assertEqual(invalid.returncode, 2, invalid.stderr)
        self.assertEqual(invalid.stdout, "")
        self.assertIn("max_details", invalid.stderr)


if __name__ == "__main__":
    unittest.main()
