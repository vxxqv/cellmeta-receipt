from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from cellmeta_receipt.inputs import InputError, load_observation_axis


ROOT = Path(__file__).resolve().parents[1]


class ObservationAxisTests(unittest.TestCase):
    def setUp(self):
        self.directory = Path(self.enterContext(TemporaryDirectory()))
        self.snapshot = self.directory / "snapshot.json"
        self.write_snapshot(["001", "1", "O-3"])

    def write_snapshot(self, ids):
        self.snapshot.write_text(json.dumps({
            "schemaVersion": 1,
            "source": {"kind": "synthetic", "sha256": "a" * 64},
            "columns": [],
            "observations": [{"id": key, "values": []} for key in ids],
        }), encoding="utf-8")

    def file(self, name, payload):
        path = self.directory / name
        path.write_bytes(payload)
        return path

    def check(self, axis, *options):
        env = {**os.environ, "PYTHONPATH": str(ROOT / "src")}
        return subprocess.run([sys.executable, "-B", "-m", "cellmeta_receipt", "check-axis",
                               str(self.snapshot), str(axis), *map(str, options)],
                              capture_output=True, text=True, encoding="utf-8", env=env, timeout=30)

    def report(self, axis, exit_code, *options):
        result = self.check(axis, *options)
        self.assertEqual(result.returncode, exit_code, result.stderr)
        self.assertEqual(result.stderr, "")
        return json.loads(result.stdout)

    def test_equal_membership_and_reorder_depend_on_binding(self):
        ordered = self.file("ordered.tsv", b"001\n1\nO-3\n")
        matched = self.report(ordered, 0, "--binding", "positional")
        self.assertTrue(matched["compatible"])
        self.assertEqual(matched["counts"]["byKind"], {})

        reordered = self.file("reordered.tsv", b"O-3\n001\n1\n")
        for binding, expected_exit in (("keyed", 0), ("positional", 1)):
            with self.subTest(binding=binding):
                report = self.report(reordered, expected_exit, "--binding", binding)
                self.assertIs(report["compatible"], expected_exit == 0)
                self.assertEqual(report["receiptType"], "observation-axis")
                self.assertEqual(report["binding"], binding)
                self.assertEqual(report["scope"], "full")
                self.assertEqual(report["counts"]["byKind"], {"row_reordered": 1})
                self.assertEqual(report["details"], [{
                    "kind": "row_reordered", "status": "expected" if expected_exit == 0 else "unexpected",
                    "sharedPosition": 1, "metadataObservation": "001", "axisObservation": "O-3",
                }])

    def test_declared_keyed_selection_requires_exact_ids(self):
        selected = self.file("selected.tsv", b"O-3\n001\n")
        full = self.report(selected, 1, "--binding", "keyed")
        self.assertEqual(full["counts"]["byKind"], {"missing_axis_observation": 1, "row_reordered": 1})
        selection = self.file("selection.tsv", b"001\nO-3\n")
        report = self.report(selected, 0, "--binding", "keyed", "--expected-observations", selection)
        self.assertEqual(report["scope"], "selected")
        self.assertEqual(report["counts"], {
            "expected": 2, "unexpected": 0, "byKind": {"metadata_outside_selection": 1, "row_reordered": 1},
        })
        self.assertEqual(report["inputs"]["expectedObservationsSHA256"], sha256(selection.read_bytes()).hexdigest())
        wrong = self.file("wrong.tsv", b"O-3\n1\n")
        blocked = self.report(wrong, 1, "--binding", "keyed", "--expected-observations", selection)
        self.assertEqual(blocked["counts"]["unexpected"], 2)
        self.assertEqual(blocked["details"][:2], [
            {"kind": "missing_axis_observation", "observation": "001", "status": "unexpected"},
            {"kind": "unexpected_axis_observation", "observation": "1", "status": "unexpected"},
        ])

    def test_distinguishes_missing_metadata_from_missing_axis(self):
        axis = self.file("axis.tsv", b"001\n1\nextra\n")
        report = self.report(axis, 1, "--binding", "keyed")
        self.assertEqual(report["counts"]["byKind"], {
            "missing_axis_observation": 1, "missing_metadata_observation": 1,
        })
        roster = self.file("roster.tsv", b"001\n1\nextra\n")
        report = self.report(axis, 1, "--binding", "keyed", "--expected-observations", roster)
        self.assertEqual(report["counts"]["byKind"], {
            "missing_metadata_observation": 1, "metadata_outside_selection": 1,
        })

    def test_literal_utf8_and_exact_byte_fingerprints(self):
        identifiers = ["001", "1", "NA", "Ω-é", "Ω-e\u0301", " spaced "]
        self.write_snapshot(identifiers)
        raw = ("\ufeff" + "\r\n".join(identifiers)).encode("utf-8")
        axis = self.file("unicode.tsv", raw)
        report = self.report(axis, 0, "--binding", "positional")
        self.assertEqual(report["inputs"], {
            "metadata": {"snapshotSHA256": sha256(self.snapshot.read_bytes()).hexdigest(), "nativeSHA256": "a" * 64},
            "axisSHA256": sha256(raw).hexdigest(), "expectedObservationsSHA256": None,
        })
        self.assertEqual(report["shape"], {"metadataObservations": 6, "axisObservations": 6, "expectedObservations": 6})

    def test_counts_only_omits_reorder_and_membership_details(self):
        self.write_snapshot(["sample-private", "001", "1"])
        axis = self.file("axis.tsv", b"other-private\n1\n001\n")
        exact = self.report(axis, 1, "--binding", "positional")
        redacted = self.check(axis, "--binding", "positional", "--counts-only")
        self.assertEqual(redacted.returncode, 1, redacted.stderr)
        self.assertNotIn("private", redacted.stdout)
        counts_only = json.loads(redacted.stdout)
        self.assertNotIn("details", counts_only)
        self.assertEqual(counts_only["counts"], exact["counts"])
        self.assertEqual(counts_only["detailsOmitted"], 3)
        limited = self.report(axis, 1, "--binding", "positional", "--max-details", 1)
        self.assertEqual(limited["details"], exact["details"][:1])
        self.assertEqual(limited["detailsOmitted"], 2)
        self.assertEqual(self.check(axis, "--binding", "positional", "--counts-only").stdout, redacted.stdout)

    def test_invalid_inputs_never_emit_a_receipt(self):
        for raw in (b"001\n001\n", b"001\n\n", b"001\t1\n", b"001\rNA\r", b"\xff\n", b"x" * 4097):
            with self.subTest(raw=raw[:20]):
                axis = self.file("invalid.tsv", raw)
                result = self.check(axis, "--binding", "keyed")
                self.assertEqual(result.returncode, 2, result.stderr)
                self.assertEqual(result.stdout, "")
                self.assertTrue(result.stderr)
        axis = self.file("axis.tsv", b"001\n1\nO-3\n")
        duplicate_roster = self.file("duplicate-selection.tsv", b"001\n001\n")
        for options in ((), ("--binding", "keyed", "--max-details", -1),
                        ("--binding", "keyed", "--expected-observations", duplicate_roster),
                        ("--binding", "positional", "--expected-observations", axis)):
            with self.subTest(options=options):
                result = self.check(axis, *options)
                self.assertEqual(result.returncode, 2)
                self.assertEqual(result.stdout, "")
        self.write_snapshot(["sample-private", "sample-private"])
        redacted = self.check(axis, "--binding", "keyed", "--counts-only")
        self.assertEqual(redacted.returncode, 2)
        self.assertEqual(redacted.stdout, "")
        self.assertNotIn("sample-private", redacted.stderr)

    def test_axis_file_and_row_limits(self):
        axis = self.file("axis.tsv", b"001\n1\nO-3\n")
        for setting, max_value in (("MAX_BYTES", 9), ("MAX_OBSERVATIONS", 2)):
            with self.subTest(setting=setting), patch(f"cellmeta_receipt.inputs.{setting}", max_value):
                with self.assertRaises(InputError):
                    load_observation_axis(axis)
