import json
from collections import defaultdict
from pathlib import Path

rows = [json.loads(l) for l in (Path(__file__).parent / "metrics.jsonl").read_text(encoding="utf-8").splitlines() if l]
groups = defaultdict(list)
for r in rows:
    groups[(r["kind"], "noise sim ON" if r["sim_noise"] else "quiet")].append(r)
print(f"{'metric':<12}{'condition':<14}{'n':>4}{'median':>9}{'p95':>8}{'ambient dBFS':>14}")
for (kind, cond), g in sorted(groups.items()):
    ms = sorted(r["ms"] for r in g)
    db = [r["noise_dbfs"] for r in g]
    print(f"{kind:<12}{cond:<14}{len(ms):>4}{ms[len(ms) // 2]:>9}{ms[min(len(ms) - 1, int(len(ms) * .95))]:>8}{sum(db) / len(db):>14.0f}")
