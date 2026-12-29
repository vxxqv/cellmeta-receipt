# Changelog

## 0.5.0

- Recompute saved comparisons using `verify` and `verify-axis` with explicitly supplied inputs and options.
- Report replay agreement separately from compatibility. Expose changed top-level fields without echoing observation values.
- Add a saved control, a replay result schema and the Python helper `verify_receipt`. Existing check formats remain unchanged.

## 0.4.1

- Find the native R colData replacement walkthrough from the project website.
- Check that the walkthrough link remains visible from the live examples page.

## 0.4.0

- Add an optional native R helper that replaces `colData` in an in-memory SummarizedExperiment or SingleCellExperiment by literal observation ID.
- Require a complete one-to-one ID match before replacement. Preserve factor levels, typed missing values, and assay order and values.
- Include the helper, a worked example, and the native regression test in the tagged source and source distribution.

## 0.3.0

- Add `align-axis` to write a derived typed snapshot in exact observation order when both inputs contain the same literal IDs.
- Preserve typed values and category declarations. Reject duplicate or different IDs and keep existing output files intact.
- Bundle a synthetic alignment example and retain the existing comparison and axis receipt formats.

## 0.2.1

- Keep invalid snapshot and policy details out of counts-only comparison diagnostics. A detailed comparison keeps the existing local diagnostics.
- Explain the receipt count fields, replay, and what to check before sharing.

## 0.2.0

- Check a typed metadata snapshot against a separate observation axis with `check-axis`. Specify keyed or positional consumption, or supply an exact selected roster for keyed binding.
- Record source fingerprints, membership and order evidence in an observation-axis receipt. Existing snapshot-to-snapshot receipts retain their schema.
- Add the verified native Seurat conversion and deliberate loss examples to the source distribution.

## 0.1.0

- Compare typed observation snapshots after exporting from AnnData, Bioconductor or Seurat. Preserve exact identities, missing values, ordered categories, and policy evidence.
