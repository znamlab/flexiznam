Data organization
=================

Datasets
--------

.. py:currentmodule:: flexiznam.schema.datasets

Datasets constitute the most basic unit of organization in flexiznam. They
correspond to the ``dataset`` entities on Flexilims and can represent either a
single file or a collection of files. In the former case, the ``path`` attribute
of the Flexilims entry points to the file itself; in the latter case, ``path``
points to the parent directory.

.. note::
  Dataset ``path`` is defined relative to the data root directory. See
  :ref:`Directory structure` for more details.

Dataset entities have the following default attributes:

* **created**: timestamp when the dataset was generated (``YYYY-MM-DD HH:MM:SS``).
* **is_raw**: ``'yes'`` or ``'no'``, depending on whether the dataset
  corresponds to raw or processed data.
* **path**: relative POSIX path to the data (starting with the project name).
* **dataset_type**: string describing the type of data represented by the dataset,
  e.g. ``'scanimage'``, ``'camera'``, or ``'harp'``. When
  ``enforce_dataset_types`` is ``True`` in config, permitted dataset types are
  validated against ``dataset_types``.
* **genealogy**: ordered list/tuple of short names from the top-level ancestor
  (usually the mouse) down to the dataset itself.

In addition, any custom attributes can be stored in ``extra_attributes`` on a
:class:`Dataset` object.

The :class:`Dataset` class provides an abstraction for datasets, especially for
creating entries for processed data. See :ref:`Adding processed datasets` for
more details.

Built-in subclasses of :class:`Dataset` (registered in ``Dataset.SUBCLASSES``)
handle automatic detection and validation for common modalities:
:class:`~flexiznam.schema.camera_data.CameraData`,
:class:`~flexiznam.schema.harp_data.HarpData`,
:class:`~flexiznam.schema.scanimage_data.ScanimageData`,
:class:`~flexiznam.schema.microscopy_data.MicroscopyData`,
:class:`~flexiznam.schema.onix_data.OnixData`,
:class:`~flexiznam.schema.bonsai_data.BonsaiData`,
:class:`~flexiznam.schema.neuropixel_data.NeuropixelData`,
:class:`~flexiznam.schema.sequencing_data.SequencingData`, and
:class:`~flexiznam.schema.visstim_data.VisStimData`.

You can define your own subclasses of :class:`Dataset` to handle import or
loading of additional dataset types.
:class:`flexiznam.schema.microscopy_data.MicroscopyData` provides a minimal
example.

Genealogy and path
------------------

Every Flexilims entity managed by flexiznam carries two related but distinct
attributes: **genealogy** and **path**.

* **genealogy** records the *logical database hierarchy* as a sequence of short
  names from the top-level ancestor (the mouse, excluding the project) down to
  the entity itself:

  * Mouse: ``['BRAC7777.1a']``
  * Session: ``['BRAC7777.1a', 'S20210704']``
  * Recording: ``['BRAC7777.1a', 'S20210704', 'R152356_retinotopy']``
  * Dataset: ``('BRAC7777.1a', 'S20210704', 'R152356_retinotopy', 'scanimage_0')``

  Because Flexilims requires entity names to be unique within a project, full
  names are formed by joining ``genealogy`` with underscores (``_``). Since
  individual short names often contain underscores themselves (e.g.
  ``R152356_retinotopy`` or ``suite2p_rois_0``), storing ``genealogy``
  explicitly preserves the exact hierarchy boundaries. On a :class:`Dataset`,
  :py:attr:`Dataset.full_name` is ``"_".join(genealogy)`` and
  :py:attr:`Dataset.dataset_name` is ``genealogy[-1]``.

* **path** records the *filesystem location* as a relative POSIX path starting
  with the project name (e.g.
  ``my_project/BRAC7777.1a/S20210704/R152356_retinotopy``). Keeping paths
  relative makes Flexilims entries portable across machines with different
  mount points.

By default, an entity's ``path`` mirrors ``<project>/<*genealogy>``, but
storing them separately allows disk layout to diverge from the database
hierarchy when needed — for example, multiple datasets sharing one recording
folder, single-file datasets pointing to a specific file, or ex vivo samples
stored inside a date-stamped acquisition folder on disk while attached directly
to a mouse in Flexilims.

Directory structure
-------------------
To protect the integrity of raw data and facilitate archiving, raw and processed
data are stored in different directory trees. Default root paths are configured
under ``data_root`` in ``~/.flexiznam/config.yml``, and project-specific
overrides can be configured under ``project_paths``.

Use the helper functions in :py:mod:`flexiznam.main` rather than reading the
config dictionary directly so that per-project overrides in ``project_paths``
are respected:

* :py:func:`flexiznam.main.get_data_root` returns the ``raw`` or ``processed``
  root :class:`pathlib.Path` for a project.
* :py:func:`flexiznam.main.get_raw_path` and
  :py:func:`flexiznam.main.get_processed_path` resolve a relative Flexilims
  ``path`` (whose first segment is the project name) to a full local path.
* On a :class:`Dataset` instance, the ``is_raw`` attribute selects the
  appropriate root and :py:attr:`Dataset.path_full` returns the full path.
* For a row from a Flexilims dataframe, use
  ``flexiznam.Dataset.path_from_dataseries(datasets.iloc[0])`` to get the same
  full path without constructing a dataset or querying Flexilims again.

Within raw and processed directories, subdirectories correspond to projects,
which in turn contain subdirectories for individual mice.

In vivo recording and behavioral data
-------------------------------------

Behavioral and recording data are organized in **sessions**, which may be
composed of multiple **recordings**. Datasets can have either sessions or
recordings as their origin. For example, in a two-photon imaging session, all
recordings may be segmented together and the dataset containing the resulting
ROIs assigned to the session, whereas ROI traces may be split and assigned to
individual recordings.

Sessions
^^^^^^^^
For in vivo recordings, a session corresponds to neurons recorded together — if
you change the imaging field of view or move the electrodes, you create a new
session. All data within a given session can be segmented or spike-sorted
together.

Sessions have a **mouse** as their **origin** and are typically stored under
``<DATA_ROOT>/<PROJECT>/<MOUSE>/<SYYYYMMDD>``. For example, a session acquired
for ``my_project`` on 4 July 2021 from mouse ``BRAC7777.1a`` is stored in
``<DATA_ROOT>/my_project/BRAC7777.1a/S20210704``, with ``genealogy``
``['BRAC7777.1a', 'S20210704']`` and Flexilims name
``BRAC7777.1a_S20210704`` (an index suffix such as ``_0`` can be added when
multiple sessions are acquired on the same date). Sessions have the following
default attributes:

* **date**: ``YYYY-MM-DD`` string corresponding to the date of the recording.
* **genealogy**: ``[<mouse>, <session_name>]``.
* **path**: relative path to the session directory, used as the base path when
  creating child recordings and processed datasets.

Recordings
^^^^^^^^^^
During a session, you may carry out multiple **recordings**, stored as child
entities of the session. A recording corresponds to each acquisition run on the
microscope or ephys rig. Recordings are typically stored as subdirectories of
the session, i.e.
``<DATA_ROOT>/<PROJECT>/<MOUSE>/<SYYYYMMDD>/RHHMMSS_PROTOCOL``, where
``HHMMSS`` is the start time and ``PROTOCOL`` identifies the experimental
protocol. Recordings have the following attributes:

* **protocol**: short string describing the experimental protocol, e.g.
  ``retinotopy`` or ``visual_cliff``.
* **recording_type**: modality of the recording, e.g. ``two_photon``,
  ``widefield``, ``intrinsic``, ``ephys``, ``camera``, ``behaviour``, or
  ``unspecified``.
* **genealogy**: ``[<mouse>, <session_name>, <recording_name>]``.
* **path**: relative path to the recording directory, used as the base path
  when creating processed datasets.


Ex vivo and other data
----------------------
Ex vivo data are organized through **sample** entities. Samples are generic
placeholders — for example, an entire brain, a slide with multiple tissue
sections, a single tissue section, or an LCM cubelet. Samples can have a
**mouse** as their origin or be nested inside other samples (e.g. sample
``slide_20`` containing sample ``section_5``).

For nested samples, the directory structure typically mirrors their hierarchy
(e.g. ``<DATA_ROOT>/my_project/BRAC7777.1a/brain/slide_20/section_5``), with
``genealogy`` ``['BRAC7777.1a', 'brain', 'slide_20', 'section_5']`` and
Flexilims name ``BRAC7777.1a_brain_slide_20_section_5``.

When syncing ex vivo data with :py:mod:`flexiznam.camp.sync_data` or
``flexiznam gui``, set ``origin_name`` to the parent mouse (or parent sample)
so that uploaded samples are attached to the right origin even if raw files
were acquired across multiple date-stamped folders.

.. note::
  If datasets for a given sample are acquired across multiple sessions, they
  can still share the same sample as their origin. Calling
  :py:func:`flexiznam.main.get_children` for that sample retrieves them all.

Just like sessions and recordings, samples can have multiple datasets as
children.
