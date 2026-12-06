import re
import time

from store import PENDING_STATUS

READ_TOOLS = {"search_enterprise_knowledge", "query_erp_inventory_and_assets"}
SHIFT_HANDOVER_TARGET = "Shift-B"


def schema(required=None, optional=None):
    required, optional = required or {}, optional or {}
    body = {
        "type": "OBJECT",
        "properties": {name: {"type": kind} for name, kind in {**required, **optional}.items()},
    }
    if required:
        body["required"] = list(required)
    return body


def declarations(non_blocking=False):
    behavior = {"behavior": "NON_BLOCKING"} if non_blocking else {}
    return [
        {"name": "search_enterprise_knowledge", **behavior,
         "description": "Search SOPs, past tickets, advisories and shift logs. Query must be English keywords.",
         "parameters": schema({"query": "STRING"})},
        {"name": "query_erp_inventory_and_assets", **behavior,
         "description": "Live spare-part stock per bay for a SKU, or the state of an equipment asset.",
         "parameters": schema(optional={"sku": "STRING", "asset": "STRING"})},
        {"name": "execute_cmms_erp_action",
         "description": "Create a CMMS work order and reserve an ERP spare part. Call first WITHOUT pending_id to stage it "
                        "and get the read-back text; call again WITH pending_id only after the user clearly confirmed.",
         "parameters": schema(
             optional={"asset": "STRING", "priority": "STRING", "sku": "STRING", "qty": "INTEGER", "bay": "STRING",
                       "pending_id": "STRING"})},
        {"name": "capture_tribal_knowledge_draft",
         "description": "Save a spoken field fix as a draft awaiting supervisor approval.",
         "parameters": schema({"asset": "STRING", "fault": "STRING", "fix": "STRING", "summary_en": "STRING",
                               "note_local": "STRING"})},
    ]


def normalize_sku(value):
    return "SKU-" + re.sub(r"\D", "", value)


class Toolbox:
    def __init__(self, store, retriever, role):
        self.store = store
        self.retriever = retriever
        self.role = role
        self.calls = {
            "search_enterprise_knowledge": self.search_enterprise_knowledge,
            "query_erp_inventory_and_assets": self.query_erp_inventory_and_assets,
            "execute_cmms_erp_action": self.execute_cmms_erp_action,
            "capture_tribal_knowledge_draft": self.capture_tribal_knowledge_draft,
        }

    def run(self, name, args):
        try:
            return self.calls[name](**args)
        except Exception as error:
            return {"error": f"{type(error).__name__}: {error}"}

    def search_enterprise_knowledge(self, query):
        started = time.perf_counter()
        result = self.retriever.search(query, self.role)
        result["retrieval_ms"] = round((time.perf_counter() - started) * 1000)
        if not result["hits"]:
            result["note"] = "nothing relevant found for this role"
        return result

    def query_erp_inventory_and_assets(self, sku="", asset=""):
        if sku:
            key = normalize_sku(sku)
            stock = self.store.stock(key)
            return {"sku": key, "stock": stock} if stock else {"error": f"unknown SKU {sku}"}
        if asset:
            record = self.store.asset(asset)
            return {"asset": record} if record else {"error": f"unknown asset {asset}"}
        return {"error": "provide a sku or an asset"}

    def execute_cmms_erp_action(self, asset="", priority="", sku="", qty=1, bay="", pending_id=""):
        if pending_id:
            return self.confirm(pending_id)
        return self.stage(asset, priority, sku, int(qty), bay)

    def stage(self, asset, priority, sku, qty, bay):
        key = normalize_sku(sku)
        stock = self.store.stock(key) or {}
        bay_key = next((name for name in stock if name.lower() == bay.lower()), None)
        available = stock.get(bay_key, 0)
        if not (asset and priority) or bay_key is None or qty < 1 or available < qty:
            return {"error": f"cannot reserve {qty} x {key} from {bay} for {asset}: only {available} available"}
        order = {"asset": asset, "priority": priority, "sku": key, "qty": qty, "bay": bay_key}
        pending_id = self.store.stage(order)
        return {
            "pending_id": pending_id,
            "read_back": f"{priority} work order for {asset}, reserve {qty} x {key} from {bay_key}",
            "next": "Read this back and wait for an explicit yes, then call again with pending_id.",
        }

    def confirm(self, pending_id):
        order = self.store.take_pending(pending_id)
        if order is None:
            return {"error": "no such pending action (already executed or never staged)"}
        return self.store.execute_order(order) or {"error": "stock changed, nothing executed"}

    def capture_tribal_knowledge_draft(self, asset, fault, fix, summary_en, note_local):
        draft_id = self.store.add_draft(
            {"asset": asset, "fault": fault, "fix": fix, "summary_en": summary_en, "note_local": note_local})
        return {"draft_id": draft_id, "status": PENDING_STATUS}

    def approve_draft(self, draft_id):
        if self.role != "supervisor":
            return {"error": "supervisor role required to approve drafts"}
        if not self.store.approve_draft(draft_id):
            return {"error": "no such pending draft"}
        return {"ok": True}

    def handover_cards(self, drafts):
        return [
            {"id": d["id"], "to": SHIFT_HANDOVER_TARGET, "asset": d["asset"], "fault": d["fault"],
             "summary_en": d["summary_en"], "note_local": d["note_local"], "status": d["status"],
             "work_order": self.store.latest_work_order(d["asset"])}
            for d in drafts]

    def snapshot(self):
        state = self.store.snapshot()
        state["handover_cards"] = self.handover_cards(state["drafts"])
        state["role"] = self.role
        return state
