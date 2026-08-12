# Releasing Ficsit

## Prerequisites

- Confirm that the Apache License 2.0 remains the intended license for the release.
- Configure the repository remote, then add project URLs and author information to
  `pyproject.toml`.
- Create `pypi` and `testpypi` GitHub environments. Require manual approval for the
  `pypi` environment.
- Register `.github/workflows/publish.yml` as a Trusted Publisher on PyPI and
  TestPyPI. Do not add an API token to the repository.

## Build Locally

Start from a clean checkout and run:

```bash
python3 -m pip install -e ".[dev]"
pytest tests/ -v
ruff check .
python3 -m build
python3 -m twine check dist/*
```

The expected artifacts are:

```text
dist/ficsit-<version>-py3-none-any.whl
dist/ficsit-<version>.tar.gz
```

## Verify The Wheel

Install only the built wheel into a new virtual environment. Run the command from
a directory outside the source checkout so Python cannot import the local package.

```bash
python3 -m venv /tmp/ficsit-release-check
/tmp/ficsit-release-check/bin/python -m pip install dist/ficsit-*.whl
cd /tmp
/tmp/ficsit-release-check/bin/ficsit --version
/tmp/ficsit-release-check/bin/ficsit --help
```

Then configure a disposable test provider and run chat, read, and coding tasks from
a temporary workspace. Never place test credentials in the repository or command
history.

## Publish

1. Run the `Publish Python distributions` workflow manually with `build-only`.
2. Run it with `testpypi` after Trusted Publishing is configured.
3. Install and test the TestPyPI package in a clean environment.
4. Update `ficsit.__version__`, commit the release, and create a matching `vX.Y.Z`
   tag. Pushing the tag starts the production PyPI job.

PyPI does not allow replacing a released filename or version. Increment the version
before rebuilding a corrected release.
