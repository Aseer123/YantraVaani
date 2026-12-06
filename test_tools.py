import tempfile
from pathlib import Path

import retrieval
from retrieval import Retriever
from store import PENDING_STATUS, Store
from tools import Toolbox, declarations


class ConceptEmbedder:
    def __init__(self):
        self.calls = []

    def embed(self, texts, task):
        self.calls.append((task, len(texts)))
        return [[1.0, 0.0] if "seepage" in t.lower() or "leak" in t.lower() else [0.0, 1.0] for t in texts]


class BrokenEmbedder:
    calls = 0

    def embed(self, texts, task):
        BrokenEmbedder.calls += 1
        raise RuntimeError("embedding service down")


def toolbox(role="technician", embedder=None):
    store = Store(Path(tempfile.mkdtemp()) / "plant.db")
    return Toolbox(store, Retriever(store, embedder), role)


def hit_ids(result):
    return {hit["id"] for hit in result["hits"]}


def test_exact_codes_retrieve_across_sources():
    result = toolbox().run("search_enterprise_knowledge", {"query": "Press 4B ERR-402 pressure drop"})
    assert {"SOP-M14", "Ticket #418"} <= hit_ids(result)
    assert result["mode"] == "lexical" and isinstance(result["retrieval_ms"], int)
    assert "Advisory-2026-09" in hit_ids(toolbox().run("search_enterprise_knowledge", {"query": "SKU-209 alternate"}))
    assert toolbox().run("search_enterprise_knowledge", {"query": "quarterly canteen menu"})["hits"] == []


def test_acl_filters_before_ranking():
    query = {"query": "Press-4B downtime cost per hour"}
    assert "Cost-Report-2026-Q3" not in hit_ids(toolbox("technician").run("search_enterprise_knowledge", query))
    assert "Cost-Report-2026-Q3" in hit_ids(toolbox("supervisor").run("search_enterprise_knowledge", query))


def test_semantic_signal_finds_documents_with_no_shared_words():
    embedder = ConceptEmbedder()
    result = toolbox(embedder=embedder).run("search_enterprise_knowledge", {"query": "oil leak"})
    assert result["mode"] == "hybrid"
    assert hit_ids(result) == {"Shift-A Log 06:15"}


def test_documents_are_embedded_once():
    embedder = ConceptEmbedder()
    tools = toolbox(embedder=embedder)
    tools.run("search_enterprise_knowledge", {"query": "oil leak"})
    tools.run("search_enterprise_knowledge", {"query": "oil leak"})
    assert [task for task, _ in embedder.calls].count("RETRIEVAL_DOCUMENT") == 1


def test_embedding_outage_falls_back_to_lexical_without_hammering_the_service():
    tools = toolbox(embedder=BrokenEmbedder())
    for _ in range(3):
        result = tools.run("search_enterprise_knowledge", {"query": "Press 4B ERR-402"})
        assert result["mode"] == "lexical" and "SOP-M14" in hit_ids(result)
    assert BrokenEmbedder.calls == 1


def test_inventory_and_asset_lookup():
    tools = toolbox()
    assert tools.run("query_erp_inventory_and_assets", {"sku": "sku 209"})["stock"] == {"Bay C": 3}
    assert tools.run("query_erp_inventory_and_assets", {"sku": "SKU-204"})["stock"] == {"Bay A": 0}
    assert tools.run("query_erp_inventory_and_assets", {"asset": "press-4b"})["asset"]["state"] == "HALTED - ERR-402"
    assert "error" in tools.run("query_erp_inventory_and_assets", {"sku": "SKU-999"})
    assert "error" in tools.run("query_erp_inventory_and_assets", {})


def test_write_is_gated_by_staging_and_confirmation():
    tools = toolbox()
    order = {"asset": "Press-4B", "priority": "P1", "sku": "SKU-209", "qty": 1, "bay": "bay c"}
    assert "error" in tools.run("execute_cmms_erp_action", {**order, "sku": "SKU-204", "bay": "Bay A"})
    staged = tools.run("execute_cmms_erp_action", order)
    assert "Press-4B" in staged["read_back"] and "SKU-209" in staged["read_back"]
    assert tools.store.stock("SKU-209") == {"Bay C": 3} and tools.snapshot()["work_orders"] == []
    done = tools.run("execute_cmms_erp_action", {"pending_id": staged["pending_id"]})
    assert done == {"work_order": "WO-2026-109", "status": "OPEN", "remaining": 2}
    assert "error" in tools.run("execute_cmms_erp_action", {"pending_id": staged["pending_id"]})
    assert len(tools.snapshot()["work_orders"]) == 1
    assert "error" in tools.run("execute_cmms_erp_action", {"pending_id": "PEND-nope"})


def test_bad_tool_calls_return_errors_instead_of_raising():
    tools = toolbox()
    assert "error" in tools.run("nope", {})
    assert "error" in tools.run("search_enterprise_knowledge", {"wrong": 1})


def test_drafts_require_supervisor_approval_and_become_searchable():
    technician, supervisor = toolbox("technician"), toolbox("supervisor")
    supervisor.store = technician.store
    supervisor.retriever = technician.retriever
    draft = technician.run("capture_tribal_knowledge_draft", {
        "asset": "Press-4B", "fault": "ERR-402", "fix": "silicone grease on SKU-209 seal",
        "summary_en": "Grease stabilised pressure", "note_local": "telugu note"})
    assert draft == {"draft_id": "KB-DRAFT-042", "status": PENDING_STATUS}
    query = {"query": "Press-4B silicone grease seal"}
    assert "KB-DRAFT-042" not in hit_ids(technician.run("search_enterprise_knowledge", query))
    assert "error" in technician.approve_draft("KB-DRAFT-042")
    assert supervisor.approve_draft("KB-DRAFT-042") == {"ok": True}
    assert "KB-DRAFT-042" in hit_ids(technician.run("search_enterprise_knowledge", query))


def test_handover_card_links_the_latest_work_order():
    tools = toolbox()
    staged = tools.run("execute_cmms_erp_action", {"asset": "Press-4B", "priority": "P1", "sku": "SKU-209", "qty": 1, "bay": "Bay C"})
    tools.run("execute_cmms_erp_action", {"pending_id": staged["pending_id"]})
    tools.run("capture_tribal_knowledge_draft", {"asset": "Press-4B", "fault": "ERR-402", "fix": "grease",
                                                  "summary_en": "s", "note_local": "n"})
    card = tools.snapshot()["handover_cards"][0]
    assert card["to"] == "Shift-B" and card["work_order"] == "WO-2026-109" and card["status"] == PENDING_STATUS


def test_declarations_mark_only_reads_non_blocking():
    marked = {d["name"] for d in declarations(non_blocking=True) if d.get("behavior") == "NON_BLOCKING"}
    assert marked == {"search_enterprise_knowledge", "query_erp_inventory_and_assets"}
    assert not any("behavior" in d for d in declarations())


if __name__ == "__main__":
    for name, test in sorted(globals().items()):
        if name.startswith("test_"):
            test()
    print("tools OK")
