"""The footprint of AquaLens's own lifecycle agents (Duo flow sessions), per session and per fix.

Green Software Foundation SCI for AI, consumer view: the boundary is inference and orchestration, and
for an agentic workload the functional unit is one workflow execution; here also one science fix,
from the evidence issue to the merge. Each Duo session's checkpoints hold every model reply with its
usage (input, output, cache write and cache read tokens, model). Its runner is the CI job of the
``duo_workflow`` pipeline that hosted it.

- Model calls are counted from the checkpoints; tokens are reported by class. GitLab does not publish
  the model's energy, so it is estimated two ways and the higher is published, as for AquaLens's
  own Gemini calls: per call, Google's median prompt (0.24 Wh, 0.06–1.0 Wh), and per output token,
  EcoLogits for the session's model from its output tokens, with the session's wall time as the
  latency. Agent calls carry far larger contexts than a median prompt, so EcoLogits is usually the
  higher. Both use the same provider grid range. Token counts are kept so anyone can rescale.
- The runner is measured time × the power and embodied rate Eco CI measured on the same runner type,
  on the us-east1 grid.
- Water is the published energy × the data-centre water range the API receipt uses (0.5–1.8 L/kWh).
- 10,000 Monte Carlo draws give the median and 90 % interval. Every range, the EcoLogits one too, is
  drawn once and shared by the sessions of a set, so adding sessions never narrows the interval.

``python -m app.green.agents collect --ledger ../backend/ledgers/*.json`` reads the sessions behind
every agent run in the ledgers from GitLab (glab login, or GITLAB_TOKEN) and writes
``app/green/data/agent_sessions.json``. Serving it needs no network.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from collections.abc import Callable, Iterable
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np

from app.green import coefficients as c

DATA_FILE = Path(__file__).resolve().parent / "data" / "agent_sessions.json"
DRAWS = 10_000
SESSION = re.compile(r"agent-sessions/(\d+)")
TOKEN_CLASSES = ("input", "cache_write", "cache_read", "output")

Get = Callable[[str], Any]


def usage_of(checkpoints: list[dict[str, Any]]) -> dict[str, Any]:
    """Model calls and tokens of one session, from its checkpoints (each reply counted once).

    O(size of the checkpoints).
    """
    calls: dict[str, dict[str, Any]] = {}
    times: list[str] = []
    for cp in checkpoints:
        body = cp.get("checkpoint") or {}
        if body.get("ts"):
            times.append(body["ts"])
        _replies(body, calls)
    tokens = dict.fromkeys(TOKEN_CLASSES, 0)
    models: dict[str, int] = {}
    for reply in calls.values():
        u = reply["usage"]
        details = u.get("input_token_details") or {}
        cache_write = int(details.get("cache_creation") or 0)
        cache_read = int(details.get("cache_read") or 0)
        tokens["cache_write"] += cache_write
        tokens["cache_read"] += cache_read
        tokens["input"] += max(int(u.get("input_tokens") or 0) - cache_write - cache_read, 0)
        tokens["output"] += int(u.get("output_tokens") or 0)
        models[reply["model"]] = models.get(reply["model"], 0) + 1
    return {
        "calls": len(calls),
        "tokens": tokens,
        "models": models,
        "started_at": min(times) if times else None,
        "finished_at": max(times) if times else None,
    }


def _replies(node: Any, out: dict[str, dict[str, Any]]) -> None:
    """Collect every message that carries usage metadata, keyed by its id."""
    if isinstance(node, dict):
        usage = node.get("usage_metadata")
        if isinstance(usage, dict) and "output_tokens" in usage:
            meta = node.get("response_metadata") or {}
            key = str(
                node.get("id")
                or hashlib.sha256(json.dumps(node, sort_keys=True).encode()).hexdigest()
            )
            out.setdefault(key, {"usage": usage, "model": meta.get("model_name") or "unknown"})
        for value in node.values():
            _replies(value, out)
    elif isinstance(node, list):
        for value in node:
            _replies(value, out)


def _ts(at: str) -> float:
    return datetime.fromisoformat(at.replace("Z", "+00:00")).timestamp()


def assign_runners(
    starts: dict[int, str | None], pipelines: list[dict[str, Any]]
) -> dict[int, dict[str, Any]]:
    """Each session's ``duo_workflow`` pipeline: the one created closest to (at most 120 s before,
    10 s after) the session's first checkpoint, one pipeline per session. Sessions are matched in
    start order, so two that start together get their own pipelines. O(sessions × pipelines)."""
    taken: set[Any] = set()
    out: dict[int, dict[str, Any]] = {}
    for sid, at in sorted(((k, v) for k, v in starts.items() if v), key=lambda kv: kv[1] or ""):
        t = _ts(at or "")
        near = [
            (abs(t - _ts(p["created_at"])), p)
            for p in pipelines
            if p["id"] not in taken and -10 <= t - _ts(p["created_at"]) <= 120
        ]
        if near:
            best = min(near, key=lambda lp: lp[0])[1]
            taken.add(best["id"])
            out[sid] = best
    return out


def _draws(seed_key: str) -> dict[str, np.ndarray]:
    seed = int.from_bytes(hashlib.sha256(seed_key.encode()).digest()[:8], "big")
    rng = np.random.default_rng(seed)
    wh = c.LLM_WH_PER_CALL

    def lognormal(d: c.LogNormal) -> np.ndarray:
        sigma = (np.log(d.p95) - np.log(d.p5)) / (2 * 1.6449)
        return np.asarray(rng.lognormal(np.log(d.median), sigma, DRAWS))

    def uniform(d: c.Uniform) -> np.ndarray:
        return np.asarray(rng.uniform(d.low, d.high, DRAWS))

    return {
        "wh_per_call": lognormal(wh),
        "llm_grid": uniform(c.LLM_GRID_G_PER_KWH),
        "runner_w": uniform(c.RUNNER_W),
        "runner_embodied": uniform(c.RUNNER_EMBODIED_G_PER_S),
        "wue": uniform(c.WUE_L_PER_KWH),
    }


def _interval(x: np.ndarray) -> dict[str, float]:
    p5, p50, p95 = np.percentile(x, [5, 50, 95])
    return {"median": round(float(p50), 3), "p5": round(float(p5), 3), "p95": round(float(p95), 3)}


def footprint(sessions: Iterable[dict[str, Any]], seed_key: str) -> dict[str, Any]:
    """SCI for AI of a set of sessions (one session, or every session of one fix)."""
    rows = list(sessions)
    d = _draws(seed_key)
    calls = sum(s["calls"] for s in rows)
    runner_s = sum(s.get("runner_seconds") or 0.0 for s in rows)
    per_call_wh = d["wh_per_call"] * calls
    # EcoLogits gives each session a low-high range from the same model, so the uncertainty is
    # systematic: one draw places every session of the set at the same point of its range.
    rng = np.random.default_rng(
        int.from_bytes(hashlib.sha256(f"{seed_key}:eco".encode()).digest()[:8], "big")
    )
    u = rng.uniform(0.0, 1.0, DRAWS)
    per_token_wh = np.zeros(DRAWS)
    for s in rows:
        low, high = s.get("ecologits_wh") or (0.0, 0.0)
        per_token_wh += low + u * (high - low)
    llm_wh = np.maximum(per_call_wh, per_token_wh)
    runner_wh = d["runner_w"] * runner_s / 3600.0
    llm_g = llm_wh / 1000.0 * d["llm_grid"]
    runner_g = runner_wh / 1000.0 * c.RUNNER_GRID_G_PER_KWH + d["runner_embodied"] * runner_s
    tokens = {k: sum(s["tokens"][k] for s in rows) for k in TOKEN_CLASSES}
    return {
        "sessions": len(rows),
        "calls": calls,
        "tokens": tokens,
        "runner_seconds": round(runner_s, 1),
        "energy_wh": _interval(llm_wh + runner_wh),
        "co2e_g": _interval(llm_g + runner_g),
        # Water follows the published energy: litres per kWh = millilitres per Wh.
        "water_ml": _interval(llm_wh * d["wue"]),
        "model_share": round(float(np.median(llm_g / (llm_g + runner_g))), 3) if calls else 0.0,
        "methods_wh": {
            "per_call": _interval(per_call_wh),
            "per_output_token": _interval(per_token_wh),
        },
    }


def index(data: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Sessions by the API path of the ledger entry that recorded their start."""
    return {s["entry"]: s for s in data.get("sessions", [])}


def load(path: Path = DATA_FILE) -> dict[str, dict[str, Any]]:
    """The committed sessions (``app/green/data/agent_sessions.json``), indexed."""
    if not path.exists():
        return {}
    return index(json.loads(path.read_text()))


# ---------------------------------------------------------------- collecting (network)
def _glab_get(path: str) -> Any:  # pragma: no cover - network
    """A GitLab read with GITLAB_TOKEN (CI) or the local glab login; a timeout, 429 or 5xx is
    tried again after 2, 4 and 8 seconds."""
    token = os.environ.get("GITLAB_TOKEN")
    for attempt in range(4):
        if attempt:
            time.sleep(2**attempt)
        try:
            if token:
                base = os.environ.get("CI_API_V4_URL", "https://gitlab.com/api/v4")
                req = urllib.request.Request(f"{base}/{path}", headers={"PRIVATE-TOKEN": token})
                with urllib.request.urlopen(req, timeout=60) as resp:
                    return json.loads(resp.read())
            out = subprocess.run(["glab", "api", path], capture_output=True, text=True, check=True)
            return json.loads(out.stdout)
        except urllib.error.HTTPError as exc:
            if exc.code != 429 and exc.code < 500:
                raise
        except (urllib.error.URLError, TimeoutError, subprocess.CalledProcessError):
            pass
    raise RuntimeError(f"GitLab did not answer {path.split('?')[0]}")


def collect(ledgers: list[Path], get: Get = _glab_get) -> dict[str, Any]:  # pragma: no cover
    entries: dict[str, dict[str, Any]] = {}  # a run near a release boundary is in both ledgers
    for path in ledgers:
        doc = json.loads(path.read_text())
        for e in doc["entries"]:
            if e["kind"] == "agent-started":
                entries.setdefault(e["api"], e)
    runs = list(entries.values())
    project = runs[0]["api"].split("/")[1] if runs else ""
    pipelines: list[dict[str, Any]] = []
    page = 1
    while True:
        batch = get(f"projects/{project}/pipelines?source=duo_workflow&per_page=100&page={page}")
        pipelines += batch
        if len(batch) < 100:
            break
        page += 1

    def one(e: dict[str, Any]) -> dict[str, Any] | None:
        note = get(e["api"])
        m = SESSION.search(note.get("body") or "")
        if not m:
            return None
        sid = int(m.group(1))
        checkpoints: list[dict[str, Any]] = []
        page = 1
        while True:  # a long session has more than one page of checkpoints
            batch = get(f"ai/duo_workflows/workflows/{sid}/checkpoints?per_page=100&page={page}")
            checkpoints += batch
            if len(batch) < 100:
                break
            page += 1
        usage = usage_of(checkpoints)
        print(f"{e['subject']:>6} {e.get('agent')}: {usage['calls']} calls", file=sys.stderr)
        return {
            "entry": e["api"],
            "session": sid,
            "agent": e.get("agent"),
            "subject": e["subject"],
            "at": e["at"],
            **usage,
        }

    with ThreadPoolExecutor(6) as pool:  # each run is independent; the order is kept
        sessions = [s for s in pool.map(one, runs) if s]
    runners = assign_runners({s["session"]: s["started_at"] for s in sessions}, pipelines)
    for s in sessions:
        p = runners.get(s["session"])
        detail = get(f"projects/{project}/pipelines/{p['id']}") if p else {}
        s["pipeline"] = p["id"] if p else None
        s["runner_seconds"] = float(detail["duration"]) if detail.get("duration") else None
    return {
        "method": "calls and tokens from each Duo session's checkpoints; runner from its "
        "duo_workflow pipeline, one per session (see app/green/agents.py)",
        "sessions": sessions,
    }


def add_ecologits(data: dict[str, Any]) -> dict[str, Any]:  # pragma: no cover - needs ecologits
    """Add each session's EcoLogits energy range (Wh) from its output tokens and wall time."""
    from ecologits.tracers.utils import llm_impacts

    for s in data["sessions"]:
        out = s["tokens"]["output"]
        if not out or not s.get("models"):
            s["ecologits_wh"] = [0.0, 0.0]
            continue
        model = max(s["models"], key=s["models"].get)
        wall = (
            max(_ts(s["finished_at"]) - _ts(s["started_at"]), 1.0)
            if s.get("started_at") and s.get("finished_at")
            else 1.0
        )
        impacts = llm_impacts(
            provider="anthropic", model_name=model, output_token_count=out, request_latency=wall
        )
        energy = impacts.energy.value if impacts else 0.0  # kWh: a range or a float
        low, high = (energy.min, energy.max) if hasattr(energy, "min") else (energy, energy)
        s["ecologits_wh"] = [round(low * 1000.0, 4), round(high * 1000.0, 4)]
    data["ecologits"] = "EcoLogits 0.11.2, provider anthropic, output tokens and session wall time"
    return data


def main(argv: list[str] | None = None) -> int:  # pragma: no cover - network
    parser = argparse.ArgumentParser(prog="python -m app.green.agents")
    sub = parser.add_subparsers(dest="cmd", required=True)
    col = sub.add_parser("collect")
    col.add_argument("--ledger", type=Path, nargs="+", required=True)
    col.add_argument("--out", type=Path, default=DATA_FILE)
    eco = sub.add_parser("ecologits", help="add EcoLogits ranges to the collected sessions")
    eco.add_argument("--file", type=Path, default=DATA_FILE)
    args = parser.parse_args(argv)
    if args.cmd == "ecologits":
        args.file.write_text(
            json.dumps(add_ecologits(json.loads(args.file.read_text())), indent=1) + "\n"
        )
        print(f"EcoLogits ranges added to {args.file}")
        return 0
    data = collect(args.ledger)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(data, indent=1) + "\n")
    print(f"{len(data['sessions'])} sessions -> {args.out}")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
