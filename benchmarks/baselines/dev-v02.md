# SWE-bench Lite dev · Ficsit 0.2.0.dev0

Ficsit with DeepSeek V4 Flash resolved **8 / 23 (34.8%)** on the development split. We used the Lite development split for local regression testing. The Verified leaderboard uses a different task set.

| Repository | Tasks | Used tools | Submitted a diff | Resolved |
| --- | ---: | ---: | ---: | ---: |
| marshmallow-code/marshmallow | 2 | 2 | 0 | 0 |
| pvlib/pvlib-python | 5 | 5 | 3 | 3 |
| pydicom/pydicom | 5 | 5 | 2 | 1 |
| pylint-dev/astroid | 5 | 5 | 2 | 2 |
| pyvista/pyvista | 1 | 1 | 1 | 1 |
| sqlfluff/sqlfluff | 5 | 5 | 1 | 1 |
| Total | 23 | 23 | 9 | 8 |

## What happened during execution

All 23 attempts dispatched tools. 4 needed a reminder to make the first call. The run used 359 API requests and 433 tool calls.

The agent hit its tool limit on 18 tasks and its request limit on 2. Of the 8 correct patches, 5 were still in the working tree when the agent hit a limit. The other 3 were marked complete by Ficsit.

Stock environments yielded 3 passes, 14 empty patches and 6 pending grades. With the dependency adjustments below, 5 of those pending submissions passed.

## Protocol

One attempt per issue with the [fixed coding instruction](../run.py) and original issue description, up to 20 model requests per instance and 20 tool calls per execution loop. Four independent workers used the official Linux amd64 task images. Only the external grader determined resolution. An empty diff counts as unresolved. A limit stop can still yield a correct patch. No agent retry was used to improve a score.

Run from the repository root after the [benchmark setup](../README.md).

```bash
.bench/venv/bin/python -m benchmarks.run dev --all --jobs 4 --discard-images --run dev-replica
```

See [machine-readable results](dev-v02.json) for exact image IDs, patch fingerprints, tool counts and termination reasons. Time covers agent work only. Model outputs and upstream Docker tags can change.

## Per-task results

| Instance | API calls | Tools | Patch | Stop | Resolved |
| --- | ---: | ---: | :---: | --- | :---: |
| marshmallow-code__marshmallow-1343 | 16 | 20 | No | `max_tool_calls_reached` | No |
| pvlib__pvlib-python-1072 | 17 | 20 | Yes | `max_tool_calls_reached` | Yes * |
| pydicom__pydicom-1139 | 13 | 20 | Yes | `max_tool_calls_reached` | No * |
| pylint-dev__astroid-1978 | 19 | 20 | No | `max_tool_calls_reached` | No |
| pyvista__pyvista-4315 | 20 | 17 | Yes | `api_call_limit` | Yes * |
| sqlfluff__sqlfluff-1625 | 19 | 20 | No | `max_tool_calls_reached` | No |
| marshmallow-code__marshmallow-1359 | 15 | 20 | No | `max_tool_calls_reached` | No |
| pvlib__pvlib-python-1707 | 14 | 20 | No | `max_tool_calls_reached` | No |
| pydicom__pydicom-901 | 16 | 20 | No | `max_tool_calls_reached` | No |
| pylint-dev__astroid-1196 | 12 | 20 | No | `max_tool_calls_reached` | No |
| sqlfluff__sqlfluff-2419 | 15 | 16 | Yes | `validated` | Yes |
| pvlib__pvlib-python-1854 | 16 | 13 | Yes | `validated` | Yes * |
| pydicom__pydicom-1256 | 17 | 20 | No | `max_tool_calls_reached` | No |
| pylint-dev__astroid-1333 | 14 | 20 | Yes | `max_tool_calls_reached` | Yes |
| sqlfluff__sqlfluff-1763 | 15 | 20 | No | `max_tool_calls_reached` | No |
| pvlib__pvlib-python-1154 | 20 | 18 | No | `api_call_limit` | No |
| pydicom__pydicom-1694 | 17 | 20 | No | `max_tool_calls_reached` | No |
| pylint-dev__astroid-1268 | 18 | 20 | No | `max_tool_calls_reached` | No |
| sqlfluff__sqlfluff-1517 | 9 | 20 | No | `max_tool_calls_reached` | No |
| pvlib__pvlib-python-1606 | 17 | 20 | Yes | `max_tool_calls_reached` | Yes * |
| pydicom__pydicom-1413 | 12 | 20 | Yes | `max_tool_calls_reached` | Yes * |
| pylint-dev__astroid-1866 | 10 | 9 | Yes | `validated` | Yes |
| sqlfluff__sqlfluff-1733 | 18 | 20 | No | `max_tool_calls_reached` | No |

## Grading adjustments

A star marks a grading-only dependency change. When the stock environment failed during test collection or could not pass the reference patch, we kept the original agent diff, installed the listed packages in disposable grading images and reran the official harness. Each adjusted environment had to pass the reference patch and reproduce a failing target test without a patch. No model was called during regrading. This protocol differs from a run using only stock containers.

- `pvlib__pvlib-python-1072` used `numpy==1.26.4`, `pandas==1.5.3`
- `pydicom__pydicom-1139` used `pytest==7.4.4`
- `pyvista__pyvista-4315` used Ubuntu 22.04 `libgl1`, `libxrender1` and dependencies for VTK. See JSON for the full dependency list.
- `pvlib__pvlib-python-1854` used `numpy==1.26.4`, `pandas==1.5.3`
- `pvlib__pvlib-python-1606` used `numpy==1.26.4`, `pandas==1.5.3`
- `pydicom__pydicom-1413` used `pytest==7.4.4`
