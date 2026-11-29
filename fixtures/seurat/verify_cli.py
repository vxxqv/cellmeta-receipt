"""Replay the selected snapshots with the installed 0.1.0 CLI and verify hashes."""

import argparse
from hashlib import sha256
import json
from pathlib import Path
import subprocess


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def verify_snapshot(receipt_root, side, snapshot, native):
    assert receipt_root[side]["snapshotSHA256"] == digest(snapshot)
    native_digest = digest(native)
    assert receipt_root[side]["nativeSHA256"] == native_digest
    assert json.loads(snapshot.read_bytes())["source"]["sha256"] == native_digest


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("cli", type=Path)
parser.add_argument("artifacts", type=Path)
parser.add_argument("--expect-converter", action="store_true", help="require the upstream conversion result")
args = parser.parse_args()
if not __debug__:
    parser.error("run without -O so verification assertions remain active")
cli = args.cli.resolve()
root = args.artifacts.resolve()
version = subprocess.check_output([cli, "--version"], text=True, timeout=30).strip()
assert version == "cellmeta-receipt 0.1.0"
comparisons = [
    ("before", "native-before", 0, 0),
    ("native-before", "typed-reorder", 1, 0),
    ("native-before", "lossy", 0, 6),
]
if (root / "converted.json").is_file():
    comparisons.append(("before", "converted", 0, 0))
elif args.expect_converter:
    parser.error("the optional upstream conversion result is missing")

summary = {}
for baseline, candidate, expected, unexpected in comparisons:
    before = root / f"{baseline}.json"
    after = root / f"{candidate}.json"
    argv = [cli, "check", before, after]
    policy = root / "allow-row-reorder.json"
    if expected:
        argv.extend(("--policy", policy))
    run = subprocess.run(argv, capture_output=True, timeout=30)
    assert run.returncode in (0, 1), run.stderr.decode()
    report = json.loads(run.stdout)
    (root / f"{candidate}-receipt.json").write_bytes(run.stdout.replace(b"\r\n", b"\n"))
    verify_snapshot(report["inputs"], "before", before, root / ("before.h5ad" if baseline == "before" else f"{baseline}.rds"))
    verify_snapshot(report["inputs"], "after", after, root / f"{candidate}.rds")
    assert report["inputs"]["policySHA256"] == (digest(policy) if expected else None)
    assert run.returncode == int(unexpected > 0), report
    assert report["counts"]["expected"] == expected and report["counts"]["unexpected"] == unexpected, report
    if candidate == "lossy":
        findings = {record.get("column"): record for record in report["details"]
                    if record.get("observation") == "O-03"}
        assert findings["donor_code"]["before"]["value"] == "001"
        assert findings["donor_code"]["after"]["value"] == "1"
        assert findings["review"]["before"]["value"] == "NA"
        assert findings["review"]["after"]["value"] is None
    summary[candidate] = {"exit": run.returncode, **report["counts"]}

versions = json.loads((root / "r-versions.json").read_bytes())
print(json.dumps({"cli": version, "R": versions, "comparisons": summary}, indent=2))
