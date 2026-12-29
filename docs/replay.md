# Reproduce a saved receipt

Start with a trusted copy of both snapshots, the policy if used, the receipt and the original command. Install the same version of the checker. For the bundled control, run from the repository root.

```sh
cellmeta-receipt verify fixtures/before.json fixtures/after-control.json --policy fixtures/allow-row-reorder.json --counts-only --receipt fixtures/control-counts.json
```

Expect `verified` and `recomputedCompatible` to be true. Now omit `--policy fixtures/allow-row-reorder.json`. The same reordered rows become unexpected, the input evidence changes and verification returns 1.

| Exit | Meaning | Next step |
| --- | --- | --- |
| 0 | The fresh result reproduces the saved JSON object | Check `recomputedCompatible` separately |
| 1 | The saved object differs | Inspect the field names and compare the original command |
| 2 | An input or option is invalid | Check paths, JSON syntax and options locally |

A receipt for an incompatible conversion can replay exactly. For a release gate, require both verification and compatibility. Use the original `check` or `check-axis` command to enforce compatibility with its own exit code.

## What must match

Input evidence binds the exact file bytes, including line endings. Reuse any policy, binding and roster. Request the same detail settings. For example, `--max-details 0` keeps an empty array, whereas `--counts-only` drops it. Settings that produce identical output cannot be distinguished.

Verification ignores JSON indentation and object key order. Arrays, types, values and field membership matter. The saved receipt must be a UTF-8 JSON object of at most 64 MiB with no duplicate keys. The [result schema](../schemas/replay-v1.schema.json) lists the fields. `mismatchedFields` uses only names from the fresh result and `extraFieldCount` counts additional saved fields without exposing them.

A match establishes reproducibility against supplied inputs. It cannot authenticate their origin, verify a native artifact that was never supplied or recover a missing snapshot.

## Python

```python
from cellmeta_receipt import compare, load_policy, load_snapshot, verify_receipt

actual = compare(
    load_snapshot("fixtures/before.json"),
    load_snapshot("fixtures/after-control.json"),
    load_policy("fixtures/allow-row-reorder.json"),
    counts_only=True,
)
result = verify_receipt("fixtures/control-counts.json", actual)
if not (result["verified"] and result["recomputedCompatible"]):
    raise SystemExit(1)
```
