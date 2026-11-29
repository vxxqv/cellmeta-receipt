"""Export only observation metadata from a local H5AD file."""

import argparse
from hashlib import file_digest
import importlib.metadata
import json
import math
from pathlib import Path
import sys

from cellmeta_receipt.inputs import InputError, MAX_BYTES, MAX_COLUMNS, MAX_OBSERVATIONS, MAX_VALUES, snapshot_from_data


def shape_signature(path):
    status = path.stat()
    return status.st_dev, status.st_ino, status.st_size, status.st_mtime_ns


def read_obs(path, selected):
    import h5py
    import pandas as pd
    from anndata.io import read_elem

    def text(value):
        return value.decode("utf-8") if isinstance(value, bytes) else str(value)

    with h5py.File(path, "r") as root:
        group = root.get("obs")
        if not isinstance(group, h5py.Group):
            raise InputError("source is missing the obs metadata group")
        if "_index" not in group.attrs or "column-order" not in group.attrs:
            raise InputError("obs is missing the AnnData dataframe attributes")
        index = group.get(text(group.attrs["_index"]))
        if not isinstance(index, h5py.Dataset) or len(index.shape) != 1:
            raise InputError("obs index must be a one-dimensional literal string dataset")
        names = [text(name) for name in group.attrs["column-order"]]
        if selected and any(name not in names for name in selected):
            raise InputError("at least one requested column is absent from obs")
        chosen = selected or names
        if len(chosen) != len(set(chosen)):
            raise InputError("obs column selection contains duplicates")
        count = index.shape[0]
        if count > MAX_OBSERVATIONS or len(chosen) > MAX_COLUMNS or count * len(chosen) > MAX_VALUES:
            raise InputError("obs exceeds the snapshot limits, select fewer metadata columns or use a bounded export")
        ids = read_elem(index).tolist()
        specs, converted = [], []
        for name in chosen:
            series = pd.Series(read_elem(group[name]), copy=False)
            specs.append(column_spec(name, series, pd))
            converted.append([scalar(value, specs[-1]["kind"], pd) for value in series])
    if not specs:
        return specs, [{"id": identifier, "values": []} for identifier in ids]
    observations = [
        {"id": identifier, "values": list(values)}
        for identifier, values in zip(ids, zip(*converted, strict=True), strict=True)
    ]
    return specs, observations


def column_spec(name, series, pd):
    kind = None
    if isinstance(series.dtype, pd.CategoricalDtype):
        levels = series.cat.categories.tolist()
        if not all(isinstance(level, str) for level in levels):
            raise InputError(f"column {name!r} has nonstring category levels, select a supported column")
        return {"name": name, "kind": "category", "ordered": bool(series.cat.ordered), "levels": levels}
    if pd.api.types.is_bool_dtype(series.dtype):
        kind = "boolean"
    elif pd.api.types.is_integer_dtype(series.dtype):
        kind = "integer"
    elif pd.api.types.is_float_dtype(series.dtype):
        if series.dtype.itemsize > 8:
            raise InputError(f"column {name!r} uses more than 64 bits of floating-point precision")
        kind = "number"
    elif pd.api.types.is_string_dtype(series.dtype):
        kind = "string"
    if kind is None:
        raise InputError(f"column {name!r} has unsupported dtype {series.dtype}, select supported columns explicitly")
    return {"name": name, "kind": kind}


def scalar(value, kind, pd):
    if pd.api.types.is_scalar(value) and pd.isna(value):
        return None
    if kind == "boolean":
        return bool(value)
    if kind == "integer":
        return str(value)
    if kind == "number":
        if not math.isfinite(value):
            raise InputError("infinite observation numbers are unsupported")
        return format(value, ".17g")
    if isinstance(value, str):
        return value
    raise InputError("text metadata must contain literal strings and missing values")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("--column", action="append", default=[], help="select a literal obs column, repeatable")
    args = parser.parse_args()
    try:
        signature = shape_signature(args.file)
        columns, observations = read_obs(args.file, args.column)
        with args.file.open("rb") as handle:
            digest = file_digest(handle, "sha256").hexdigest()
        if shape_signature(args.file) != signature:
            raise InputError("source changed during the snapshot")
        versions = {name: importlib.metadata.version(name) for name in ("anndata", "h5py", "pandas")}
        snapshot = {
            "schemaVersion": 1,
            "source": {"kind": "anndata-h5ad-obs", "sha256": digest, "versions": versions},
            "columns": columns,
            "observations": observations,
        }
        snapshot_from_data(snapshot)
        output = json.dumps(snapshot, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
        if len(output) + 1 > MAX_BYTES:
            raise InputError("serialized snapshot exceeds 64 MiB")
    except ImportError as error:
        print(f"H5AD export needs anndata, h5py and pandas: {error}", file=sys.stderr)
        return 2
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"H5AD export: {error}", file=sys.stderr)
        return 2
    print(output)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
