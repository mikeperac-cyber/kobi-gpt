"""Pure-Python core of the Postgres document store: JSON codec, Mongo-style
filter matcher, update engine, sort and projection. No I/O.

Anything outside the supported operator set raises NotImplementedError rather
than matching silently.
"""
import copy
import operator
import re
from datetime import datetime, timedelta, timezone
from typing import Any

from bson import ObjectId

_EPOCH = datetime(1970, 1, 1, tzinfo=timezone.utc)
_MS = timedelta(milliseconds=1)


# --- codec -----------------------------------------------------------------

def encode(value: Any) -> Any:
    if isinstance(value, ObjectId):
        return {"$oid": str(value)}
    if isinstance(value, datetime):
        utc = value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)
        return {"$date": (utc - _EPOCH) // _MS}  # floors to whole ms
    if isinstance(value, dict):
        return {k: encode(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [encode(v) for v in value]
    if isinstance(value, str):
        return value.replace("\x00", "")
    if value is None or isinstance(value, (int, float, bool)):
        return value
    raise TypeError(f"Cannot encode value of type {type(value).__name__}")


def decode(value: Any) -> Any:
    if isinstance(value, dict):
        if len(value) == 1:
            if "$oid" in value:
                return ObjectId(value["$oid"])
            if "$date" in value:
                # timedelta (not fromtimestamp): exact, and safe for pre-1970 on Windows
                return (_EPOCH + value["$date"] * _MS).replace(tzinfo=None)
        return {k: decode(v) for k, v in value.items()}
    if isinstance(value, list):
        return [decode(v) for v in value]
    return value


# --- matcher ---------------------------------------------------------------

def _norm(v: Any) -> Any:
    """Filter values: datetimes become naive UTC at ms precision, like stored docs."""
    if isinstance(v, datetime):
        return decode(encode(v))
    if isinstance(v, (list, tuple)):
        return [_norm(e) for e in v]
    if isinstance(v, dict):
        return {k: _norm(e) for k, e in v.items()}
    return v


def _values(node: Any, parts: list[str]):
    """Yield every value at a dotted path, walking dicts and each array element."""
    if not parts:
        yield node
    elif isinstance(node, dict):
        if parts[0] in node:
            yield from _values(node[parts[0]], parts[1:])
    elif isinstance(node, list):
        if parts[0].isdigit():  # shortcut: a numeric segment only indexes the array (Mongo also tries a field named "0")
            if int(parts[0]) < len(node):
                yield from _values(node[int(parts[0])], parts[1:])
            return
        for el in node:
            yield from _values(el, parts)


def _same(a: Any, b: Any) -> bool:
    return isinstance(a, bool) == isinstance(b, bool) and a == b  # True != 1, as in Mongo


def _eq(vals: list, target: Any) -> bool:
    if target is None:
        return not vals or any(v is None for v in vals)
    for v in vals:
        if _same(v, target):
            return True
        if isinstance(v, list) and not isinstance(target, list) and any(_same(e, target) for e in v):
            return True
    return False


def _flat(vals: list):
    for v in vals:
        yield from (v if isinstance(v, list) else [v])


_CMP = {"$gt": operator.gt, "$gte": operator.ge, "$lt": operator.lt, "$lte": operator.le}


def _cmp(vals: list, fn, arg: Any) -> bool:
    for c in _flat(vals):
        if isinstance(c, bool) != isinstance(arg, bool):
            continue
        try:
            if fn(c, arg):
                return True
        except TypeError:  # mismatched types never match
            pass
    return False


def _match_ops(vals: list, ops: dict) -> bool:
    for op, arg in ops.items():
        if op == "$options":
            if "$regex" not in ops:
                raise NotImplementedError("$options without $regex")
        elif op == "$in":
            ok = any(_eq(vals, a) for a in arg)
        elif op == "$nin":
            ok = not any(_eq(vals, a) for a in arg)
        elif op == "$ne":
            ok = not _eq(vals, arg)
        elif op == "$exists":
            ok = bool(vals) == bool(arg)
        elif op in _CMP:
            ok = _cmp(vals, _CMP[op], arg)
        elif op == "$regex":
            opts = ops.get("$options", "")
            if opts not in ("", "i"):
                raise NotImplementedError(f"$options {opts!r}")
            rx = re.compile(arg, re.I if opts else 0)
            ok = any(isinstance(c, str) and rx.search(c) for c in _flat(vals))
        else:
            raise NotImplementedError(f"Unsupported query operator: {op}")
        if op != "$options" and not ok:
            return False
    return True


def matches(doc: dict, flt: dict) -> bool:
    for key, cond in flt.items():
        if key.startswith("$"):
            raise NotImplementedError(f"Unsupported query operator: {key}")
        vals = list(_values(doc, key.split(".")))
        cond = _norm(cond)
        if isinstance(cond, dict) and any(k.startswith("$") for k in cond):
            if not _match_ops(vals, cond):
                return False
        elif not _eq(vals, cond):
            return False
    return True


# --- update engine ---------------------------------------------------------

def _resolve_path(doc: dict, key: str, flt: dict) -> list:
    """Split a dotted key; turn a positional `$` into the index of the first array
    element that satisfies the filter's conditions on that array."""
    parts = key.split(".")
    if "$" not in parts:
        return parts
    i = parts.index("$")
    prefix, rest = parts[:i], parts[i + 1:]
    head = ".".join(prefix) + "."
    conds = {k[len(head):]: v for k, v in flt.items() if k.startswith(head)}
    arr = next(_values(doc, prefix), None)
    if conds and isinstance(arr, list):
        for idx, el in enumerate(arr):
            if isinstance(el, dict) and matches(el, conds):
                return prefix + [idx] + rest
    raise ValueError(f"No array element matches the positional operator in {key!r}")


def _walk(node: Any, parts: list, create: bool):
    """Return the container holding parts[-1], or None if absent and not creating."""
    for p in parts[:-1]:
        if isinstance(node, list):
            node = node[int(p)]
        elif p in node:
            node = node[p]
        elif create:
            node = node.setdefault(p, {})
        else:
            return None
    return node


def _set(doc: dict, parts: list, value: Any) -> None:
    node, key = _walk(doc, parts, True), parts[-1]
    node[int(key) if isinstance(node, list) else key] = copy.deepcopy(value)


def apply_update(doc: dict, update: dict, flt: dict, *, insert: bool) -> dict:
    out = copy.deepcopy(doc)
    for op, fields in update.items():
        if op not in ("$set", "$unset", "$inc", "$setOnInsert"):
            raise NotImplementedError(f"Unsupported update operator: {op}")
        if op == "$setOnInsert" and not insert:
            continue
        for key, value in fields.items():
            parts = _resolve_path(doc, key, flt)  # index fixed by the original doc, as in Mongo
            if op in ("$set", "$setOnInsert"):
                _set(out, parts, value)
            elif op == "$unset":
                parent = _walk(out, parts, False)
                if isinstance(parent, dict):
                    parent.pop(parts[-1], None)
            else:  # $inc
                parent = _walk(out, parts, True)
                parent[parts[-1]] = (parent.get(parts[-1]) or 0) + value
    return out


def upsert_seed(flt: dict) -> dict:
    """Plain top-level equality fields of a filter: what an upsert inserts."""
    return {
        k: copy.deepcopy(v) for k, v in flt.items()
        if not k.startswith("$") and "." not in k
        and not (isinstance(v, dict) and any(str(s).startswith("$") for s in v))
    }


# --- sort / projection -----------------------------------------------------

def normalize_sort(key_or_list, direction=None) -> list[tuple[str, int]]:
    if isinstance(key_or_list, str):
        return [(key_or_list, direction if direction is not None else 1)]
    return [(k, d) for k, d in key_or_list]


def _sort_key(v: Any) -> tuple:
    if v is None:
        return (0, 0)
    for rank, t in enumerate(((int, float), str, datetime, ObjectId), 1):
        if isinstance(v, t):
            return (rank, v)
    return (5, repr(v))


def sort_docs(docs: list[dict], spec: list[tuple[str, int]]) -> list[dict]:
    for key, direction in reversed(spec):
        parts = key.split(".")
        docs = sorted(docs, key=lambda d: _sort_key(next(_values(d, parts), None)), reverse=direction < 0)
    return list(docs)


def project(doc: dict, projection: dict | None) -> dict:
    if not projection:
        return doc
    fields = {k: v for k, v in projection.items() if k != "_id"}
    keep_id = bool(projection.get("_id", 1))
    if fields and not any(fields.values()) and not any("." in k for k in fields):  # exclusion
        drop = set(fields) | (set() if keep_id else {"_id"})
        return {k: v for k, v in doc.items() if k not in drop}
    include = []
    for k, v in fields.items():
        if not v or "." in k:
            raise NotImplementedError(f"Unsupported projection: {k!r}: {v!r}")
        include.append(k)
    if not include:  # only _id given: {"_id": 1} -> just _id, {"_id": 0} -> everything else
        return {"_id": doc["_id"]} if keep_id and "_id" in doc else {k: v for k, v in doc.items() if k != "_id"}
    out = {"_id": doc["_id"]} if keep_id and "_id" in doc else {}
    out.update({k: doc[k] for k in include if k in doc})
    return out
