"""
Result archiving.

Layout:
    results/
      index.jsonl                      one summary line per run (fast listing)
      runs/<run_id>/result.json        full record: metadata, config, samples, analysis
      runs/<run_id>/*.png              plots (when visualization is enabled)
      comparisons/<id>/comparison.json cross-ammeter comparisons

run_id = <UTC timestamp>_<ammeter>_<8 hex chars>, unique and sortable by time.
Writes go to a temp file and are renamed, so a crash never leaves a half
written result.json.
"""
import json
import os
import platform
import sys
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

SCHEMA_VERSION = 1


def new_run_id(label: str) -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    return f"{stamp}_{label}_{uuid.uuid4().hex[:8]}"


def environment_metadata() -> Dict[str, str]:
    return {
        "python": sys.version.split()[0],
        "platform": platform.platform(),
    }


def _atomic_write_json(path: Path, data: Any) -> None:
    tmp = path.with_suffix(path.suffix + ".tmp")
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(data, f, indent=2, default=str)
    os.replace(tmp, path)


# One lock for all stores in this process: concurrent appends to index.jsonl
# (for example three ammeters tested from three threads) otherwise lose lines.
_INDEX_LOCK = threading.Lock()


class ResultStore:
    def __init__(self, root: str = "results"):
        self.root = Path(root)
        self.runs_dir = self.root / "runs"
        self.comparisons_dir = self.root / "comparisons"
        self.index_path = self.root / "index.jsonl"

    def run_dir(self, run_id: str) -> Path:
        return self.runs_dir / run_id

    # ------------------------------------------------------------------ write
    def save_run(self, record: Dict[str, Any]) -> Path:
        run_id = record["run_id"]
        directory = self.run_dir(run_id)
        directory.mkdir(parents=True, exist_ok=True)
        record = {"schema_version": SCHEMA_VERSION, **record}
        _atomic_write_json(directory / "result.json", record)

        m = record.get("analysis", {}).get("measurement", {})
        summary = {
            "run_id": run_id,
            "ammeter": record.get("ammeter"),
            "started_at": record.get("started_at"),
            "samples": m.get("count", 0),
            "mean_a": m.get("mean"),
            "std_dev_a": m.get("std_dev"),
            "success_rate": record.get("analysis", {}).get("reliability", {}).get("success_rate"),
            "tags": record.get("tags", []),
        }
        self.root.mkdir(parents=True, exist_ok=True)
        with _INDEX_LOCK, open(self.index_path, "a", encoding="utf-8") as f:
            f.write(json.dumps(summary, default=str) + "\n")
        return directory

    def save_comparison(self, comparison: Dict[str, Any]) -> Path:
        cid = comparison["comparison_id"]
        directory = self.comparisons_dir / cid
        directory.mkdir(parents=True, exist_ok=True)
        _atomic_write_json(directory / "comparison.json", comparison)
        return directory

    # ------------------------------------------------------------------- read
    def list_runs(self, ammeter: Optional[str] = None, tag: Optional[str] = None,
                  limit: Optional[int] = None) -> List[Dict[str, Any]]:
        """Newest first. Skips corrupt index lines instead of failing."""
        if not self.index_path.exists():
            return []
        runs = []
        with open(self.index_path, "r", encoding="utf-8") as f:
            for line in f:
                try:
                    entry = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if ammeter and entry.get("ammeter") != ammeter:
                    continue
                if tag and tag not in entry.get("tags", []):
                    continue
                runs.append(entry)
        runs.sort(key=lambda r: r["run_id"], reverse=True)
        return runs[:limit] if limit else runs

    def load_run(self, run_id: str) -> Dict[str, Any]:
        path = self.run_dir(run_id) / "result.json"
        if not path.exists():
            matches = [p for p in self.runs_dir.glob(f"*{run_id}*") if p.is_dir()] if self.runs_dir.exists() else []
            if len(matches) == 1:  # allow a unique prefix/suffix such as the 8-char hex
                path = matches[0] / "result.json"
            else:
                raise FileNotFoundError(f"No unique run matching '{run_id}' in {self.runs_dir}")
        with open(path, "r", encoding="utf-8") as f:
            return json.load(f)

    def compare_runs(self, run_ids: List[str]) -> List[Dict[str, Any]]:
        """Side-by-side key metrics of historical runs."""
        rows = []
        for rid in run_ids:
            rec = self.load_run(rid)
            m = rec["analysis"]["measurement"]
            rows.append({
                "run_id": rec["run_id"],
                "ammeter": rec["ammeter"],
                "started_at": rec["started_at"],
                "count": m.get("count"),
                "mean_a": m.get("mean"),
                "median_a": m.get("median"),
                "std_dev_a": m.get("std_dev"),
                "min_a": m.get("min"),
                "max_a": m.get("max"),
                "success_rate": rec["analysis"]["reliability"]["success_rate"],
            })
        return rows
