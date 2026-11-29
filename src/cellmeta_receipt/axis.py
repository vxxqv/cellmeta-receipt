"""Check whether exported observations bind to a typed metadata snapshot."""

from .compare import MAX_DETAILS, _Diff, _source
from .inputs import InputError


def compare_axis(metadata, axis, binding, roster=None, *, max_details=100, counts_only=False):
    """Compare literal IDs under a declared keyed or positional binding."""
    if binding not in ("keyed", "positional"):
        raise InputError("binding must be keyed or positional")
    if roster is not None and binding != "keyed":
        raise InputError("an expected observation roster requires keyed binding")
    if type(max_details) is not int or not 0 <= max_details <= MAX_DETAILS:
        raise InputError(f"max_details must be an integer from 0 to {MAX_DETAILS}")
    if type(counts_only) is not bool:
        raise InputError("counts_only must be a boolean")

    diff = _Diff(0 if counts_only else max_details)
    metadata_ids = metadata.observations
    axis_ids = set(axis.identifiers)
    required = roster.identifiers if roster is not None else tuple(metadata_ids)
    required_ids = set(required)

    for identifier in required:
        if identifier not in axis_ids:
            diff.add("missing_axis_observation", observation=identifier)
        if identifier not in metadata_ids:
            diff.add("missing_metadata_observation", observation=identifier)
    for identifier in axis.identifiers:
        if identifier not in required_ids:
            kind = "unexpected_axis_observation" if roster is not None else "missing_metadata_observation"
            diff.add(kind, observation=identifier)
    if roster is not None:
        for identifier in metadata_ids:
            if identifier not in required_ids:
                diff.add("metadata_outside_selection", expected=True, observation=identifier)

    # Compare only shared required IDs, keeping membership and order evidence distinct.
    meta_order = (key for key in metadata_ids if key in required_ids and key in axis_ids)
    axis_order = (key for key in axis.identifiers if key in required_ids and key in metadata_ids)
    for position, (meta_id, axis_id) in enumerate(zip(meta_order, axis_order, strict=True), 1):
        if meta_id != axis_id:
            diff.add("row_reordered", expected=binding == "keyed", sharedPosition=position,
                     metadataObservation=meta_id, axisObservation=axis_id)
            break

    report = {
        "schemaVersion": 1,
        "receiptType": "observation-axis",
        "compatible": diff.counts["unexpected"] == 0,
        "binding": binding,
        "scope": "selected" if roster is not None else "full",
        "inputs": {"metadata": _source(metadata), "axisSHA256": axis.sha256,
                   "expectedObservationsSHA256": roster.sha256 if roster is not None else None},
        "shape": {"metadataObservations": len(metadata_ids), "axisObservations": len(axis_ids),
                  "expectedObservations": len(required)},
        "counts": {"expected": diff.counts["expected"], "unexpected": diff.counts["unexpected"],
                   "byKind": dict(diff.categories)},
        "detailsOmitted": diff.counts.total() - len(diff.details),
    }
    if not counts_only:
        report["details"] = diff.details
    return report
