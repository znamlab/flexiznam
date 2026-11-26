# flexiznam
[![Python uv CI](https://github.com/znamlab/flexiznam/actions/workflows/python-uv-ci.yml/badge.svg)](https://github.com/znamlab/flexiznam/actions/workflows/python-uv-ci.yml)
[![Publish to PyPI](https://github.com/znamlab/flexiznam/actions/workflows/release.yml/badge.svg)](https://github.com/znamlab/flexiznam/actions/workflows/release.yml)

Znam lab tool to interact with Flexilims. Detailed documentation at
https://flexiznam.znamlab.org/. Recent updates to the repository are described
in the [CHANGELOG](CHANGELOG.md).

# Getting started

## Installation

To create a development installation, clone the repository and sync the
environment from the lockfile with `uv`:

```bash
git clone git@github.com:znamlab/flexiznam.git
cd flexiznam
uv sync --group dev
```

When installing `flexiznam`, `flexilims` and `pymcms` are downloaded from PyPI.

To check that the install is successful, run `uv run flexiznam --help` or
`uv run python -c "import flexiznam"`.

If you want to install `flexiznam` into an existing virtual environment with
`pip`:

```bash
pip install flexiznam
```

You can also install the `dev` branch directly from GitHub:

```bash
pip install git+ssh://git@github.com/znamlab/flexiznam.git@dev
```

## Initial configuration

To set up the Flexilims and MCMS integration, first create the default config
file by running:

```bash
flexiznam config
```

This creates `~/.flexiznam/config.yml`. Edit it to set `flexilims_username`,
`mcms_username`, and (if needed) `data_root` and `project_paths`. See the
comments in `flexiznam/config/default_config.py` for all available options.

### Specifying the data root

Different projects may be stored on different servers and their mount points
can vary from machine to machine. Use the flexiznam configuration to specify
these root mount points (see the
[data organization](https://flexiznam.znamlab.org/organization.html) page for
details).

Set the default `data_root` for all projects, and optionally override specific
projects under `project_paths`:

```yaml
# Global data root
data_root:
  processed: /nemo/lab/znamenskiyp/home/shared/projects
  raw: /nemo/lab/znamenskiyp/data/instruments/raw_data/projects

# Optional, specific paths for specific projects
project_paths:
  becalia_rabies_barseq:
    processed: /nemo/project/proj-znamenp-barseq/processed
    raw: /nemo/project/proj-znamenp-barseq/raw
```

### Saving passwords to access Flexilims and MCMS

You can store credentials for MCMS and Flexilims by running:

```bash
flexiznam add-password -a mcms
flexiznam add-password -a flexilims
```

This prompts for a username and password and writes them to
`~/.flexiznam/secret_password.yml`. Restrict permissions on this file:

```bash
chmod 600 ~/.flexiznam/secret_password.yml
```

Then run:

```bash
flexiznam config --update
```

This logs into Flexilims automatically, fetches available project IDs, and adds
any newly defined configuration fields (without overwriting existing settings).

## Updating

If installed with `pip`, update with:

```bash
pip install --upgrade flexiznam
flexiznam config --update
```

If using a local clone with `uv`:

```bash
cd flexiznam
git pull
uv sync --group dev
uv run flexiznam config --update
```

# Contributing

Create the development environment from the lockfile:

```bash
git clone git@github.com:znamlab/flexiznam.git
cd flexiznam
uv sync --group dev
```

Run the regular test and quality checks with:

```bash
uv run pytest
uv run ruff format --check
uv run ruff check
uv run ty check
```

Tests marked `slow` require a graphical interface and browser support, so they are
skipped by default. Run them explicitly with:

```bash
uv run pytest --runslow
```

Tests that require lab data or external services are also skipped by default. Run
them with `uv run pytest --run-integration`.
