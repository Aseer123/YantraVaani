import sqlite3
import tempfile
from pathlib import Path

import seed
from store import PENDING_STATUS, Store


def fresh_store():
    return Store(Path(tempfile.mkdtemp()) / "plant.db")


def test_seed_is_idempotent():
    store = fresh_store()
    store.seed()
    store.seed()
    count = store.db.execute("select count(*) from documents").fetchone()[0]
    assert count == len(seed.DOCUMENTS)
    assert store.stock("SKU-209") == {"Bay C": 3}
    assert store.stock("SKU-204") == {"Bay A": 0}
    assert store.asset("press-4b")["state"] == "HALTED - ERR-402"


def test_seed_does_not_overwrite_state():
    path = Path(tempfile.mkdtemp()) / "plant.db"
    first = Store(path)
    first.execute_order({"asset": "Press-4B", "priority": "P1", "sku": "SKU-209", "qty": 1, "bay": "Bay C"})
    second = Store(path)
    assert second.stock("SKU-209") == {"Bay C": 2}


def test_documents_are_filtered_by_role_before_ranking():
    store = fresh_store()
    technician_ids = {d["id"] for d in store.documents("technician")}
    supervisor_ids = {d["id"] for d in store.documents("supervisor")}
    assert "Cost-Report-2026-Q3" not in technician_ids
    assert "Cost-Report-2026-Q3" in supervisor_ids
    assert technician_ids < supervisor_ids


def test_order_executes_atomically_and_cannot_overdraw():
    store = fresh_store()
    order = {"asset": "Press-4B", "priority": "P1", "sku": "SKU-209", "qty": 2, "bay": "Bay C"}
    first = store.execute_order(order)
    assert first == {"work_order": "WO-2026-109", "status": "OPEN", "remaining": 1}
    assert store.execute_order(order) is None
    assert store.stock("SKU-209") == {"Bay C": 1}
    assert len(store.snapshot()["work_orders"]) == 1
    assert store.latest_work_order("press-4b") == "WO-2026-109"


def test_pending_order_can_be_taken_only_once():
    store = fresh_store()
    pending_id = store.stage({"sku": "SKU-209"})
    assert store.take_pending(pending_id) == {"sku": "SKU-209"}
    assert store.take_pending(pending_id) is None


def test_audit_log_is_append_only():
    store = fresh_store()
    store.log("probe", {"k": 1})
    for statement in ("update audit set action = 'x'", "delete from audit"):
        try:
            store.db.execute(statement)
        except sqlite3.DatabaseError as error:
            assert "append-only" in str(error)
        else:
            raise AssertionError(statement)
    assert store.snapshot()["audit"][-1]["action"] == "probe"


def test_drafts_stay_out_of_search_until_approved():
    store = fresh_store()
    draft_id = store.add_draft({"asset": "Press-4B", "fault": "ERR-402", "fix": "silicone grease",
                                "summary_en": "Grease stabilised pressure", "note_local": "telugu note"})
    assert draft_id == "KB-DRAFT-042"
    assert store.snapshot()["drafts"][0]["status"] == PENDING_STATUS
    assert draft_id not in {d["id"] for d in store.documents("technician")}
    assert store.approve_draft(draft_id)
    assert not store.approve_draft(draft_id)
    assert draft_id in {d["id"] for d in store.documents("technician")}


def test_reset_restores_the_demo_state():
    store = fresh_store()
    store.execute_order({"asset": "Press-4B", "priority": "P1", "sku": "SKU-209", "qty": 3, "bay": "Bay C"})
    store.add_draft({"asset": "a", "fault": "f", "fix": "x", "summary_en": "s", "note_local": "n"})
    store.reset()
    snapshot = store.snapshot()
    assert snapshot["stock"]["SKU-209"] == {"Bay C": 3}
    assert snapshot["work_orders"] == [] and snapshot["drafts"] == [] and snapshot["audit"] == []


if __name__ == "__main__":
    for name, test in sorted(globals().items()):
        if name.startswith("test_"):
            test()
    print("store OK")
