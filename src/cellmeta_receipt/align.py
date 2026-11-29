"""Reorder exported observation metadata by its literal IDs."""

import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from .inputs import MAX_BYTES, InputError


def align_snapshot(metadata, axis, destination):
    """Write a derived snapshot in the exact order of a compatible axis."""
    metadata_ids = metadata.observations.keys()
    axis_ids = set(axis.identifiers)
    missing = len(axis_ids - metadata_ids)
    extra = len(metadata_ids - axis_ids)
    if missing or extra:
        return missing, extra

    output = {
        "schemaVersion": 1,
        "source": {"kind": "aligned-observation-metadata"},
        "columns": [column.evidence() for column in metadata.columns],
        "observations": [{"id": key, "values": metadata.observations[key]} for key in axis.identifiers],
    }
    destination = Path(destination)
    temporary = None
    try:
        # Link only after writing successfully. A concurrent writer or an
        # existing input at the destination must keep its original bytes.
        with NamedTemporaryFile(mode="w", encoding="utf-8", newline="\n", dir=destination.parent,
                                prefix=".cellmeta-", suffix=".json", delete=False) as handle:
            temporary = Path(handle.name)
            json.dump(output, handle, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
            handle.write("\n")
        if temporary.stat().st_size > MAX_BYTES:
            raise InputError("aligned snapshot exceeds the supported snapshot size")
        os.link(temporary, destination)
    finally:
        if temporary is not None:
            temporary.unlink(missing_ok=True)
    return 0, 0
