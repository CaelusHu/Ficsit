# Ficsit v0.2 benchmark protocol

The [first 23-task development baseline](baselines/dev-v02.md) includes
per-issue outcomes and details of local grading environment repairs.

We measure whether Ficsit and a specified model can repair an existing Python
project from an issue description. Each task gets one independent attempt.
The primary metric is the number of issues resolved divided by the number
selected. The runner withholds a score if grading is incomplete.

| Suite | Source | Tasks | Intended use |
| --- | --- | ---: | --- |
| dev | [SWE-bench Lite](https://www.swebench.com/lite.html) dev | 23 | Iterate on the agent and diagnose failures |
| lite | SWE-bench Lite test | 300 | Secondary evaluation on focused bug fixes |
| verified | [SWE-bench Verified](https://www.swebench.com/verified.html) test | 500 | Primary public system comparison |

Keep the splits separate. Lite test and Verified share 93 IDs in these snapshots.
Dev shares none with Verified. A small sample is a diagnostic, never a full
leaderboard score. Avoid tuning on the test splits. The benchmark covers
repository repair, not natural-language routing, chat, permissions or greenfield
development. Continue to run the local unit tests for those behaviors.

## Setup

Run from the checkout root. Use Python 3.12 and Docker with Linux amd64
support. On Apple Silicon, enable amd64 emulation in Docker Desktop. The
benchmark runs separately from the CLI environment.

```bash
uv venv --python 3.12 .bench/venv
uv pip install --python .bench/venv/bin/python -e ".[bench]"
```

## Run

```bash
# Preview a deterministic sample and matched public scores. No model or Docker.
.bench/venv/bin/python -m benchmarks.run verified --limit 12 --compare

# Verify the first dev environment using the reference patch, without a model.
.bench/venv/bin/python -m benchmarks.run dev --check

# Run one real dev issue with Ficsit's configured key and model.
.bench/venv/bin/python -m benchmarks.run dev --run dev-01

# Broader regression run, up to 460 model calls.
.bench/venv/bin/python -m benchmarks.run dev --all --run dev-23 --discard-images

# Public comparison on the exact same 12 issues, up to 240 model calls.
.bench/venv/bin/python -m benchmarks.run verified --limit 12 --compare --run pilot-12 --discard-images
```

Without a selector the runner chooses one instance. Use `--ids ID1 ID2` to
replay exact cases or `--all` to include a complete split. Sampling orders
instances by SHA-256 of their ID within each repository, then cycles through
repositories alphabetically. This favors coverage in small batches. The
sample is not representative of the full suite's repository weights.

The default is one worker. Use `--jobs 4` to run four independent instances in
parallel if Docker has enough memory. Each worker has a separate controller,
container, budget and grading log. After an interruption, resume using the same
run name. A completed patch is reused even when the grader needs another run.

Only `--run NAME` invokes a paid provider. `--model` overrides the model at
the configured endpoint. Set `--budget N` to cap requests per issue (default
20, including planning, retries and summary). This does not cap token spend.
A complete Verified run can make 10,000 requests. Each image can occupy
several GB. With `--discard-images` the runner removes only task images that
were absent before that instance. Logs, data and results stay in `.bench/`.

## What gets measured

- The host runs the normal Ficsit controller and Guardian with a fixed
  `/code` instruction and the original problem statement. There is no human
  assistance. Confirmation requests default to denial. The model receives
  no hints, gold patches, grader output or test patches.
- Remote tools use the same tool implementations in the task image. No
  host directory or model credential is mounted. Tool execution is limited
  to 90 seconds per invocation. Very large outputs return a truncated preview.
- We extract a Git diff including new files. Empty patches are unresolved.
  The [SWE-bench harness](https://www.swebench.com/SWE-bench/guides/evaluation/)
  applies nonempty patches in a fresh container. Its test verdict takes
  precedence over the agent's own completion signal. We record API and tool
  counts, agent time, retries, empty patches, zero-tool attempts and false
  completions. Agent time excludes pulling images and external grading.
- Both containers run offline with 5 GiB memory and 512 processes. The grader
  omits SYS_ADMIN and has a 900 second test timeout. These settings differ
  from other environments. Some legacy tasks require live services, e.g.
  `psf__requests-2317` needs httpbin.org. Use `--check` before a large run.
  A failed nonempty submission is checked against the reference patch in a
  fresh container. If the reference also fails, grading remains pending.
  Inspect the logs and correct the environment before comparing scores.
- Reuse a run name with the same source, settings and selection to resume.
  Completed tasks are reused. If evaluation is interrupted after patch export,
  only grading is retried. A task interrupted before saving may incur new calls.
  Use a different name when changing the model, budget, code or task list.

## Results and comparisons

Each directory under `.bench/runs/` contains a manifest, per-task JSON,
official-format `predictions.jsonl`, `summary.json`, and, when requested,
`comparison.json`. The grader stores test logs there for nonempty patches.
Dataset commits and checksums are pinned in [data.py](data.py). Image IDs
are recorded because upstream Docker tags can change.

`--compare` reads [published mini-SWE-agent v2.0.0 results](https://github.com/SWE-bench/experiments/tree/40f164d5b8f1d249bf95a6df8b74b577fd8e519d/evaluation/verified)
and joins by exact Verified ID. Wins mean only Ficsit resolved the issue,
losses mean only the reference system resolved it, and ties include both
successes and both failures. Check the matched count. The four reference
runs cover all 500 IDs. Their prompts, budgets, environments and agent tools
can differ. Compare complete systems, and use the same Ficsit version and
settings across models to isolate model choice. No results are uploaded.

Verified has [known test quality and contamination limitations](https://openai.com/index/why-we-no-longer-evaluate-swe-bench-verified/).
Use the [public leaderboard](https://www.swebench.com/) as context for a
full run. Local subsets do not establish a rank or general model superiority.

## Recovering a broken development grader

If a reference patch fails or test collection breaks, inspect the logs under
`.bench/runs/NAME/logs` first. For the **dev** split, you can rescore a
pending nonempty diff with compatible dependencies. Supply trusted local
Linux amd64 wheels or Debian packages matching the task image. For example,
the older pydicom suite needs pytest with nose-style setup support.

```bash
python3 -m pip download --no-deps --dest .bench/wheels pytest==7.4.4
.bench/venv/bin/python -m scripts.regrade_dev .bench/runs/NAME \
  --ids pydicom__pydicom-1139 --packages .bench/wheels/pytest-7.4.4-py3-none-any.whl
```

The helper checks the original image ID, creates a disposable grading image
and reruns the official tests on the reference patch and untouched code.
Only if the reference succeeds and the untouched code fails a target test
will it grade the saved prediction. It records the dependency hashes in the
task JSON. Repeat the original run command to refresh the aggregate report.
Record any such adjustment separately from results on stock images.
