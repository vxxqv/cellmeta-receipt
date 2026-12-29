# Read and share a metadata receipt

Keep both input snapshots, the policy, and the CellMeta Receipt release version with the detailed report. To repeat the comparison, run the same command against the exact snapshot and policy bytes.

## Diagnose a replay mismatch

Use [verify](replay.md) with the original comparison options. Changes to `inputs` can come from a line-ending change even if the same rows are present. Changes to `details` or `detailsOmitted` can result from different detail limits. Keep both receipts for inspection before changing the policy.

## Read the finding counts

| Field | What it records |
| --- | --- |
| `compatible` | Whether every observed difference was expected by the declared policy. |
| `shape` | The number of observations and columns in each snapshot. |
| `counts.expected`, `counts.unexpected` | The complete number of findings in each category. |
| `counts.byKind` | Findings grouped by kind across both expectation categories. A single column may contribute a type change and multiple value changes. |
| `details`, `detailsOmitted` | A bounded list of findings and the number of additional findings. The details limit affects the list only. |
| `inputs` | SHA-256 of both snapshot files and the supplied policy. A snapshot may declare a native artifact digest. Those native digests come from the snapshots. |

The default policy permits no changes. A declared row reorder is a single finding about the relative order of shared keys. Missing or added keys are separate findings. The comparison aligns shared observations by literal ID before inspecting values. See the [machine-readable schema](../schemas/receipt-v1.schema.json) and the [axis preflight guide](axis-preflight.md) for downstream position-based binding.

## Inspect a short example

```sh
cellmeta-receipt check fixtures/before.json fixtures/after-flat.json --max-details 1 > receipt.json
```

The synthetic flat conversion exits `1`. Its report records seven unexpected findings, comprising two type changes and five value changes. It stores one finding and reports six in `detailsOmitted`.

```sh
cellmeta-receipt check fixtures/before.json fixtures/after-control.json --policy fixtures/allow-row-reorder.json --counts-only > counts.json
```

The typed control exits `0` because its only finding is a reorder that the supplied policy declares expected. The counts-only report still records that finding. The `details` field is absent.

## Choose what to share

Use a detailed receipt for local review when somebody needs the affected IDs, field names, values, or category declarations. `--counts-only` keeps the dimensions, category counts, and original fingerprints. Review those remaining totals and digests before sharing. A party who already holds a candidate file can use its digest to test whether it matches a receipt.

From version 0.2.1, invalid files and policies in counts-only checks return exit `2` with a generic diagnostic for the selected command. The detailed local command retains the underlying error messages. Keep raw input files and detailed command logs with the evidence you use to reproduce the result.
