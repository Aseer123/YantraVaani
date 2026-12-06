const $ = (id) => document.getElementById(id);
const MAX_PROOF_GROUPS = 6;
const VERIFIED = "Verified";

export function h(tag, attrs = {}, ...children) {
  const node = document.createElement(tag);
  for (const [key, value] of Object.entries(attrs)) {
    if (key === "class") node.className = value;
    else if (key === "dataset") Object.assign(node.dataset, value);
    else node.setAttribute(key, value);
  }
  node.append(...children.flat().filter((child) => child !== null && child !== undefined && child !== false));
  return node;
}

const pill = (text, ok) => h("span", { class: ok ? "pill ok" : "pill" }, text);
const empty = (text) => h("div", { class: "empty" }, text);

export class Transcript {
  constructor(container) {
    this.container = container;
    this.current = null;
  }

  say(role, text) {
    if (this.current?.role !== role) {
      const bubble = h("div", { class: `msg ${role}` });
      this.container.append(bubble);
      this.current = { role, bubble };
    }
    this.current.bubble.textContent += text;
    this.container.scrollTop = this.container.scrollHeight;
  }

  endTurn() {
    this.current = null;
  }
}

export class ProofCards {
  constructor(container) {
    this.container = container;
    this.container.replaceChildren(h("div", { class: "empty placeholder" }, "Ask about a fault, e.g. “Press-4B pe ERR-402 aa raha hai”."));
  }

  showSearch({ args, result }) {
    const hits = result.hits || [];
    this.add(h("div", {},
      h("div", { class: "empty mono" }, `search (${result.mode}): ${args.query}`),
      ...(hits.length ? hits.map((hit) => this.card(`[${hit.id}]`, hit.source, hit.text)) : [empty("no sources found for this role")])));
  }

  showInventory({ result }) {
    if (result.error) return;
    const text = result.stock
      ? Object.entries(result.stock).map(([bay, qty]) => `${bay}: ${qty}`).join(", ")
      : `${result.asset.name}: ${result.asset.state}`;
    this.add(this.card("[ERP]", result.sku || result.asset.id, text));
  }

  add(group) {
    this.container.querySelectorAll(".placeholder").forEach((node) => node.remove());
    this.container.prepend(group);
    while (this.container.children.length > MAX_PROOF_GROUPS) this.container.lastChild.remove();
  }

  card(id, source, text) {
    return h("div", { class: "cite" }, h("b", {}, id), ` · ${source}`, h("br"), text);
  }
}

export function renderGate({ result }) {
  const gate = $("gate");
  if (result.read_back) {
    gate.className = "gate waiting";
    gate.replaceChildren(h("b", {}, "Awaiting your spoken confirmation"), h("div", {}, result.read_back),
      h("div", { class: "empty" }, "Say “Haan, confirm karo” to execute."));
  } else if (result.work_order) {
    gate.className = "gate done";
    gate.replaceChildren(h("b", {}, `Executed: ${result.work_order}`), h("div", {}, `${result.remaining} units left in that bay.`));
  } else if (result.error) {
    gate.className = "gate failed";
    gate.replaceChildren(h("b", {}, "Not executed"), h("div", {}, result.error));
  }
}

function renderStock(stock, assets) {
  const rows = Object.entries(stock).flatMap(([sku, bays]) =>
    Object.entries(bays).map(([bay, qty]) => h("tr", {}, h("td", {}, sku), h("td", {}, bay), h("td", {}, String(qty)))));
  $("stock").replaceChildren(h("tr", {}, h("th", {}, "SKU"), h("th", {}, "Bay"), h("th", {}, "Units")), ...rows);
  $("assets").replaceChildren(...assets.map((a) => h("div", {}, h("b", {}, a.id), ` · ${a.state}`)));
}

function renderWorkOrders(orders) {
  $("workorders").replaceChildren(...(orders.length ? orders.map((o) =>
    h("div", {}, h("b", {}, o.id), " ", pill(`${o.status} · ${o.priority}`, true),
      ` ${o.asset} · ${o.qty}× ${o.sku} (${o.bay})`)) : [empty("none yet")]));
}

function handoverText(card) {
  return [
    `Shift handover → ${card.to}`,
    `${card.asset} ${card.fault}${card.work_order ? ` (${card.work_order})` : ""}`,
    card.summary_en,
    card.note_local,
    `Status: ${card.status}`,
  ].join("\n");
}

function renderDrafts(cards) {
  $("drafts").replaceChildren(...(cards.length ? cards.map((card) =>
    h("div", { class: "handover" },
      h("div", {}, h("b", {}, card.id), " ", pill(card.status, card.status === VERIFIED), ` → ${card.to}`),
      h("div", {}, `${card.asset} ${card.fault}${card.work_order ? ` · ${card.work_order}` : ""}`),
      h("div", {}, card.summary_en),
      h("i", {}, card.note_local),
      h("div", { class: "actions" },
        card.status === VERIFIED ? null : h("button", { class: "small", dataset: { approve: card.id } }, "Approve"),
        h("button", { class: "small secondary", dataset: { copy: handoverText(card) } }, "Copy card"))),
  ) : [empty("none yet")]));
}

function renderAudit(entries) {
  $("audit").replaceChildren(...(entries.length ? entries.map((e) => {
    const { time, action, ...detail } = e;
    return h("div", { class: "mono" }, `${time}  ${action}  ${JSON.stringify(detail)}`);
  }) : [empty("empty")]));
}

export function renderState(state) {
  renderStock(state.stock, state.assets);
  renderWorkOrders(state.work_orders);
  renderDrafts(state.handover_cards);
  renderAudit(state.audit);
}

export function setMetric(kind, { last, median, count }) {
  $(kind).textContent = `${last} ms`;
  $(`${kind}_median`).textContent = `median ${median} ms (n=${count})`;
}

export function setStatus(text) {
  $("status").textContent = text;
}

export function setSnr(ambientDbfs, snrDb, noiseSim) {
  $("ambient").textContent = `ambient ${ambientDbfs} dBFS${noiseSim ? " · noise sim on" : ""}`;
  $("snr").textContent = snrDb === null ? "SNR –" : `SNR ${snrDb} dB`;
}

export function setCost(rupees) {
  $("cost").textContent = `₹${rupees.toFixed(2)}`;
}
