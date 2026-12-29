# Check observation alignment before a handoff

Use `check-axis` when metadata and an observation-indexed export will be consumed together. Separate before-and-after checks can each pass even when the two exports disagree about scope or row order. MuData, for example, explicitly maps global observations to their rows in each modality. [MuData observation map](https://github.com/scverse/mudata/blob/main/src/mudata/_core/mudata.py#L963) · [AnnData field reassignment issue](https://github.com/scverse/anndata/issues/713)

## Replay an axis receipt

From the project root, compare the bundled sidecar with the metadata and save a fresh result.

```sh
cellmeta-receipt check-axis fixtures/before.json fixtures/align-observations.tsv --binding keyed > axis.json
cellmeta-receipt verify-axis fixtures/before.json fixtures/align-observations.tsv --binding keyed --receipt axis.json
```

Both commands should exit 0. Switching to positional binding on replay changes the treatment of the reordered rows and returns 1. For a selected roster, repeat the original `--expected-observations` option. See [verification outcomes](replay.md) for details.

## Choose the consumer’s binding

```sh
cellmeta-receipt check-axis metadata.json observations.tsv --binding keyed
cellmeta-receipt check-axis metadata.json observations.tsv --binding positional
cellmeta-receipt check-axis metadata.json observations.tsv --binding keyed --expected-observations selected.tsv
```

| Binding | When the check passes |
| --- | --- |
| `keyed` | The observation sidecar and metadata contain the same literal IDs. Different order appears as an expected change. |
| `positional` | The two inputs contain the same IDs in the same order. |
| `keyed` with `selected.tsv` | The axis contains exactly the declared selected IDs, and every declared ID exists in metadata. Unselected metadata rows appear as expected evidence. The roster declares membership, while order is compared against the selected metadata rows. |

For positional binding of a selected cohort, export a typed metadata snapshot for that same cohort in its intended order. The command checks the files supplied and performs no rewrite or reindexing.

The axis and optional roster use plain UTF-8, one literal ID per line, with no header. The parser accepts an initial UTF-8 BOM, LF or CRLF, or a final ID without a line break. It preserves case, spaces in nonblank IDs, Unicode spelling, and distinct IDs such as `001`, `1`, and `NA`. A blank or duplicate line, control character, or malformed UTF-8 is an input error. Each sidecar is limited to 64 MiB, 100,000 observations, and 4,096 characters per ID. The typed snapshot uses the existing validated JSON format.

## Reorder a complete metadata snapshot

Use `align-axis` when the sidecar and metadata contain the same full set of IDs
and a downstream step requires positional binding. Pass a new output path.

```sh
cellmeta-receipt align-axis metadata.json observations.tsv --output aligned.json
cellmeta-receipt check-axis aligned.json observations.tsv --binding positional --counts-only
```

From a repository checkout, use `fixtures/before.json` and
`fixtures/align-observations.tsv` for a complete synthetic example. Positional
preflight returns `1` for the original snapshot and `0` for the aligned one.

The command preserves each row's typed values and the original column and category
declarations. The output is a derived snapshot. Keep the original snapshot for
its exporter metadata and native-file fingerprint. Exit `0` means a complete
aligned file was written. Exit `1` reports membership mismatch counts, and exit
`2` covers invalid inputs or output errors. The original files remain available
for comparison. To reduce the cohort, first export the intended subset and
check its selection separately.

## Interpret the result

With metadata `001`, `1`, `O-3` and axis `O-3`, `001`, `1`, keyed binding passes and records one expected order change. Positional binding blocks at the first different shared position. If an export should contain exactly `O-3` and `001`, declare those IDs in the roster. A same-length export containing `O-3` and `1` then flags both the missing and unexpected axis IDs.

The axis receipt has `receiptType: "observation-axis"` and `schemaVersion: 1`. It records `binding`, `scope`, `compatible`, `inputs` with exact SHA-256 fingerprints, `shape` with all three observation counts, and `counts` grouped by finding kind. [Axis receipt JSON Schema](../schemas/axis-receipt-v1.schema.json)

| Finding | Meaning |
| --- | --- |
| `missing_axis_observation` | A required ID is absent from the sidecar. |
| `missing_metadata_observation` | An axis ID in full scope, or a required roster ID in selected scope, is absent from metadata. |
| `unexpected_axis_observation` | A selected-scope export contains an ID outside the roster. |
| `metadata_outside_selection` | A metadata ID outside the selected roster is present. This record is expected. |
| `row_reordered` | The first relative order difference among IDs shared by both inputs and in scope. It is expected for keyed binding. |

Exit `0` means compatible inputs, and exit `1` means a well-formed mismatch. Both write a receipt. Exit `2` means invalid input or invocation. By default, the receipt retains up to 100 detail records. Use `--max-details` from 0 to 1,000, or `--counts-only` to omit individual IDs, row positions, and all detail records while keeping exact counts and fingerprints.
