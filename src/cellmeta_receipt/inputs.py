"""Validate typed snapshots and explicitly declared comparison rules."""

from dataclasses import dataclass
import hashlib
import json
from pathlib import Path
import re


MAX_BYTES = 64 * 1024 * 1024
MAX_OBSERVATIONS = 100_000
MAX_COLUMNS = 256
MAX_VALUES = 1_000_000
MAX_TEXT = 4096
KINDS = {"string", "integer", "number", "boolean", "category"}
INTEGER = re.compile(r"(?:0|-?[1-9][0-9]{0,127})\Z")
NUMBER = re.compile(r"-?(?:0|[1-9][0-9]{0,127})(?:\.[0-9]{1,128})?(?:[Ee][+-]?[0-9]{1,4})?\Z")
SHA256 = re.compile(r"[a-f0-9]{64}\Z")
KIND_TRANSITIONS = {
    ("category", "string"), ("string", "category"),
    ("integer", "string"), ("string", "integer"),
    ("integer", "number"), ("number", "integer"),
}


class InputError(ValueError):
    """A snapshot or policy that cannot be interpreted exactly."""


@dataclass(frozen=True)
class Category:
    ordered: bool
    levels: tuple[str, ...]

    def evidence(self):
        return {"ordered": self.ordered, "levels": list(self.levels)}


@dataclass(frozen=True)
class Column:
    name: str
    kind: str
    category: Category | None = None

    def evidence(self):
        result = {"name": self.name, "kind": self.kind}
        if self.category is not None:
            result.update(self.category.evidence())
        return result


@dataclass(frozen=True)
class Snapshot:
    columns: tuple[Column, ...]
    observations: dict[str, tuple]
    snapshot_sha256: str | None
    native_sha256: str | None


@dataclass(frozen=True)
class ObservationAxis:
    identifiers: tuple[str, ...]
    sha256: str


@dataclass(frozen=True)
class Rule:
    destination: str
    kind_change: tuple[str, str] | None = None
    expected_category: Category | None = None


@dataclass(frozen=True)
class Policy:
    allow_row_reorder: bool
    rules: dict[str, Rule]
    sha256: str | None


def _fields(value, required, optional, where):
    if not isinstance(value, dict):
        raise InputError(f"{where} must be an object")
    for name in required:
        if name not in value:
            raise InputError(f"{where} is missing {name!r}")
    for name in value:
        if name not in required and name not in optional:
            raise InputError(f"{where} has unknown field {name!r}")


def _array(value, where, maximum):
    if not isinstance(value, list) or len(value) > maximum:
        raise InputError(f"{where} must be an array of at most {maximum} items")
    return value


def _text(value, where, *, identifier=False):
    if not isinstance(value, str) or len(value) > MAX_TEXT:
        raise InputError(f"{where} must be a string of at most {MAX_TEXT} characters")
    try:
        value.encode("utf-8")
    except UnicodeError as error:
        raise InputError(f"{where} must be valid Unicode") from error
    if identifier and (not value.strip() or any(ord(character) < 32 or 127 <= ord(character) <= 159 for character in value)):
        raise InputError(f"{where} must be a nonblank literal identifier without control characters")
    return value


def _hash(value, where):
    if not isinstance(value, str) or SHA256.fullmatch(value) is None:
        raise InputError(f"{where} must be a lowercase SHA-256 digest")
    return value


def _version(value, where):
    if type(value) is not int or value != 1:
        raise InputError(f"{where}.schemaVersion must be 1")


def _category(value, where):
    _fields(value, ("ordered", "levels"), (), where)
    if type(value["ordered"]) is not bool:
        raise InputError(f"{where}.ordered must be a boolean")
    levels = tuple(_text(item, f"{where}.levels[{index}]") for index, item in enumerate(
        _array(value["levels"], f"{where}.levels", MAX_OBSERVATIONS)
    ))
    if len(set(levels)) != len(levels):
        raise InputError(f"{where}.levels must contain distinct strings")
    return Category(value["ordered"], levels)


def _column(item, where):
    _fields(item, ("name", "kind"), ("ordered", "levels"), where)
    name = _text(item["name"], f"{where}.name", identifier=True)
    kind = _text(item["kind"], f"{where}.kind")
    if kind not in KINDS:
        raise InputError(f"{where} has unsupported kind {kind!r}")
    category_fields = {key: item[key] for key in ("ordered", "levels") if key in item}
    if kind == "category":
        return Column(name, kind, _category(category_fields, where))
    if category_fields:
        raise InputError(f"{where}: levels and ordered apply only to category columns")
    return Column(name, kind)


def _scalar(value, kind, levels, where):
    if value is None:
        return value
    if kind == "boolean":
        if type(value) is not bool:
            raise InputError(f"{where} must be boolean or null")
        return value
    value = _text(value, where)
    if kind == "integer" and INTEGER.fullmatch(value) is None:
        raise InputError(f"{where} must be canonical integer text or null")
    if kind == "number" and NUMBER.fullmatch(value) is None:
        raise InputError(f"{where} must be finite decimal text or null")
    if kind == "category" and value not in levels:
        raise InputError(f"{where} is outside the declared category levels")
    return value


def _read_json(path, max_bytes=MAX_BYTES):
    with Path(path).open("rb") as handle:
        data = handle.read(max_bytes + 1)
    if len(data) > max_bytes:
        raise InputError(f"{Path(path).name} exceeds {max_bytes} bytes")

    def unique(pairs):
        result = {}
        for key, value in pairs:
            if key in result:
                raise InputError(f"duplicate JSON key {key!r}")
            result[key] = value
        return result

    def constant(token):
        raise InputError(f"JSON value {token!r} is not supported")

    try:
        value = json.loads(data.decode("utf-8-sig"), object_pairs_hook=unique, parse_constant=constant)
    except (UnicodeError, ValueError, RecursionError) as error:
        raise InputError(f"{Path(path).name}: invalid JSON: {error}") from error
    return value, hashlib.sha256(data).hexdigest()


def load_snapshot(path):
    value, digest = _read_json(path)
    return snapshot_from_data(value, digest=digest)


def load_observation_axis(path):
    """Read and hash a bounded UTF-8 sidecar holding one literal ID per line."""
    path = Path(path)
    # A character can occupy four UTF-8 bytes, plus an optional BOM and CRLF.
    line_limit = MAX_TEXT * 4 + 5
    digest = hashlib.sha256()
    identifiers = {}
    total_bytes = 0
    with path.open("rb") as handle:
        for number, raw_line in enumerate(iter(lambda: handle.readline(line_limit + 1), b""), 1):
            where = f"{path.name} line {number}"
            total_bytes += len(raw_line)
            if total_bytes > MAX_BYTES or number > MAX_OBSERVATIONS:
                raise InputError(f"{path.name} exceeds {MAX_BYTES} bytes or {MAX_OBSERVATIONS} observations")
            if len(raw_line) > line_limit:
                raise InputError(f"{where} exceeds the maximum UTF-8 line length")
            digest.update(raw_line)
            clean_line = raw_line[:-2] if raw_line.endswith(b"\r\n") else raw_line.removesuffix(b"\n")
            try:
                value = clean_line.decode("utf-8-sig" if number == 1 else "utf-8")
            except UnicodeError as error:
                raise InputError(f"{where} must be valid UTF-8") from error
            identifier = _text(value, where, identifier=True)
            if identifier in identifiers:
                raise InputError(f"{where} duplicates the observation ID on line {identifiers[identifier]}")
            identifiers[identifier] = number
    return ObservationAxis(tuple(identifiers), digest.hexdigest())


def snapshot_from_data(value, *, digest=None):
    """Validate an adapter-produced snapshot before it is written."""
    _fields(value, ("schemaVersion", "source", "columns", "observations"), (), "snapshot")
    _version(value["schemaVersion"], "snapshot")
    source = value["source"]
    _fields(source, ("kind",), ("sha256", "versions"), "snapshot.source")
    _text(source["kind"], "snapshot.source.kind", identifier=True)
    native = _hash(source["sha256"], "snapshot.source.sha256") if "sha256" in source else None
    if "versions" in source:
        if not isinstance(source["versions"], dict) or len(source["versions"]) > 32:
            raise InputError("snapshot.source.versions must be an object of up to 32 text values")
        for name, version in source["versions"].items():
            _text(name, "version name", identifier=True)
            _text(version, "version value", identifier=True)

    columns = tuple(_column(column, f"columns[{index}]") for index, column in enumerate(
        _array(value["columns"], "columns", MAX_COLUMNS)
    ))
    if len({column.name for column in columns}) != len(columns):
        raise InputError("column names must be distinct")
    rows = _array(value["observations"], "observations", MAX_OBSERVATIONS)
    if len(rows) * len(columns) > MAX_VALUES:
        raise InputError(f"snapshot exceeds {MAX_VALUES} metadata values")
    levels = tuple(set(column.category.levels) if column.category else None for column in columns)
    observations = {}
    for index, row in enumerate(rows):
        where = f"observations[{index}]"
        _fields(row, ("id", "values"), (), where)
        identifier = _text(row["id"], f"{where}.id", identifier=True)
        if identifier in observations:
            raise InputError(f"{where}: duplicate observation identity {identifier!r}")
        fields = _array(row["values"], f"{where}.values", len(columns))
        if len(fields) != len(columns):
            raise InputError(f"{where}.values must contain one value per column")
        observations[identifier] = tuple(
            _scalar(field, column.kind, allowed, f"{where}.values[{position}]")
            for position, (field, column, allowed) in enumerate(zip(fields, columns, levels, strict=True))
        )
    return Snapshot(columns, observations, digest, native)


def load_policy(path=None):
    if path is None:
        return Policy(False, {}, None)
    value, digest = _read_json(path, max_bytes=1024 * 1024)
    _fields(value, ("schemaVersion",), ("allowRowReorder", "columnMappings"), "policy")
    _version(value["schemaVersion"], "policy")
    allow_reorder = value.get("allowRowReorder", False)
    if type(allow_reorder) is not bool:
        raise InputError("allowRowReorder must be a boolean")
    rules = {}
    for index, item in enumerate(_array(value.get("columnMappings", []), "columnMappings", MAX_COLUMNS)):
        where = f"columnMappings[{index}]"
        _fields(item, ("from",), ("to", "allowKind", "expectCategory"), where)
        name = _text(item["from"], f"{where}.from", identifier=True)
        dest = _text(item.get("to", name), f"{where}.to", identifier=True)
        if name in rules:
            raise InputError(f"{where}: duplicate mapping for {name!r}")
        pair = None
        if "allowKind" in item:
            change = item["allowKind"]
            _fields(change, ("from", "to"), (), f"{where}.allowKind")
            pair = tuple(_text(change[key], f"{where}.allowKind.{key}") for key in ("from", "to"))
            if pair not in KIND_TRANSITIONS:
                raise InputError(f"{where}: unsupported kind conversion {pair[0]!r} to {pair[1]!r}")
        category = _category(item["expectCategory"], f"{where}.expectCategory") if "expectCategory" in item else None
        if pair and pair[1] == "category" and category is None:
            raise InputError(f"{where}: converting to category requires expectCategory")
        rules[name] = Rule(dest, pair, category)
    return Policy(allow_reorder, rules, digest)
