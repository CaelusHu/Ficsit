"""Keep model credentials outside both the solution and grading containers."""

import io
import json
import tarfile
from contextlib import contextmanager
from pathlib import Path
from uuid import uuid4

import ficsit.tools
from ficsit.tools import default_registry
from ficsit.tools.registry import ToolRegistry

LIMITS = {
    "network_disabled": True,
    "pids_limit": 512,
    "mem_limit": "5g",
    "platform": "linux/amd64",
}
WORKER = """
import json,sys
sys.path.insert(0, '/tmp/agent')
from ficsit.tools import default_registry
name, args = json.loads(sys.argv[1])
print(json.dumps(default_registry('/testbed').execute(name, args)))
"""


def tools_archive():
    """Only copy the stdlib-only tools, never the source checkout or .env."""
    data = io.BytesIO()
    tools = Path(ficsit.tools.__file__).parent
    with tarfile.open(fileobj=data, mode="w") as tar:
        for path in [tools.parent / "__init__.py", *tools.glob("*.py")]:
            # Some image base interpreters predate Python 3.10.
            source = b"from __future__ import annotations\n" + path.read_bytes()
            name = "agent/ficsit/" + path.relative_to(tools.parent).as_posix()
            info = tarfile.TarInfo(name)
            info.size = len(source)
            tar.addfile(info, io.BytesIO(source))
    return data.getvalue()


class RemoteTools(ToolRegistry):
    def __init__(self, container):
        super().__init__()
        self.container = container
        self.calls = []
        self.definitions = default_registry(".").list_tools()

    def list_tools(self):
        return self.definitions

    def execute(self, name, args):
        self.calls.append(name)
        payload = json.dumps([name, args])
        if len(payload) > 120000:
            return {
                "success": False,
                "error": "Tool input too large. Make a smaller edit.",
            }
        cmd = [
            "timeout",
            "90",
            "/opt/miniconda3/bin/python",
            "-I",
            "-c",
            WORKER,
            payload,
        ]
        code, output = self.container.exec_run(
            cmd,
            workdir="/testbed",
            demux=True,
            environment={
                "PATH": "/opt/miniconda3/envs/testbed/bin:/opt/miniconda3/bin:/usr/local/bin:/usr/bin:/bin"
            },
        )
        if code == 124:
            return {"success": False, "error": "Tool timed out."}
        if code:
            raise RuntimeError("Container tool worker failed")
        result = json.loads(output[0])
        if len(output[0]) > 24000:
            return {
                "success": False,
                "error": "Output truncated. Narrow the query.",
                "preview": output[0][:12000].decode(errors="replace"),
            }
        return result


def git(container, *args):
    code, output = container.exec_run(["git", *args], workdir="/testbed", demux=True)
    if code:
        raise RuntimeError("Cannot inspect the task repository")
    return output[0].decode() if output[0] else ""


def patch(container, base):
    git(container, "add", "-A")
    return git(container, "diff", "--cached", "--binary", "--no-ext-diff", base, "--")


@contextmanager
def workspace(client, task):
    import docker

    image = task["image"]
    try:
        local = client.images.get(image)
    except docker.errors.ImageNotFound:
        local = client.images.pull(image, platform="linux/amd64")
    container = client.containers.run(
        local.id, command=["sleep", "infinity"], detach=True, **LIMITS
    )
    try:
        # Official images may add a setup commit (e.g. file mode changes).
        if (
            task["base_commit"]
            not in git(container, "rev-list", "-2", "HEAD").splitlines()
        ):
            raise RuntimeError("Unexpected base commit")
        if not container.put_archive("/tmp", tools_archive()):
            raise RuntimeError("Cannot stage tools")
        yield container, local.id
    finally:
        container.remove(force=True, v=True)


class GradingContainers:
    """Limit the official grader to an offline Python test environment."""

    def __init__(self, containers):
        self.containers = containers

    def get(self, name):
        return self.containers.get(name)

    def create(self, **kwargs):
        kwargs.pop("cap_add", None)
        return self.containers.create(**kwargs, **LIMITS)


def grade(client, row, prediction):
    from types import SimpleNamespace

    from swebench.harness.run_evaluation import run_instance
    from swebench.harness.utils import make_test_spec

    isolated = SimpleNamespace(
        images=client.images, containers=GradingContainers(client.containers)
    )
    result = run_instance(
        make_test_spec(row), prediction, isolated, uuid4().hex, timeout=900
    )
    if not result:
        raise RuntimeError("Official evaluator failed; see run logs")
    details = result[1][row["instance_id"]]
    if details.get("infra_failure"):
        raise RuntimeError("Evaluator reported an environment failure")
    return details["resolved"]


def check_environment(client, row):
    """Positive control in a separate container, never shown to the solver."""
    return grade(
        client,
        row,
        {
            "instance_id": row["instance_id"],
            "model_name_or_path": "gold-control",
            "model_patch": row["patch"],
        },
    )
