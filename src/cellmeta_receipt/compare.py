"""Compare validated snapshots without rewriting observed differences."""

from collections import Counter
from decimal import Decimal

from .inputs import InputError, Rule, load_policy


MAX_DETAILS = 1000
NUMERIC = {"integer", "number"}


class _Diff:
    def __init__(self, limit):
        self.limit = limit
        self.counts = Counter()
        self.categories = Counter()
        self.details = []

    def add(self, kind, *, expected=False, **evidence):
        status = "expected" if expected else "unexpected"
        self.counts[status] += 1
        self.categories[kind] += 1
        if len(self.details) < self.limit:
            self.details.append({"kind": kind, "status": status, **evidence})


def _mapping(columns, rules):
    names = {column.name for column in columns}
    for name in rules:
        if name not in names:
            raise InputError(f"policy maps absent source column {name!r}")
    destinations = set()
    mapped = []
    for column in columns:
        rule = rules.get(column.name, Rule(column.name))
        if rule.destination in destinations:
            raise InputError(f"policy maps multiple source columns to {rule.destination!r}")
        destinations.add(rule.destination)
        final_kind = column.kind
        if rule.kind_change is not None:
            before_kind, final_kind = rule.kind_change
            if before_kind != column.kind:
                raise InputError(f"policy expects {before_kind!r} in {column.name!r} but baseline declares {column.kind!r}")
        if rule.expected_category is not None and final_kind != "category":
            raise InputError(f"policy expectCategory applies only to a category destination for {column.name!r}")
        mapped.append((column, rule))
    return mapped, destinations


def _compare_columns(diff, before, after, rule):
    if before.name != after.name:
        diff.add("column_renamed", expected=True, sourceColumn=before.name, destinationColumn=after.name)
    if before.kind != after.kind:
        diff.add("kind_changed", expected=(before.kind, after.kind) == rule.kind_change,
                 before=before.evidence(), after=after.evidence())

    category_changed = before.category != after.category and before.category is not None and after.category is not None
    policy_mismatch = rule.expected_category is not None and rule.expected_category != after.category
    if category_changed or policy_mismatch:
        required = rule.expected_category.evidence() if rule.expected_category else None
        diff.add("category_schema_changed" if category_changed else "category_policy_mismatch",
                 expected=category_changed and rule.expected_category == after.category,
                 before=before.evidence(), after=after.evidence(), required=required)


def _equal(left, right, before_kind, after_kind):
    if left is None or right is None:
        return left is right
    if before_kind in NUMERIC and after_kind in NUMERIC:
        return Decimal(left) == Decimal(right)
    # A literal string transition preserves spelling. In particular, "001"
    # differs from the canonical integer text "1" even under an allowKind rule.
    return type(left) is type(right) and left == right


def _source(snapshot):
    return {"snapshotSHA256": snapshot.snapshot_sha256, "nativeSHA256": snapshot.native_sha256}


def compare(before, after, policy=None, *, max_details=100, counts_only=False):
    """Return deterministic evidence and exact counts for a metadata handoff."""
    if type(max_details) is not int or not 0 <= max_details <= MAX_DETAILS:
        raise InputError(f"max_details must be an integer from 0 to {MAX_DETAILS}")
    if type(counts_only) is not bool:
        raise InputError("counts_only must be a boolean")
    if policy is None:
        policy = load_policy()
    diff = _Diff(0 if counts_only else max_details)
    mapped, destinations = _mapping(before.columns, policy.rules)
    after_columns = {column.name: (position, column) for position, column in enumerate(after.columns)}
    shared_columns = []
    for before_position, (column, rule) in enumerate(mapped):
        candidate = after_columns.get(rule.destination)
        if candidate is None:
            diff.add("missing_column", column=column.name, destinationColumn=rule.destination)
            continue
        after_position, after_column = candidate
        _compare_columns(diff, column, after_column, rule)
        shared_columns.append((before_position, column, after_position, after_column))
    for column in after.columns:
        if column.name not in destinations:
            diff.add("added_column", column=column.name)

    before_observations, after_observations = before.observations, after.observations
    for identifier in before_observations:
        if identifier not in after_observations:
            diff.add("missing_observation", observation=identifier)
    for identifier in after_observations:
        if identifier not in before_observations:
            diff.add("added_observation", observation=identifier)
    left_order = [identifier for identifier in before_observations if identifier in after_observations]
    right_order = (identifier for identifier in after_observations if identifier in before_observations)
    for position, (left, right) in enumerate(zip(left_order, right_order, strict=True), 1):
        if left != right:
            diff.add("row_reordered", expected=policy.allow_row_reorder, sharedPosition=position,
                     beforeObservation=left, afterObservation=right)
            break

    for identifier in left_order:
        left, right = before_observations[identifier], after_observations[identifier]
        for before_position, column, after_position, destination in shared_columns:
            original, observed = left[before_position], right[after_position]
            if not _equal(original, observed, column.kind, destination.kind):
                diff.add("value_changed", observation=identifier, column=column.name, destinationColumn=destination.name,
                         before={"kind": column.kind, "value": original}, after={"kind": destination.kind, "value": observed})

    total = diff.counts.total()
    report = {
        "schemaVersion": 1,
        "compatible": diff.counts["unexpected"] == 0,
        "inputs": {"before": _source(before), "after": _source(after), "policySHA256": policy.sha256},
        "shape": {
            "before": {"observations": len(before_observations), "columns": len(before.columns)},
            "after": {"observations": len(after_observations), "columns": len(after.columns)},
        },
        "counts": {"expected": diff.counts["expected"], "unexpected": diff.counts["unexpected"], "byKind": dict(diff.categories)},
        "detailsOmitted": total - len(diff.details),
    }
    if not counts_only:
        report["details"] = diff.details
    return report
