"""Rescore saved dev patches when the reference patch fails in an old image.

This helper never calls an LLM. It installs local dependency packages in a disposable
grading image only. No test cases, repository files or predictions are edited.
"""

import argparse
import hashlib
import io
import json
import tarfile
from contextlib import chdir, closing, contextmanager
from pathlib import Path
from types import SimpleNamespace
from uuid import uuid4

import docker
from swebench.harness.run_evaluation import run_instance
from swebench.harness.utils import make_test_spec

from benchmarks.data import dataset, select
from benchmarks.run import prediction, save
from benchmarks.sandbox import LIMITS, GradingContainers, check_environment, grade


@contextmanager
def pinned_image(client, result, row, packages):
    try:
        original = client.images.get(row["image"])
    except docker.errors.ImageNotFound:
        original = client.images.pull(row["image"], platform="linux/amd64")
    if original.id != result["image"]:
        raise RuntimeError("Task image changed since inference")
    container = client.containers.run(
        original.id, ["sleep", "infinity"], detach=True, **LIMITS
    )
    try:
        files = io.BytesIO()
        with tarfile.open(fileobj=files, mode="w") as tar:
            for package in packages:
                tar.add(package, arcname=package.name)
        container.put_archive("/tmp", files.getvalue())
        commands = {
            ".deb": ["dpkg", "-i"],
            ".whl": [
                "/opt/miniconda3/envs/testbed/bin/python",
                "-m",
                "pip",
                "install",
                "--no-index",
                "--no-deps",
            ],
        }
        for suffix, cmd in commands.items():
            files = [f"/tmp/{w.name}" for w in packages if w.suffix == suffix]
            if files:
                code, output = container.exec_run(cmd + files)
                if code:
                    raise RuntimeError(output.decode(errors="replace"))
        overlay = container.commit(
            repository=f"ficsit-local/grade-{uuid4().hex}", tag="latest"
        )
    finally:
        container.remove(force=True, v=True)
    try:
        yield dict(row, image=overlay.tags[0])
    finally:
        client.images.remove(overlay.tags[0])


def regrade(client, row, root, packages):
    path = root / (row["instance_id"] + ".json")
    result = json.loads(path.read_text())
    if "resolved" in result or not result["model_patch"]:
        raise ValueError("Only pending nonempty patches are eligible")
    print(row["instance_id"], "checking reference", flush=True)
    with pinned_image(client, result, row, packages) as fixed:
        if not check_environment(client, fixed):
            raise RuntimeError("Reference still fails in repaired environment")
        print("Checking unmodified repository", flush=True)
        empty = dict(
            prediction(result), model_name_or_path="unmodified", model_patch=""
        )
        control = run_instance(
            make_test_spec(fixed),
            empty,
            SimpleNamespace(
                images=client.images, containers=GradingContainers(client.containers)
            ),
            uuid4().hex,
            timeout=900,
            skip_patch=True,
        )
        details = control[1][row["instance_id"]] if control else {}
        if not details.get("tests_status", {}).get("FAIL_TO_PASS", {}).get("failure"):
            raise RuntimeError("Unmodified control did not reproduce the failure")
        print("Grading original prediction", flush=True)
        resolved = grade(client, fixed, prediction(result))
    result.update(
        resolved=resolved,
        grading_packages={
            w.name: hashlib.sha256(w.read_bytes()).hexdigest() for w in packages
        },
    )
    result.pop("grading_error", None)
    save(path, result)
    print(row["instance_id"], "resolved", resolved, flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path, help="Dev run directory")
    parser.add_argument("--ids", nargs="+", required=True)
    parser.add_argument("--packages", nargs="+", required=True, type=Path)
    args = parser.parse_args()
    root = args.run.resolve()
    manifest = json.loads((root / "manifest.json").read_text())
    if manifest["suite"] != "dev" or not set(args.ids) <= set(manifest["ids"]):
        parser.error("Select instances from a dev run")
    packages = [w.resolve(strict=True) for w in args.packages]
    if any(w.suffix not in {".deb", ".whl"} or not w.is_file() for w in packages):
        parser.error("Provide only local .whl or .deb files")
    logs = root / "regrade"
    logs.mkdir(exist_ok=True)
    rows = select(dataset("dev"), args.ids)
    with closing(docker.from_env(timeout=1200)) as client, chdir(logs):
        for row in rows:
            regrade(client, row, root, packages)


if __name__ == "__main__":
    main()
