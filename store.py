import json
import secrets
import sqlite3
import time
from pathlib import Path

import seed

DB_PATH = Path(__file__).parent / "plant.db"

TABLES = ("documents", "stock", "assets", "work_orders", "drafts", "pending", "audit")

SCHEMA = """
create table if not exists documents (
    id text primary key, source text, text text, acl text, status text, embedding text);
create table if not exists stock (
    sku text, bay text, qty integer check (qty >= 0), primary key (sku, bay));
create table if not exists assets (id text primary key, name text, state text);
create table if not exists work_orders (
    id text primary key, asset text, priority text, sku text, qty integer, bay text, status text);
create table if not exists drafts (
    id text primary key, asset text, fault text, fix text, summary_en text, note_local text, status text);
create table if not exists pending (id text primary key, payload text);
create table if not exists audit (
    seq integer primary key autoincrement, time text, action text, detail text);
create trigger if not exists audit_no_update before update on audit
begin select raise(abort, 'audit log is append-only'); end;
create trigger if not exists audit_no_delete before delete on audit
begin select raise(abort, 'audit log is append-only'); end;
"""

PENDING_STATUS = "Pending Supervisor Verification"
VERIFIED_STATUS = "Verified"


class Store:
    def __init__(self, path=DB_PATH):
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.db.row_factory = sqlite3.Row
        self.db.executescript(SCHEMA)
        self.seed()

    def seed(self):
        with self.db:
            self.db.executemany(
                "insert or ignore into documents (id, source, text, acl, status) values (?, ?, ?, ?, 'verified')",
                [(i, s, t, json.dumps(acl)) for i, s, t, acl in seed.DOCUMENTS])
            self.db.executemany("insert or ignore into stock values (?, ?, ?)", seed.STOCK)
            self.db.executemany("insert or ignore into assets values (?, ?, ?)", seed.ASSETS)

    def reset(self):
        with self.db:
            for table in TABLES:
                self.db.execute(f"drop table if exists {table}")
        self.db.executescript(SCHEMA)
        self.seed()

    def documents(self, role):
        rows = self.db.execute(
            "select id, source, text, acl, embedding from documents where status = 'verified'").fetchall()
        return [
            {"id": r["id"], "source": r["source"], "text": r["text"],
             "embedding": json.loads(r["embedding"]) if r["embedding"] else None}
            for r in rows if role in json.loads(r["acl"])]

    def documents_without_embedding(self):
        rows = self.db.execute("select id, id || '. ' || text as text from documents where embedding is null").fetchall()
        return [(r["id"], r["text"]) for r in rows]

    def save_embeddings(self, vectors):
        with self.db:
            self.db.executemany("update documents set embedding = ? where id = ?",
                                [(json.dumps(v), doc_id) for doc_id, v in vectors])

    def stock(self, sku):
        rows = self.db.execute("select bay, qty from stock where sku = ?", (sku,)).fetchall()
        return {r["bay"]: r["qty"] for r in rows} or None

    def asset(self, asset_id):
        row = self.db.execute("select id, name, state from assets where lower(id) = lower(?)", (asset_id,)).fetchone()
        return dict(row) if row else None

    def stage(self, order):
        pending_id = f"PEND-{secrets.token_hex(3)}"
        with self.db:
            self.db.execute("insert into pending values (?, ?)", (pending_id, json.dumps(order)))
        return pending_id

    def take_pending(self, pending_id):
        with self.db:
            row = self.db.execute("select payload from pending where id = ?", (pending_id,)).fetchone()
            if row:
                self.db.execute("delete from pending where id = ?", (pending_id,))
        return json.loads(row["payload"]) if row else None

    def execute_order(self, order):
        with self.db:
            reserved = self.db.execute(
                "update stock set qty = qty - :qty where sku = :sku and bay = :bay and qty >= :qty", order).rowcount
            if not reserved:
                return None
            count = self.db.execute("select count(*) from work_orders").fetchone()[0]
            work_order = f"WO-2026-{seed.FIRST_WORK_ORDER + count}"
            self.db.execute("insert into work_orders values (?, ?, ?, ?, ?, ?, 'OPEN')",
                            (work_order, order["asset"], order["priority"], order["sku"], order["qty"], order["bay"]))
            self._log("work_order+reserve", {"work_order": work_order, **order})
            remaining = self.db.execute("select qty from stock where sku = ? and bay = ?",
                                        (order["sku"], order["bay"])).fetchone()[0]
        return {"work_order": work_order, "status": "OPEN", "remaining": remaining}

    def latest_work_order(self, asset):
        row = self.db.execute(
            "select id from work_orders where lower(asset) = lower(?) order by rowid desc limit 1", (asset,)).fetchone()
        return row["id"] if row else None

    def add_draft(self, draft):
        with self.db:
            count = self.db.execute("select count(*) from drafts").fetchone()[0]
            draft_id = f"KB-DRAFT-{seed.FIRST_DRAFT + count:03d}"
            self.db.execute("insert into drafts values (?, ?, ?, ?, ?, ?, ?)",
                            (draft_id, draft["asset"], draft["fault"], draft["fix"], draft["summary_en"],
                             draft["note_local"], PENDING_STATUS))
            self._log("kb_draft", {"id": draft_id, "asset": draft["asset"]})
        return draft_id

    def approve_draft(self, draft_id):
        with self.db:
            row = self.db.execute("select * from drafts where id = ? and status = ?",
                                  (draft_id, PENDING_STATUS)).fetchone()
            if not row:
                return False
            self.db.execute("update drafts set status = ? where id = ?", (VERIFIED_STATUS, draft_id))
            self.db.execute(
                "insert or ignore into documents (id, source, text, acl, status) values (?, ?, ?, ?, 'verified')",
                (draft_id, "Verified field note",
                 f"{row['asset']} {row['fault']}: {row['fix']}. {row['summary_en']}", json.dumps(seed.EVERYONE)))
            self._log("kb_approved", {"id": draft_id})
        return True

    def log(self, action, detail):
        with self.db:
            self._log(action, detail)

    def _log(self, action, detail):
        self.db.execute("insert into audit (time, action, detail) values (?, ?, ?)",
                        (time.strftime("%H:%M:%S"), action, json.dumps(detail)))

    def snapshot(self):
        stock = {}
        for r in self.db.execute("select sku, bay, qty from stock order by sku, bay"):
            stock.setdefault(r["sku"], {})[r["bay"]] = r["qty"]
        audit = self.db.execute("select time, action, detail from audit order by seq desc limit 12").fetchall()
        return {
            "stock": stock,
            "assets": [dict(r) for r in self.db.execute("select id, name, state from assets")],
            "work_orders": [dict(r) for r in self.db.execute("select * from work_orders order by rowid")],
            "drafts": [dict(r) for r in self.db.execute("select * from drafts order by rowid")],
            "audit": [{"time": r["time"], "action": r["action"], **json.loads(r["detail"])} for r in reversed(audit)],
        }
