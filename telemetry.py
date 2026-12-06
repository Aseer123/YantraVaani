import json
import time
from pathlib import Path

METRICS = Path(__file__).parent / "metrics.jsonl"
FIELDS = ("kind", "ms", "noise_dbfs", "sim_noise")


def valid(message):
    return bool(message.get("kind")) and isinstance(message.get("ms"), (int, float))


def record(model, **fields):
    row = {"time": time.strftime("%Y-%m-%dT%H:%M:%S"), "model": model, **{key: fields.get(key) for key in FIELDS}}
    with METRICS.open("a", encoding="utf-8") as file:
        file.write(json.dumps(row) + "\n")
