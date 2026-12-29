# CellMeta Receipt

[![CI](https://github.com/vxxqv/cellmeta-receipt/actions/workflows/ci.yml/badge.svg?branch=main)](https://github.com/vxxqv/cellmeta-receipt/actions/workflows/ci.yml) [![Zenodo DOI](https://zenodo.org/badge/DOI/10.5281/zenodo.24666116.svg)](https://doi.org/10.5281/zenodo.24666116)

Check whether an AnnData, Seurat, or Bioconductor handoff preserved the metadata downstream software uses. Compare literal observation IDs, values, missingness, and declared category levels. Record expected transformations without losing the evidence.

[Interactive example and command guide](https://vxxqv.github.io/cellmeta-receipt/) · [Release downloads](https://github.com/vxxqv/cellmeta-receipt/releases)

## Try the four-observation example

The comparison command uses Python 3.11 or newer and has no runtime dependencies. From a checkout, install it and run the included examples.

```sh
python -m pip install .
cellmeta-receipt check fixtures/before.json fixtures/after-flat.json
cellmeta-receipt check fixtures/before.json fixtures/after-control.json --policy fixtures/allow-row-reorder.json --counts-only
```

| Fixture | What happened | Comparison |
| --- | --- | --- |
| `after-flat` | An ordinary flat TSV handoff converted leading-zero text to integers, interpreted the literal `NA` as missing, and lost the ordered category declaration. | Two schema changes and five value changes. |
| `after-control` | A typed R control reordered the same observations while preserving types, values, and all levels. | One expected change under the included reorder policy. |
| `after-legacy` | A controlled replay of a reported historical factor-code pattern changed two labels and dropped the ordered flag. | One category declaration change and two value changes. [Historical zellkonverter #122](https://github.com/theislab/zellkonverter/issues/122) |
| `after-anndatar` | anndataR 1.2.3 used rhdf5 2.56.1 to read the same native H5AD into SingleCellExperiment 1.34.0 under Bioconductor 3.23. | Strict comparison found zero changes on this fixture. |

All four outputs use four synthetic observations and zero feature rows. The first and third rows demonstrate deliberate input paths. The converter result applies to the tested versions and fixture. [Fixtures and regeneration](fixtures/README.md)

## Verify a saved comparison

```sh
cellmeta-receipt verify fixtures/before.json fixtures/after-control.json --policy fixtures/allow-row-reorder.json --counts-only --receipt fixtures/control-counts.json
```

The archived control should return `verified: true` and `recomputedCompatible: true`. A failed comparison can also replay exactly. [Read the replay guide](docs/replay.md) for CI checks and [verify-axis](docs/axis-preflight.md#replay-an-axis-receipt) for ordered exports.

## Check a handoff

1. Export a typed observation snapshot before conversion and another from the converted object. Use the included H5AD and R exporters or create [snapshot JSON](schemas/snapshot-v1.schema.json) from your own metadata accessors.
2. Declare any expected rename, reorder, kind conversion, or category change in a [policy](schemas/policy-v1.schema.json). Keep the policy with your conversion code.
3. Run `cellmeta-receipt check before.json after.json --policy policy.json > receipt.json`. The [report](schemas/receipt-v1.schema.json) records the actual differences, exact summary counts, and SHA-256 hashes of both snapshots and the policy. Exporters can supply the corresponding native artifact hashes.

| Exit code | Outcome |
| --- | --- |
| `0` | Every observed difference was expected. |
| `1` | At least one unexpected difference was observed. A receipt is still written. |
| `2` | An input, policy, or invocation was invalid. Error details are written to standard error. |

`--counts-only` omits detailed names, IDs, category declarations, and values. It retains aggregate counts, dimensions, and artifact hashes. Detailed reports include up to 100 records by default. Use `--max-details N` for up to 1,000, while counts always cover the complete comparison.

[Receipt fields, replay examples, and sharing guidance](docs/receipt-format.md)

## Check metadata against an observation axis

`check-axis` compares a typed metadata snapshot with the observation sidecar from the export a downstream tool will use. Choose `keyed` if the consumer joins by ID or `positional` if it binds the two inputs row by row. To use a subset with keyed binding, declare its exact expected IDs in a separate roster.

```sh
cellmeta-receipt check-axis metadata.json observations.tsv --binding keyed
```

The command reports membership and order evidence without opening an assay. [Binding rules and worked examples](docs/axis-preflight.md) · [Single-cell handoff tutorial](https://vxxqv.github.io/guides/single-cell-handoff/)

If the full ID sets already agree and a downstream tool reads rows in order, use
`cellmeta-receipt align-axis metadata.json observations.tsv --output aligned.json`.
The new typed snapshot follows the sidecar order, with each row matched by its
literal ID. [Align and verify a derived snapshot](docs/axis-preflight.md#reorder-a-complete-metadata-snapshot)

## Expected changes remain visible

The default comparison requires identical types, values, and relative order for shared observation IDs. Index and column spelling stay literal. `allowRowReorder` treats the observed relative reorder as expected. Missing and added IDs remain unexpected.

```json
{
  "schemaVersion": 1,
  "allowRowReorder": true,
  "columnMappings": [
    {
      "from": "grade",
      "to": "grade_label",
      "allowKind": {"from": "category", "to": "string"}
    }
  ]
}
```

This example allows the category to become a text column with a new name. The report still shows the original levels and flags exactly which observation changed if any label or null assignment changes. Supported type allowances are category ↔ string, integer ↔ string, and integer ↔ finite number. An integer-to-text allowance preserves spelling and will flag `001` versus `1`. For a categorical destination, `expectCategory` can declare exact `levels` and `ordered`; it is required for a string-to-category allowance. A stale source kind or ambiguous column mapping is rejected.

Snapshots use JSON `null` for missing values, separate from the strings `NA` and `""`. Categories have literal string levels and an order flag. Integers and finite decimals are stored as text to preserve precision in JSON tools. The core accepts snapshots up to 64 MiB, 100,000 observations, 256 columns, and one million values. Duplicate observation IDs, malformed types, and unknown policy fields cause an input error.

## Export native metadata

For a local H5AD, the optional Python exporter reads the AnnData `obs` group with anndata, h5py, and pandas. The streaming source hash reads the file bytes without interpreting assay matrices. Use `--column` to select supported metadata columns without reading other columns.

```sh
python integrations/export_h5ad_obs.py input.h5ad --column donor_code --column grade > input.json
```

In an R workflow, source the helper and call it on a trusted object already open in memory. It uses `colData()` for Bioconductor objects and observation metadata for Seurat. R needs `jsonlite` and the packages for the object class.

```r
source("integrations/export_r_obs.R")
writeLines(cellmeta_snapshot(converted, columns = c("donor_code", "grade")), "converted.json")
```

The synthetic Seurat replay used anndataR 1.2.3 and SeuratObject 5.4.0. A strict comparison found zero changes in four selected observation columns after conversion from H5AD. A separate Seurat control with deliberately altered metadata produced six findings. Assay values, feature metadata, embeddings, and coordinate alignment need separate validation. [Seurat fixture and commands](fixtures/seurat/README.md) · [AnnData metadata mapping](https://anndatar.scverse.org/reference/as_SingleCellExperiment.html) · [Seurat metadata mapping](https://anndatar.scverse.org/reference/as_Seurat.html)

If you already have a replacement metadata table in R, the optional native helper checks that its row names match every observation ID and orders the replacement before assigning it to a SummarizedExperiment or SingleCellExperiment. [Replace column metadata by ID](docs/replace-r-coldata.md)

## Development

Run `python -B -m unittest discover -s tests -v` after installing the package. The suite checks native hashes, exact numeric comparison, explicit policy changes, null semantics, literal keys, deterministic CLI output, and redacted counts.

Converters and benchmark suites already measure many aspects of format fidelity. CellMeta Receipt gives your workflow a small check of its own typed metadata before and after a specific handoff. [CrossCell conversion benchmark](https://pmc.ncbi.nlm.nih.gov/articles/PMC13678953/) · [Open anndataR string-missingness discussion](https://github.com/scverse/anndataR/issues/444)

MIT licensed. [License](LICENSE)
