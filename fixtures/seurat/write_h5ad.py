"""Write and independently reread the synthetic AnnData input."""

import argparse
from pathlib import Path

import anndata as ad
import numpy as np
import pandas as pd
from scipy.sparse import csr_matrix


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("path", type=Path)
args = parser.parse_args()

ids = ["O-03", "O-01", "O-04", "O-02"]
features = ["F-001", "F-002", "F-003"]
counts = np.array([[1, 0, 2], [0, 3, 1], [2, 0, 0], [1, 1, 0]], dtype=np.int64)
observations = pd.DataFrame({
    "donor_code": pd.array(["001", "010", "002", "001"], dtype="string"),
    "review": pd.array(["NA", pd.NA, "", "reviewed"], dtype="string"),
    "grade": pd.Categorical(["low", "high", "high", None],
                            categories=["low", "middle", "high", "unused"], ordered=True),
    "accepted": pd.array([True, False, pd.NA, True], dtype="boolean"),
}, index=pd.Index(ids))

with ad.settings.override(allow_write_nullable_strings=True):
    before = ad.AnnData(X=csr_matrix(counts), obs=observations, var=pd.DataFrame(index=features))
    before.write_h5ad(args.path, convert_strings_to_categoricals=False)

stored = ad.read_h5ad(args.path)
pd.testing.assert_frame_equal(stored.obs, observations)
assert stored.var_names.tolist() == features
np.testing.assert_array_equal(stored.X.toarray(), counts)
