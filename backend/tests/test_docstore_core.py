from datetime import datetime, timezone
from bson import ObjectId
import pytest
from app.core.docstore import (encode, decode, matches, apply_update, upsert_seed,
                               normalize_sort, sort_docs, project)

def test_roundtrip_objectid_and_datetime_naive_utc_ms():
    oid = ObjectId()
    aware = datetime(2026, 1, 2, 3, 4, 5, 123456, tzinfo=timezone.utc)
    out = decode(encode({"_id": oid, "at": aware, "n": [{"x": aware}]}))
    assert out["_id"] == oid and isinstance(out["_id"], ObjectId)
    assert out["at"] == datetime(2026, 1, 2, 3, 4, 5, 123000) and out["at"].tzinfo is None
    assert out["n"][0]["x"] == out["at"]

def test_encode_strips_nul():
    assert encode({"t": "a\x00b"}) == {"t": "ab"}

def test_encode_rejects_unknown_type():
    with pytest.raises(TypeError, match="set"):
        encode({"s": {1}})

def test_none_matches_missing_or_null():
    assert matches({}, {"slot": None}) and matches({"slot": None}, {"slot": None})
    assert not matches({"slot": "pending"}, {"slot": None})

def test_scalar_matches_array_member_and_dotted_array_path():
    assert matches({"tags": ["a", "b"]}, {"tags": "a"})
    doc = {"checklist": [{"rule_id": "R1"}, {"rule_id": "R2"}]}
    assert matches(doc, {"checklist.rule_id": "R2"}) and not matches(doc, {"checklist.rule_id": "R9"})

def test_operators():
    d = {"n": 5, "s": "draft", "at": datetime(2026, 1, 1)}
    assert matches(d, {"n": {"$gte": 5, "$lt": 6}}) and not matches(d, {"n": {"$gt": 5}})
    assert matches(d, {"s": {"$in": ["draft", "x"]}}) and matches(d, {"s": {"$nin": ["x"]}})
    assert matches(d, {"s": {"$ne": "x"}}) and matches(d, {"zz": {"$exists": False}})
    assert matches(d, {"s": {"$regex": "^DR", "$options": "i"}})
    assert matches(d, {"at": {"$lte": datetime(2026, 1, 2)}})
    assert not matches(d, {"n": {"$gt": "a"}})  # type mismatch -> no match, no exception

def test_unknown_operator_raises():
    with pytest.raises(NotImplementedError, match=r"\$where"):
        matches({}, {"$where": "1"})
    with pytest.raises(NotImplementedError, match=r"\$push"):
        apply_update({}, {"$push": {"a": 1}}, {}, insert=False)

def test_apply_update_set_unset_inc_dotted():
    out = apply_update({"a": 1, "p": {"x": 1}}, {"$set": {"p.y": 2}, "$unset": {"a": ""}, "$inc": {"v": 1}}, {}, insert=False)
    assert out == {"p": {"x": 1, "y": 2}, "v": 1}

def test_set_on_insert_only_when_inserting():
    upd = {"$set": {"a": 1}, "$setOnInsert": {"created": 1}}
    assert apply_update({}, upd, {}, insert=False) == {"a": 1}
    assert apply_update({}, upd, {}, insert=True) == {"a": 1, "created": 1}

def test_positional_update_targets_matched_element():
    doc = {"steps": [{"key": "a", "status": "w"}, {"key": "b", "status": "w"}]}
    out = apply_update(doc, {"$set": {"steps.$.status": "done"}}, {"steps.key": "b"}, insert=False)
    assert [s["status"] for s in out["steps"]] == ["w", "done"] and doc["steps"][1]["status"] == "w"

def test_upsert_seed_takes_plain_equality_only():
    assert upsert_seed({"key": "k", "n": {"$gte": 1}, "a.b": 1, "slot": None}) == {"key": "k", "slot": None}

def test_sort_missing_first_asc_last_desc_and_multi_key():
    docs = [{"i": 1, "c": 2}, {"i": 2}, {"i": 3, "c": 1}, {"i": 4, "c": 2}]
    assert [d["i"] for d in sort_docs(docs, [("c", 1), ("i", -1)])] == [2, 3, 4, 1]
    assert [d["i"] for d in sort_docs(docs, normalize_sort("c", -1))][-1] == 2

def test_projection_inclusion():
    d = {"_id": 1, "a": 1, "b": 2}
    assert project(d, {"a": 1}) == {"_id": 1, "a": 1}
    assert project(d, {"_id": 1}) == {"_id": 1}
    assert project(d, None) == d

def test_positional_index_fixed_from_original_doc():
    doc = {"steps": [{"status": "idle"}, {"status": "running"}]}
    upd = {"$set": {"steps.$.status": "done", "steps.$.out": 1}}
    out = apply_update(doc, upd, {"steps.status": "running"}, insert=False)
    assert out["steps"] == [{"status": "idle"}, {"status": "done", "out": 1}]

def test_aware_datetimes_in_filters_match_naive_stored_values():
    from datetime import timedelta
    d = {"at": datetime(2026, 1, 1, 12)}
    assert matches(d, {"at": {"$gte": datetime(2026, 1, 1, 11, tzinfo=timezone.utc)}})
    assert not matches(d, {"at": {"$gt": datetime(2026, 1, 1, 12, tzinfo=timezone.utc)}})
    assert matches(d, {"at": datetime(2026, 1, 1, 12, tzinfo=timezone.utc)})
    assert matches(d, {"at": {"$in": [datetime(2026, 1, 1, 12, tzinfo=timezone.utc)]}})
    assert not matches(d, {"at": {"$nin": [datetime(2026, 1, 1, 12, tzinfo=timezone.utc)]}})
    plus3 = timezone(timedelta(hours=3))
    assert matches(d, {"at": datetime(2026, 1, 1, 15, tzinfo=plus3)})
    assert not matches(d, {"at": datetime(2026, 1, 1, 12, tzinfo=plus3)})


def test_numeric_path_indexes_array_in_filter():
    doc = {"result": {"candidates": [{"lead_id": "pending"}, {"name": "b"}]}}
    assert not matches(doc, {"result.candidates.0.lead_id": None})
    assert matches(doc, {"result.candidates.1.lead_id": None})
    assert matches(doc, {"result.candidates.0.lead_id": "pending"})


def test_numeric_path_sets_array_element():
    doc = {"result": {"candidates": [{"name": "a"}, {"name": "b"}]}}
    out = apply_update(doc, {"$set": {"result.candidates.1.lead_id": "L1"}}, {}, insert=False)
    assert out["result"]["candidates"] == [{"name": "a"}, {"name": "b", "lead_id": "L1"}]


def test_exclusion_projection():
    doc = {"_id": 1, "a": 1, "b": 2, "c": 3}
    assert project(doc, {"b": 0, "c": 0}) == {"_id": 1, "a": 1}
    assert project(doc, {"b": 0, "_id": 0}) == {"a": 1, "c": 3}
    with pytest.raises(NotImplementedError):
        project(doc, {"a": 1, "b": 0})
