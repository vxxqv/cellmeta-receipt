# Synthetic fixture provenance

The fixture starts from four synthetic observation IDs and four metadata columns. The native H5AD has shape `4 × 0` with no `X` matrix. The three controlled RDS artifacts have `0 × 4` dimensions and no assay data. The independent anndataR output also has zero feature rows.

| File | Origin |
| --- | --- |
| `native/before.h5ad` | AnnData 0.13.3.post0 with pandas 2.3.3 and h5py 3.16.0. The standalone generator checks the typed read-back and independently checks the native HDF5 category codes and null-mask encodings. |
| `native/after-control.rds` | R 4.6.1 and SummarizedExperiment 1.42.0. The script reconstructs typed values and reverses only the row order. |
| `native/after-flat.rds` | Base R `read.delim` on an intentionally untyped TSV export. The script checks observed integer, category, and missing-as-text changes. |
| `native/after-legacy.rds` | The documented older factor-code assignment pattern from issue #122, replayed on the fixture's codes. It is a controlled reproducer, with no current converter used in this path. |
| `native/after-anndatar.rds` | `anndataR::read_h5ad(..., as = "SingleCellExperiment")` operating on the same native fixture. The comparison was strict. Version evidence appears in the typed snapshot. |

Each snapshot JSON records the SHA-256 of its native fixture. Normal tests check those hashes and the expected outcomes. The demo JSON files are generated from these same snapshots.

## Recreate the synthetic formats

Run `generate/export-before.py` and then `generate/import-after.R` in a separate working directory. Install the Python and R producer packages at the versions shown above. The scripts write raw metadata controls and the native artifacts in that working directory. They assert the expected missingness, factor levels, and exact altered observation IDs.

Re-export the H5AD with `integrations/export_h5ad_obs.py`. The R exporter can run as a script on these trusted assay-free RDS fixtures when given their lowercase SHA-256 digest. For an existing analysis object, use the in-memory R function described in the README.

For the independent current-converter replay, with R 4.6 or newer and `anndataR`, `rhdf5`, `SingleCellExperiment`, and `jsonlite` installed, run from repository root.

```sh
Rscript --vanilla integrations/replay_anndatar.R fixtures/native/before.h5ad rebuilt.rds rebuilt.json
cellmeta-receipt check fixtures/before.json rebuilt.json
```

Newly serialized native files may have different bytes. The receipt hashes describe the exact artifacts that produced each checked-in snapshot.
