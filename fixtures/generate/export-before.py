"""Write a native AnnData metadata fixture and independent format checks."""

from pathlib import Path
import csv
import importlib.metadata
import json

import anndata as ad
import h5py
import numpy as np
import pandas as pd


HERE = Path.cwd()
CELL_IDS = ["cell-3", "cell-1", "cell-4", "cell-2"]
CATEGORIES = ["low", "middle", "high", "unused"]


def write_tsv(path, fields, rows):
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter="\t", lineterminator="\n")
        writer.writerow(fields)
        writer.writerows(rows)


def main():
    obs = pd.DataFrame({
        "donor_code": pd.array(["001", "010", "002", "001"], dtype="string"),
        "review": pd.array(["NA", pd.NA, "", "reviewed"], dtype="string"),
        "grade": pd.Categorical(["low", "high", "high", None], categories=CATEGORIES, ordered=True),
        "accepted": pd.array([True, False, pd.NA, True], dtype="boolean"),
    }, index=pd.Index(CELL_IDS))
    artifact = HERE / "before.h5ad"
    # Metadata-only native AnnData, with no matrix or feature observations.
    with ad.settings.override(allow_write_nullable_strings=True):
        ad.AnnData(obs=obs, shape=(len(obs), 0)).write_h5ad(artifact, convert_strings_to_categoricals=False)

    reopened = ad.read_h5ad(artifact)
    pd.testing.assert_frame_equal(obs, reopened.obs)
    assert reopened.shape == (4, 0) and reopened.X is None
    with h5py.File(artifact, "r") as file:
        # Check the on-disk identity and missingness independently from AnnData.
        assert file["obs/grade/categories"].asstr()[:].tolist() == CATEGORIES
        assert file["obs/grade/codes"][:].tolist() == [0, 2, 2, -1]
        assert bool(file["obs/grade"].attrs["ordered"])
        assert file["obs/review/mask"][:].tolist() == [False, True, False, False]
        assert file["obs/review/values"].asstr()[0] == "NA"

    schemas = []
    for name, series in reopened.obs.items():
        if isinstance(series.dtype, pd.CategoricalDtype):
            schemas.append((name, "category", str(series.cat.ordered).lower(), "|".join(series.cat.categories)))
        else:
            kind = "boolean" if pd.api.types.is_bool_dtype(series.dtype) else "string"
            schemas.append((name, kind, "", ""))
    write_tsv(HERE / "before.schema.tsv", ("column", "kind", "ordered", "levels"), schemas)

    def token(value):
        if pd.isna(value):
            return "m:"
        if isinstance(value, (bool, np.bool_)):
            return f"v:{str(value).lower()}"
        return f"v:{value}"

    rows = [(cell, *(token(value) for value in values))
            for cell, values in zip(reopened.obs_names, reopened.obs.itertuples(index=False, name=None), strict=True)]
    write_tsv(HERE / "before.values.tsv", ("cell_id", *reopened.obs.columns), rows)

    flat = reopened.obs.copy()
    flat["accepted"] = flat["accepted"].map({True: "TRUE", False: "FALSE"})
    flat.to_csv(HERE / "metadata-flat.tsv", sep="\t", index_label="cell_id", na_rep="NA", lineterminator="\n")
    write_tsv(HERE / "category-codes.tsv", ("cell_id", "grade_code"),
              zip(reopened.obs_names, reopened.obs["grade"].cat.codes, strict=True))
    environment = {package: importlib.metadata.version(package) for package in ("anndata", "pandas", "h5py")}
    (HERE / "python-versions.json").write_text(json.dumps(environment, indent=2) + "\n", encoding="utf-8")
    print("PASS: AnnData readback and independent HDF5 encoding checks")


if __name__ == "__main__":
    main()
