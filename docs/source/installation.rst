Installation
============
To create a development installation, clone the repository and create the
environment from the lockfile::

  git clone git@github.com:znamlab/flexiznam.git
  cd flexiznam
  uv sync --group dev


When installing ``flexiznam``, ``flexilims`` and ``pymcms`` are downloaded from
PyPI.

To check that the install is successful, run ``uv run flexiznam --help`` or
``uv run python -c 'import flexiznam'``.

If you want to install flexiznam to use it in another repository with ``pip``,
run the following with the corresponding virtual environment active::

  pip install flexiznam


You can also install the ``dev`` branch directly from GitHub::

  pip install git+ssh://git@github.com/znamlab/flexiznam.git@dev


Once flexiznam is installed, you can use ``pip`` to keep the package updated::

  pip install --upgrade flexiznam

This will update the package whenever a newer release is available on PyPI.

Configuration
-------------

The default configuration settings can be created simply by running
``flexiznam config``. This creates a ``~/.flexiznam`` directory with a
``config.yml`` file.

Edit ``~/.flexiznam/config.yml`` to set ``flexilims_username``,
``mcms_username``, and the root data directories (``data_root`` and optional
per-project ``project_paths``)::

  # Global data root
  data_root:
    processed: /nemo/lab/znamenskiyp/home/shared/projects
    raw: /nemo/lab/znamenskiyp/data/instruments/raw_data/projects

  # Optional, specific paths for specific projects
  project_paths:
    becalia_rabies_barseq:
      processed: /nemo/project/proj-znamenp-barseq/processed
      raw: /nemo/project/proj-znamenp-barseq/raw

After setting up your credentials (see *Password management* below), run
``flexiznam config --update`` to automatically populate ``project_ids`` and add
any newly defined configuration fields with their default values. This will not
change any existing fields or remove obsolete ones.

The configuration file can be edited manually or using
:py:func:`flexiznam.config.config_tools.update_config`. See the comments in
``flexiznam/config/default_config.py`` for descriptions of all options.

Password management
-------------------

To simplify interaction with MCMS and Flexilims, you can store your passwords
in ``~/.flexiznam/secret_password.yml``. This file can be created and edited
manually following the template in ``flexiznam/config/secret_password_example.yml``,
or via the CLI::

  flexiznam add-password --app mcms --username myname --password uniquepassword
  flexiznam add-password --app flexilims --username myname --password uniquepassword

Restrict permissions on the password file::

  chmod 600 ~/.flexiznam/secret_password.yml
