# flexiznam
[![Python uv CI](https://github.com/znamlab/flexiznam/actions/workflows/python-uv-ci.yml/badge.svg)](https://github.com/znamlab/flexiznam/actions/workflows/python-uv-ci.yml)
[![Publish to PyPI](https://github.com/znamlab/flexiznam/actions/workflows/release.yml/badge.svg)](https://github.com/znamlab/flexiznam/actions/workflows/release.yml)

Znam lab tool to interact with flexilims. Detailed documentation at
https://flexiznam.znamlab.org/. Recent updates to the main branch of the repo are
described in the [CHANGELOG](CHANGELOG.md).

# Getting started

## Installation

To create a standalone installation, in you favorite `conda` or `venv`, clone the
repository and `pip` install:

```bash
git clone git@github.com:znamlab/flexiznam.git
cd flexiznam
pip install -e .
```

When installing `flexiznam` requirements, `flexilims` will be installed from our Crick
github page. Make sure you have access to this repository by setting ssh keys as advised
on the github [help page](https://docs.github.com/en/enterprise-server@3.0/authentication/connecting-to-github-with-ssh/adding-a-new-ssh-key-to-your-github-account).

Don't forget to use the `-e` flag when installing flexiznam if you want to be able to
edit the code.

To check that the install is successful you can type `flexiznam --help` in a terminal.
You can also start python and `import flexiznam`.

If you want to install flexiznam to use it in another repository, then run the following
with the corresponding virtual environment active:
```
pip install git+ssh://git@github.com/znamlab/flexiznam.git
```

You can also install the develop branch:
```
pip install git+ssh://git@github.com/znamlab/flexiznam.git@dev
```

## Initial configuration

To set up the flexilims and mcms integration, the config file must be edited. First
create the default config by running:

```
flexiznam config
```

This should create a `~/.flexiznam/config.yml` file. Edit it with your favorite text
editor to change `flexilims_username`, `mcms_username` and, if needed `data_root`.

### Specifying the data root

Different project might be stored on different servers and their mount point might
vary from machine to machine. To solve this issue we use the flexiznam configuration
to specify these root mount points. For more detail see the
[data organization](https://flexiznam.znamlab.org/organization.html) page on the docs.

To set the global data root, edit the `data_root` field in the config file. This will
be the root of the data path for all projects. If you have different data roots for
different projects, you can specify them in the `project_paths` field. This should be a
dictionary with the project name as key and the data root as value. For example:

```yaml
# Global data root, needs to be set
data_root:
  processed: /nemo/lab/znamenskiyp/home/shared/projects
  raw: /nemo/lab/znamenskiyp/data/instruments/raw_data/projects

# Optional, specific paths for specific projects
project_paths:
  becalia_rabies_barseq:
    processed: /nemo/project/proj-znamenp-barseq/processed
    raw: /nemo/project/proj-znamenp-barseq/raw
```

Other information are required to interact with the flexilims and mcms. This can be done automatically if the password are saved. See below for more information.

### Saving passwords to access flexilims and mcms

You can add passwords to make interaction with MCMS and flexilims simpler by running
(one by one):

```
flexiznam add-password -a mcms
flexiznam add-password -a flexilims
```

This will prompt you for a username and a password and create a
`~/.flexiznam/secret_password.yml` file. This is not very secure. You can marginally
improve that by running:

```
chmod 700 ~/.flexiznam/secret_password.yml
```

Then you can run:

```
flexiznam config --update
```

Flexiznam should now be able to log in to flexilims automatically and find the project
ids to add them to the config file.

## Updating

Once flexiznam is installed, you can also use pip to keep the package updated:
```
pip install --upgrade git+ssh://git@github.com/znamlab/flexiznam.git
```
This will update the package as long as the version of the repository is higher than the
one you have installed. After the update, it is advised to update the config file to
create potentially new entries. This can be done with:

```
flexiznam config --update
```

If you used `pip -e .` to install, updating can be done with:

```
cd flexiznam
git pull
pip install -e . --upgrade
flexiznam config --update
```

## Configuration

The default configuration settings can be created simply by running: `flexiznam config`.
This will create a `~/.flexiznam` directory with a `config.yml` file.

To add newly defined configuration field and set them to their default value, you can
run  `flexiznam config --update`. This will not change any existing field or remove any
obsolete fields.

The configuration file can be edited manually or using `flexiznam.config.update_config`.
The option should be self explaining but in doubt, see the comments in
`flexiznam.config.default_config.py`.

## Password management

To simplify the interaction with MCSM and flexilims, you can store a copy of you
passwords in `~/.flexiznam/secret_password.yml`. This file can be created and edited
manually. It needs to be a yml file formatted like the template in `flexiznam.config`.
Alternatively on can use the CLI:

`flexiznam add-password --app mcms --username myname --password uniquepassword`

# Known issues

## Selenium drivers do not update

When updating chromium, `get_mouse_df` and `add_mouse` can stop working. Updating
`webbot` does not solve the issue. The selenirum drivers must manually be
[downloaded](https://chromedriver.chromium.org/downloads) and put in the `webbot`
install folder. You can `import webbot` and check `webbot.__file__` to find where is
that folder. See https://github.com/nateshmbhat/webbot/issues/87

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
