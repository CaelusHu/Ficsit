"""Pinned SWE-bench snapshots and matched public system results."""

import hashlib
import json
import urllib.request
from collections import defaultdict
from pathlib import Path

CACHE = Path(".bench").resolve()
LITE = "b0dde1093fe417d83b7184254edf8199c1f0dff5"
VERIFIED = "78f471bf655a3137b2e8a75af1501690ec009ec3"
SUITES = {
    "dev": (
        "Lite",
        LITE,
        "dev",
        23,
        "b90bcbfaca1b5f65155500124a977876c264a4003ab384aca4dfc39a54bef89f",
    ),
    "lite": (
        "Lite",
        LITE,
        "test",
        300,
        "438e281d80587aa7be470896ce410557002fde02d2ceee3e099331d308f62dd3",
    ),
    "verified": (
        "Verified",
        VERIFIED,
        "test",
        500,
        "030cfd7f2a704c4c0226e7f104c725a3b41230b1d3517f9c915ad7ea5be3fa25",
    ),
}
EXPERIMENTS = "40f164d5b8f1d249bf95a6df8b74b577fd8e519d"
BASELINES = (
    "deepseek-3-2-high",
    "gpt-5-2-high",
    "claude-4-6-opus",
    "gemini-3-flash-high",
)


def fetch(url, path, digest=None):
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        data = path.read_bytes()
    else:
        with urllib.request.urlopen(url, timeout=90) as response:
            data = response.read()
    if digest and hashlib.sha256(data).hexdigest() != digest:
        raise ValueError(f"Checksum mismatch: {path}")
    if not path.exists():
        path.write_bytes(data)
    return data


def dataset(suite):
    import pyarrow.parquet as pq

    name, revision, split, count, digest = SUITES[suite]
    url = (
        f"https://huggingface.co/datasets/SWE-bench/SWE-bench_{name}/"
        f"resolve/{revision}/data/{split}-00000-of-00001.parquet"
    )
    path = CACHE / f"{suite}.parquet"
    fetch(url, path, digest)
    rows = pq.read_table(path).to_pylist()
    if len(rows) != count or len({r["instance_id"] for r in rows}) != count:
        raise ValueError("Unexpected SWE-bench split")
    return rows


def select(rows, ids=None, limit=None):
    """Fixed round-robin by repo so small samples cover different projects."""
    by_id = {r["instance_id"]: r for r in rows}
    if ids:
        if len(set(ids)) != len(ids) or not set(ids) <= by_id.keys():
            raise ValueError("Unknown or duplicate instance ID")
        return [by_id[i] for i in ids]
    if limit is not None and not 1 <= limit <= len(rows):
        raise ValueError(f"Expected a limit from 1 to {len(rows)}")
    groups = defaultdict(list)
    for key in sorted(by_id, key=lambda k: hashlib.sha256(k.encode()).digest()):
        groups[by_id[key]["repo"]].append(by_id[key])
    ordered = [
        group[i]
        for i in range(max(map(len, groups.values())))
        for _, group in sorted(groups.items())
        if i < len(group)
    ]
    return ordered[:limit]


def reference(model):
    name = f"20260217_mini-v2.0.0_{model}"
    url = (
        f"https://raw.githubusercontent.com/SWE-bench/experiments/{EXPERIMENTS}/"
        f"evaluation/verified/{name}/per_instance_details.json"
    )
    details = json.loads(fetch(url, CACHE / EXPERIMENTS / f"{name}.json"))
    return {
        i: row["resolved"]
        for i, row in details.items()
        if type(row.get("resolved")) is bool
    }


def paired(ours, other):
    ids = ours.keys() & other.keys()
    wins = sum(ours[i] and not other[i] for i in ids)
    losses = sum(other[i] and not ours[i] for i in ids)
    return {
        "matched": len(ids),
        "ours": sum(ours[i] for i in ids),
        "other": sum(other[i] for i in ids),
        "wins": wins,
        "ties": len(ids) - wins - losses,
        "losses": losses,
    }
