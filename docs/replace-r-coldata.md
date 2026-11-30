# Replace column metadata by observation ID

Use `cellmeta_replace_coldata()` when a trusted in-memory SummarizedExperiment or SingleCellExperiment already has the correct column names and a separate metadata table has one row per observation. The native replacement setter can apply metadata in row order even when the table's names are in a different order. If the names disagree, assay columns can appear under the wrong names. [SummarizedExperiment issue #91](https://github.com/Bioconductor/SummarizedExperiment/issues/91) · [SummarizedExperiment vignette on dimension names](https://bioconductor.org/packages/3.24/bioc/vignettes/SummarizedExperiment/inst/doc/SummarizedExperiment.html)

## Get the R helper

The helper and native test ship in the [v0.4.0 tagged source](https://github.com/vxxqv/cellmeta-receipt/tree/v0.4.0) and both source archives. The Python wheel installs the command-line tool. Use one of these assets to run the R helper. [CellMeta Receipt v0.4.0 release](https://github.com/vxxqv/cellmeta-receipt/releases/tag/v0.4.0)

| Asset | Contents |
| --- | --- |
| `cellmeta-receipt-v0.4.0-source.zip` | Exact release source tree, including the R helper, guide, and test. |
| `cellmeta_receipt-0.4.0.tar.gz` | Python source distribution, including the same R helper, guide, and test. |

Before extracting, compare the archive's SHA-256 with its entry in `SHA256SUMS.txt`. On Linux, use `sha256sum`. On macOS, use `shasum -a 256`. In PowerShell, use `Get-FileHash -Algorithm SHA256`.

## Replace a synthetic table

Open R at the root of the checkout or extracted archive with SummarizedExperiment and S4Vectors installed. Use a native S4Vectors `DataFrame` and explicitly set its row names from your trusted observation IDs. A base R data frame is rejected because its automatic row numbers can look like observation IDs. [Bioconductor installation](https://bioconductor.org/install/)

```r
source("integrations/replace_r_coldata.R")

ids <- c("001", "01", "1")
toy <- matrix(1:6, nrow = 2, dimnames = list(c("feature-a", "feature-b"), ids))
x <- SummarizedExperiment::SummarizedExperiment(assays = list(toy = toy))

incoming <- S4Vectors::DataFrame(
  grade = ordered(c("high", "low", NA), levels = c("low", "high", "unused")),
  note = c("01", "NA", NA_character_),
  row.names = c("01", "001", "1")
)

updated <- cellmeta_replace_coldata(x, incoming)
stopifnot(
  identical(colnames(updated), ids),
  identical(SummarizedExperiment::assay(updated, withDimnames = FALSE), toy),
  identical(SummarizedExperiment::colData(updated)$grade, incoming$grade[c(2L, 1L, 3L)]),
  identical(SummarizedExperiment::colData(updated)$note, c("NA", "01", NA_character_))
)
```

The helper matches names literally and rejects unnamed, blank, duplicated, or mismatched IDs before calling the replacement setter. It reorders only the incoming metadata rows, preserving native values and ordered factor levels. It returns the updated object and leaves the original R object available. It uses the supplied IDs as evidence of identity, so start with an object and table whose IDs you trust.

The replacement covers the **entire** `colData` table. Include any existing columns you want to keep, including SingleCellExperiment labels or size factors if downstream analysis uses them. To reorder the whole experiment instead, use ordinary column subsetting on the original experiment so its assays and metadata move together. [SingleCellExperiment reference](https://bioconductor.org/packages/3.24/bioc/manuals/SingleCellExperiment/man/SingleCellExperiment.pdf)

The helper reads no files and needs no network access. Use the [native snapshot exporter](../README.md#export-native-metadata) and [axis preflight](axis-preflight.md) separately when you need a receipt for an exported handoff.

## Run the native test

With SingleCellExperiment and Matrix also installed, run from the source root:

```sh
Rscript --vanilla tests/check_r_coldata_replacement.R
```

The test uses small synthetic dense and sparse matrices. It checks literal IDs, missing and extra IDs, typed values, and exact underlying assay serialization. It also checks that a SingleCellExperiment retains its alternative experiments and reduced dimension matrices.
