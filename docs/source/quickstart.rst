Getting started with Flexiznam
===============================

Creating a project
------------------
To create a new project, log into `Flexilims <https://flexylims.thecrick.org/flexilims/>`_
and click **Add New Stuff** > **New Project**. Once created, run::

  flexiznam config --update

to automatically fetch and add the new project's hexadecimal ID to
``~/.flexiznam/config.yml`` (or add it manually under ``project_ids``).

Adding mice
-----------
The easiest way to add a new mouse to Flexilims is to import its metadata
directly from MCMS via ``pymcms``. From the command line::

  flexiznam add-mouse -p <PROJECT> -m <MOUSE_NAME>

See ``flexiznam add-mouse --help`` for all options. It queries MCMS using your
configured credentials, formats the animal's metadata (colony, alleles,
birth/death dates), sets ``genealogy`` and ``path``, and uploads the mouse
entity to Flexilims.

Mice can also be added through the Python API using
:py:func:`flexiznam.main.add_mouse` (including with a manual ``mouse_info``
dictionary and ``get_mcms_data=False``).

Acquisition and file transfer
-----------------------------

Automatic dataset detection works best when acquisition follows the lab's
directory and naming conventions:

* files are named automatically by the acquisition software
* recordings are placed in their own subdirectories, e.g. ``RHHMMSS_PROTOCOL``
* sessions are placed in ``SYYYYMMDD`` subdirectories under the mouse folder
* all paths are relative to the project's data root:
  ``<DATA_ROOT>/<PROJECT>/<MOUSE>/<SESSION>/<RECORDING_PROTOCOL>/...``

File transfer is not handled by flexiznam — transfer raw data to NEMO/CAMP
first, and make sure ``data_root`` (and any per-project ``project_paths``) are
set in ``~/.flexiznam/config.yml``.

On Windows acquisition computers, `robocopy <https://docs.microsoft.com/en-us/windows-server/administration/windows-commands/robocopy>`_
is a reliable way to copy data to the mounted storage drive::

  robocopy <SOURCE_FOLDER> <DESTINATION> /e /z

``/e`` copies recursively (including empty directories) and ``/z`` enables
restartable mode in case the connection drops.

.. note::
  You can also consider:

  * ``/j`` to copy using unbuffered I/O (recommended for large files).
  * ``/copy:DAT`` to copy data, attributes, and timestamps without ownership or ACLs.
  * ``/move`` to move instead of copying (deletes source after successful upload).

Syncing data
------------
Once raw data are on storage, there are two ways to scan folders and upload
sessions, recordings, samples, and datasets to Flexilims: the interactive GUI
or the YAML CLI workflow.

Using the GUI
^^^^^^^^^^^^^
Start the graphical interface with::

  flexiznam gui /path/to/session_folder -p <PROJECT> -o <ORIGIN_NAME>

The GUI scans the folder tree, detects datasets automatically, lets you edit
entity types, protocols, and attributes, and uploads the resulting hierarchy to
Flexilims.

Using YAML files
^^^^^^^^^^^^^^^^
You can also generate, inspect, and upload a YAML file from the command line.
The YAML file mirrors the nested folder hierarchy under ``children``:

.. literalinclude:: ../../flexiznam/camp/yaml_format.yml
   :language: yaml

You do not need to write this file by hand. To scan a folder recursively and
generate a populated YAML file directly, run::

  flexiznam create-yaml -s /path/to/session_folder -t /path/to/session.yml -p <PROJECT> -o <ORIGIN_NAME>

Alternatively, you can write a minimal YAML skeleton specifying only the folder
hierarchy:

.. literalinclude:: ../../flexiznam/camp/minimal_example_acquisition_yaml.yml
   :language: yaml

and then populate datasets and validate paths with::

  flexiznam process-yaml -s path/to/minimal.yml -t path/to/processed.yml

This calls :py:func:`flexiznam.camp.sync_data.parse_yaml` and checks validity
with :py:func:`flexiznam.camp.sync_data.check_yaml_validity`. Any missing
folders, invalid datasets, or mismatched genealogies are flagged with
``XXERRORXX`` entries so you can fix them before uploading.

Once the YAML file is clean, upload its entries to Flexilims::

  flexiznam yaml-to-flexilims -s path/to/processed.yml

Querying the database
---------------------
:py:mod:`flexiznam.main` provides high-level functions to retrieve and update
entries on the database. Functions in :py:mod:`flexiznam.main` are also
available directly in the :py:mod:`flexiznam` namespace.

.. py:currentmodule:: flexiznam.main

First, create a Flexilims session by calling
:py:func:`get_flexilims_session`. This returns a :py:class:`flexilims.Flexilims`
object with your authentication token (cached daily in
``~/.flexiznam/flexilims_token.yml``) that you can pass to other functions::

  import flexiznam as flz
  flz_session = flz.get_flexilims_session(project)

.. note::
  **Offline mode**: If you have a local YAML dump of the database, you can work
  offline by passing ``offline_mode=True`` to :py:func:`get_flexilims_session`
  (or setting ``offline_mode: true`` and ``offline_yaml: path/to/dump.yml`` in
  ``~/.flexiznam/config.yml``).

:py:func:`get_entities` is the most generic query function and retrieves
entities of a given datatype filtered by name, id, origin, or arbitrary
attribute. It returns a :py:class:`pandas.DataFrame` by default.

:py:func:`get_entity` has the same functionality but expects at most one result
and returns a :py:class:`pandas.Series` (or ``None`` if not found)::

  exp_session = flz.get_entity(
      datatype="session",
      name=session_name,
      flexilims_session=flz_session,
  )

Other useful query functions include:

* :py:func:`get_children` — returns all direct child entities of a parent (by
  ``parent_id`` or ``parent_name``), optionally filtered by
  ``children_datatype`` and attribute ``filter``.
* :py:func:`get_datasets` — returns direct child datasets of an origin as a list
  of :py:class:`~flexiznam.schema.datasets.Dataset` objects (or full paths with
  ``return_paths=True``, or a DataFrame with ``return_dataseries=True``).
  Supports ``filter_datasets`` and ``exclude_datasets``.
* :py:func:`get_datasets_recursively` — traverses all descendants of an origin
  (e.g. all recordings inside a session) and returns a dict mapping each direct
  parent ID to its matching datasets::

    si_datasets = flz.get_datasets_recursively(
        origin_id=exp_session["id"],
        parent_type="recording",
        filter_parents={"recording_type": "two_photon"},
        dataset_type="scanimage",
        flexilims_session=flz_session,
    )

Adding processed datasets
-------------------------
Although low-level :py:func:`add_dataset` exists, the recommended way to create
a processed dataset as a child of an existing entity (such as a session,
recording, or sample) is :py:meth:`Dataset.from_origin`:

.. py:currentmodule:: flexiznam.schema.datasets

::

  from flexiznam.schema import Dataset

  suite2p_dataset = Dataset.from_origin(
      project=project,
      origin_type="session",
      origin_id=exp_session["id"],
      dataset_type="suite2p_rois",
      conflicts="abort",
  )

This automatically sets ``genealogy``, ``full_name``, and ``path`` (relative to
the processed data root, based on the origin's ``path``) and returns a
:py:class:`Dataset` instance. Use ``suite2p_dataset.path_full`` to get the full
local path where processed outputs should be saved. Conflict resolution
supports ``'abort'``, ``'skip'``, ``'append'``, and ``'overwrite'`` (and can be
scoped to datasets matching ``extra_attributes``).

.. note::
  In ``'skip'`` mode, :py:meth:`Dataset.from_origin` returns a :py:class:`Dataset`
  representing either the existing online entry or a newly prepared one. Call
  :py:meth:`Dataset.get_flexilims_entry` (returns ``None`` if not online) or
  :py:meth:`Dataset.flexilims_status` to check whether it already exists.

.. warning::
  :py:meth:`Dataset.from_origin` only constructs a local :py:class:`Dataset`
  object; it does **not** write to Flexilims. Save your processed output files
  first and upload only after processing succeeds.

You can attach additional metadata via ``suite2p_dataset.extra_attributes``.
When processing is complete, push the dataset to Flexilims with
:py:meth:`Dataset.update_flexilims`::

  suite2p_dataset.update_flexilims(mode="overwrite")

Checking database consistency
-----------------------------
To audit entity names and paths across a project (or under a specific root
entity), use::

  flexiznam check-flexilims-issues -p <PROJECT> -t issues.csv

Pass ``--add-path`` to backfill missing ``path`` attributes on non-dataset
entities that already have ``genealogy`` set. If legacy entries are missing
``genealogy``, populate it recursively with::

  flexiznam add-genealogy -p <PROJECT> -n <ENTITY_NAME> -r
