"""Compare a saved receipt with a fresh run under caller-selected options."""

import json

from .inputs import InputError, _read_json


def _canonical(value):
    # Python equality equates True and 1. Keep JSON types distinct.
    try:
        return json.dumps(value, allow_nan=False, sort_keys=True, separators=(",", ":"))
    except (ValueError, RecursionError) as exc:
        raise InputError("invalid saved receipt") from exc


def verify_receipt(path, actual):
    """Check every field against a freshly computed check or check-axis result.

    Only names from the trusted comparison result are returned. Unknown saved
    fields are counted, since even field names could disclose private data.
    """
    saved, _ = _read_json(path)
    if not isinstance(saved, dict):
        raise InputError("expected a saved JSON object")
    changed = sorted(
        key for key in actual
        if key not in saved or _canonical(saved[key]) != _canonical(actual[key])
    )
    extras = len(saved.keys() - actual.keys())
    return {
        "verified": not changed and not extras,
        "recomputedCompatible": actual["compatible"],
        "mismatchedFields": changed,
        "extraFieldCount": extras,
    }
