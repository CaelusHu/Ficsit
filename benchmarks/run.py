"""One independent Ficsit attempt per SWE-bench instance."""

import argparse
import hashlib
import json
import re
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from contextlib import chdir, closing, contextmanager, suppress
from pathlib import Path

from benchmarks.data import BASELINES, CACHE, SUITES, dataset, paired, reference, select
from benchmarks.sandbox import (
    RemoteTools,
    check_environment,
    git,
    grade,
    patch,
    workspace,
)
from ficsit import __version__
from ficsit.cli import build_controller, get_config_dir, load_connection

INSTRUCTION = (
    "/code Fix the following issue in this repository. Work autonomously. "
    "Inspect the code and make a minimal fix. Run relevant local checks. "
    "Leave the changes in the working tree. Do not change existing tests.\n\n"
)


class BudgetReached(Exception):
    pass


def solve(container, row, config, key, budget):
    base = git(container, "rev-parse", "HEAD").strip()
    tools = RemoteTools(container)
    controller = build_controller(config, key, registry=tools)
    calls = 0
    started = time.monotonic()

    def on_event(event):
        nonlocal calls
        if event == "connecting":
            if calls >= budget:
                raise BudgetReached
            calls += 1
            print(
                f"[{row.get('instance_id', 'task')}] API {calls}/{budget} · tools {len(tools.calls)}",
                flush=True,
            )

    controller.llm.set_status_callback(on_event)
    context = {}
    try:
        controller.run(INSTRUCTION + row["problem_statement"], context)
    except BudgetReached:
        context["stop_reason"] = "api_call_limit"
    return {
        "model_patch": patch(container, base),
        "calls": calls,
        "tools": tools.calls,
        "seconds": round(time.monotonic() - started, 2),
        "agent_completed": context.get("task_status") == "completed",
        "stop": context.get("stop_reason"),
        "retries": context.get("retry_count", 0),
        "initial_tool_retry": bool(context.get("execution_tool_reminder_sent")),
        "markup_retry": bool(context.get("tool_markup_retry_sent")),
    }


def save(path, data):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")
    temporary.replace(path)


def solve_and_grade(client, row, run, config, key, budget, label):
    instance = row["instance_id"]
    path = run / f"{instance}.json"
    if path.exists():
        result = json.loads(path.read_text())
    else:
        with workspace(client, row) as (container, image):
            result = solve(container, row, config, key, budget)
        result.update(instance_id=instance, model_name_or_path=label, image=image)
        if result["stop"] == "llm_unavailable" and not result["model_patch"].strip():
            save(run / f"{instance}.interrupted.json", result)
            raise RuntimeError("Model unavailable before producing a patch")
        save(path, result)
    if "resolved" not in result:
        if result["model_patch"].strip():
            print("  Grading in fresh container ...", flush=True)
            with chdir(run):
                resolved = grade(client, row, prediction(result))
                if not resolved and not check_environment(client, row):
                    result["grading_error"] = "reference_patch_failed"
                    save(path, result)
                    return result
                result.pop("grading_error", None)
                result["resolved"] = resolved
        else:
            result["resolved"] = False
        save(path, result)
    return result


def prediction(result):
    return {k: result[k] for k in ("instance_id", "model_name_or_path", "model_patch")}


def summarize(results, total):
    graded = [r for r in results if "resolved" in r]
    return {
        "selected": total,
        "graded": len(graded),
        "pending": total - len(graded),
        "environment_failures": sum("grading_error" in r for r in results),
        "zero_tool_attempts": sum(not r["tools"] for r in results),
        "resolved": sum(r["resolved"] for r in graded),
        "empty_patches": sum(not r["model_patch"].strip() for r in results),
        "false_completions": sum(
            r["agent_completed"] and not r["resolved"] for r in graded
        ),
        "api_calls": sum(r["calls"] for r in results),
        "tool_calls": sum(len(r["tools"]) for r in results),
        "agent_seconds": round(sum(r["seconds"] for r in results), 2),
    }


def report(run, manifest, compare):
    files = [run / f"{i}.json" for i in manifest["ids"]]
    results = [json.loads(p.read_text()) for p in files if p.exists()]
    summary = summarize(results, len(files))
    with (run / "predictions.jsonl").open("w") as out:
        for r in results:
            print(json.dumps(prediction(r)), file=out)
    save(run / "summary.json", summary)
    print(json.dumps(summary, indent=2))
    if summary["pending"]:
        print("Incomplete run. Resume with the same arguments.")
        return 1
    scope = "full" if len(files) == SUITES[manifest["suite"]][3] else "subset"
    print(f"{manifest['suite']} ({scope}): {summary['resolved']}/{len(files)} resolved")
    if compare:
        ours = {r["instance_id"]: r["resolved"] for r in results}
        comparisons = {model: paired(ours, reference(model)) for model in BASELINES}
        save(run / "comparison.json", comparisons)
        for model, score in comparisons.items():
            print(f"mini-SWE-agent v2 · {model}: {score}")
    return 0


def source_hash():
    digest = hashlib.sha256()
    for directory in ("benchmarks", "ficsit"):
        for path in sorted(Path(directory).rglob("*.py")):
            digest.update(path.as_posix().encode())
            digest.update(path.read_bytes())
    return digest.hexdigest()


@contextmanager
def image_policy(client, row, discard):
    import docker

    image = row["image"]
    if discard:
        try:
            client.images.get(image)
        except docker.errors.ImageNotFound:
            try:
                yield
            finally:
                with suppress(docker.errors.ImageNotFound):
                    client.images.remove(image, force=False)
            return
    yield


def run_task(row, run, config, key, budget, label, discard):
    import docker

    instance = row["instance_id"]
    print(f"[{instance}] {label}", flush=True)
    cached = (run / f"{instance}.json").exists()
    try:
        with (
            closing(docker.from_env(timeout=1200)) as client,
            image_policy(client, row, discard),
        ):
            result = solve_and_grade(client, row, run, config, key, budget, label)
    except (RuntimeError, OSError, docker.errors.DockerException, ValueError) as exc:
        reason = str(exc) if isinstance(exc, RuntimeError) else type(exc).__name__
        print(f"[{instance}] Infrastructure error: {reason}", file=sys.stderr)
        return False
    if "grading_error" in result:
        print(f"[{instance}] Reference patch failed. Grading pending.", flush=True)
    else:
        print(
            f"[{instance}] {result['stop']} · resolved={result['resolved']}", flush=True
        )
    return cached or result["stop"] != "llm_unavailable"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("suite", choices=SUITES)
    choose = parser.add_mutually_exclusive_group()
    choose.add_argument("--ids", nargs="+")
    choose.add_argument("--limit", type=int)
    choose.add_argument("--all", action="store_true")
    action = parser.add_mutually_exclusive_group()
    action.add_argument(
        "--run", help="Run label. Omit to preview without Docker or model calls."
    )
    action.add_argument(
        "--check",
        action="store_true",
        help="Grade reference patches without using a model",
    )
    parser.add_argument(
        "--discard-images",
        action="store_true",
        help="Remove newly pulled task images after each instance",
    )
    parser.add_argument("--jobs", type=int, default=1, help="Concurrent task processes")
    parser.add_argument("--model")
    parser.add_argument(
        "--budget", type=int, default=20, help="Maximum model requests per task"
    )
    parser.add_argument(
        "--compare", action="store_true", help="Match Verified IDs with public results"
    )
    args = parser.parse_args()
    if args.compare and args.suite != "verified":
        parser.error("Public comparisons require the verified split")
    if args.jobs < 1:
        parser.error("Jobs must be positive")
    if args.budget < 1:
        parser.error("Budget must be positive")
    if args.run is not None and not re.fullmatch(r"[A-Za-z0-9_-]+", args.run):
        parser.error("Invalid run label")
    limit = None if args.all else (1 if args.limit is None else args.limit)
    rows = select(dataset(args.suite), args.ids, limit)
    ids = [r["instance_id"] for r in rows]
    print(f"{args.suite}: {len(ids)} tasks from {len({r['repo'] for r in rows})} repos")
    if not args.run and not args.check:
        print("Preview only:", *ids)
        if args.compare:
            for model in BASELINES:
                ref = reference(model)
                print(
                    model,
                    sum(ref[i] for i in ids if i in ref),
                    "/",
                    len(ref.keys() & set(ids)),
                )
        return 0

    from importlib.metadata import version

    import docker

    if args.check:
        directory = CACHE / "checks" / args.suite
        directory.mkdir(parents=True, exist_ok=True)
        checks = {}
        with closing(docker.from_env(timeout=1200)) as client, chdir(directory):
            for row in rows:
                with image_policy(client, row, args.discard_images):
                    ok = check_environment(client, row)
                checks[row["instance_id"]] = ok
                print(
                    row["instance_id"],
                    "reference passed" if ok else "reference FAILED",
                    flush=True,
                )
                save(directory / "checks.json", checks)
        return int(not all(checks.values()))

    config, key = load_connection(get_config_dir())
    if args.model:
        config.model = args.model
    if not key:
        parser.error("Configure the API key using ficsit first.")
    label = re.sub(r"[^a-zA-Z0-9._-]", "-", f"ficsit-{config.model}")
    run = CACHE / "runs" / args.run
    run.mkdir(parents=True, exist_ok=True)
    manifest = {
        "suite": args.suite,
        "ids": ids,
        "model": config.model,
        "budget": args.budget,
        "swebench": version("swebench"),
        "ficsit": __version__,
        "dataset": SUITES[args.suite][1],
        "source": source_hash(),
        "retries": config.max_retries,
        "timeout": config.llm_timeout,
        "endpoint_hash": hashlib.sha256((config.base_url or "").encode()).hexdigest(),
    }
    meta = run / "manifest.json"
    if meta.exists() and json.loads(meta.read_text()) != manifest:
        parser.error("Run configuration or code changed. Choose a new --run label.")
    save(meta, manifest)
    # Grading changes the working directory. Isolate concurrent runs in processes.
    jobs = [
        (row, run, config, key, args.budget, label, args.discard_images) for row in rows
    ]
    if args.jobs == 1:
        for job in jobs:
            if not run_task(*job):
                break
    else:
        with ProcessPoolExecutor(max_workers=args.jobs) as pool:
            pending = [pool.submit(run_task, *job) for job in jobs]
            for future in pending:
                if not future.result():
                    for other in pending:
                        other.cancel()
                    break
    return report(run, manifest, args.compare)


if __name__ == "__main__":
    sys.exit(main())
