# Change log

## Unreleased

### Breaking changes

- Drop support for Python 3.10 (end-of-life): `requires-python` is now `>=3.11`, matching flexilims.

### Main changes

- `Dataset.path_from_dataseries(row)` resolves the full local path directly from a Flexilims dataset row (#86).

### Bugfix

- `config_tools`: fix `_find_file` package config lookup path, create parent directories cleanly when `create_if_missing=True`, enforce `0o700`/`0o600` permissions on `~/.flexiznam`, `secret_password.yml`, and `flexilims_token.yml`, honor `allow_input=False` in `get_password`, guard empty YAML sections, and propagate `skip_checks` in `_recursive_update`.
- `default_config`: add `"bonsai"`, `"neuropixel"`, and `"visstim"` to `DEFAULT_CONFIG["dataset_types"]`.
- `main`: fix `flexilims_token.yml` append corruption on refresh (`seek(0)` + `truncate()`), enforce `0o600` permissions, and scope cached tokens by username.
- `schema`: use `folder.name` instead of `folder.stem` for the default `folder_genealogy` in all dataset `from_folder` methods, so folder names containing dots (e.g. `BRAC7448.2d`) are no longer truncated.
- `CameraData`: only accept `<camera>_metadata.txt` / `<camera>_metadata.yml` as metadata files. The previous pattern also matched files such as `cam_metadata.csv`, which could be picked instead of the real metadata file.
- `Dataset.from_dataseries`: ignore `NaN` values when building a dataset from a Flexilims series. Series taken from a multi-entity dataframe contain `NaN` for attributes defined only on other rows, and these were stored as extra attributes.
- `HarpData` / `VisStimData`: the `csv_files` setter stored `str(value)`, turning the dict into a string that `is_valid` then failed on. It now stores the dict as is and raises `TypeError` for anything other than a dict or `None`. `VisStimData.is_valid` returns `False` instead of crashing when `csv_files` is not set.
- `OnixData.from_folder`: return an empty dict instead of `None` when skipping a partial Onix folder (missing `rhd2164` or `breakout` files), so `Dataset.from_folder` no longer crashes with a `TypeError` on such folders.
- `ScanimageData`: fix `parse_si_filename` mis-splitting names with a channel suffix (e.g. `my_acq_00001_00002_chan1.tif`), raise the intended `IOError` instead of a `TypeError` when one csv file matches two acquisitions, and make `is_valid` return `False` instead of crashing when the folder, `tif_files` or `csv_files` are missing. `.TIF` / `.TIFF` extensions are now matched case-insensitively.
- `add_mouse`: fix handling of MCMS data. A mouse with no `death_date` was given the formatted birth date as its death date (and `birth_date=None` raised `UnboundLocalError`). An empty MCMS response is now detected before fields are read, and missing `alleles`/`colony` fields no longer raise `KeyError`.
- `add_recording`: recordings were uploaded without a `genealogy` attribute (it was added after the attributes were copied), the default name repeated the session name (`mouse1_S1_mouse1_S1_<protocol>_0`), and the default path called `get_path` with a path instead of a name. The caller's `attributes` dict is no longer modified, and a missing session raises `FlexilimsError`.
- `add_sample`: no longer modifies the caller's `attributes` dict (it added `genealogy` and `path` to it), and raises `FlexilimsError` when the parent entity does not exist.
- `add_dataset`: the default name repeated the parent name (`mouse1_S1_R1_mouse1_S1_R1_scanimage_0`), and `conflicts="append"` looked for a free name using the short dataset name instead of the full name, so it could reuse an existing name. A missing parent entity now raises `FlexilimsError`.
- `get_datatype`: return the actual type of the entity found. It previously returned the first datatype it tried (e.g. `mouse`) for any existing name, because Flexilims ignores the datatype when querying by name. It now makes a single query instead of looping over all datatypes.
- `get_datasets_recursively`: `exclude_datasets` and `parent_type` were not passed down when recursing, so they only applied to the top level. Calling it with only `project_id` no longer crashes (the session is now created), and an unknown origin raises `FlexilimsError`.
- `utils.add_genealogy`: an `origin_id` of `NaN` (as pandas gives for missing values) was treated as a real parent id, so the parent lookup returned nothing and the function crashed. `NaN` and `None` are now both treated as "no parent". `verbose` is now passed down when recursing, and missing entities raise `FlexilimsError`.
- `utils.add_missing_paths`: the folder existence check was always true (it tested `Path` objects, not whether they exist), so paths were written to Flexilims for folders that do not exist. It now checks the filesystem, also looks in the project's `project_paths` roots, stores the path with forward slashes, and the "genealogy not defined" error message is formatted correctly.
- `utils._check_path` (used by `check_flexilims_paths`): an entity whose path is `NaN` (unset in a Flexilims table) is now reported as "path not defined" instead of "Path is not a string!", so `add_missing_paths` (and `check-flexilims-issues --add-path`) now fills in its path. Datasets that cannot be loaded from Flexilims (`OSError` or `DatasetError`) are now marked `is_error=1` instead of `0`.
- `camp.sync_data._create_yaml_dict`: `only_datasets` is now passed down the recursion. `parse_yaml` only looked for datasets in the top-level folders and created new yaml levels for all deeper subfolders, although its docstring says it "won't create nested levels".
- `camp.sync_data._create_yaml_dict`: only folders named `R<HHMMSS>`, `R<HHMMSS>_<protocol>` or `R_<protocol>` are now recordings, and only `S<digits>` are sessions. Before, any folder starting with `R` (e.g. `Retina`) was a recording, and a bare `S` folder was a session. A recording without a protocol now gets the `XXERRORXX PROTOCOL NOT SPECIFIED` marker instead of an empty protocol.
- `camp.sync_data._create_yaml_dict`: dataset paths are now built from the yaml path of the folder being scanned, instead of searching for the data root inside the folder path. The search failed with `RuntimeError: Path root ... not found` when the folder was given as a relative path, e.g. `flexiznam create-yaml -s S20240101` or the GUI default root folder `.`.
- `camp.sync_data._create_yaml_dict`: the hexadecimal project id is no longer written in dataset entries of generated yaml files. The fields removed from the yaml listed `project_id`, but `Dataset.format` stores the id under `project`.
- `camp.sync_data.parse_yaml`: the `root_folder` argument (`flexiznam process-yaml -r`) now works. A `str` crashed with `AttributeError`, and a `Path` that differed from the yaml's `root_folder` failed validation, because the input yaml was validated instead of the output. A missing folder now raises `FileNotFoundError`, so `process-yaml` shows its "Could not access the data" message instead of an `AssertionError` traceback.
- `camp.sync_data.upload_yaml`: refuse to upload a yaml that still contains errors (`PATH_ERROR`, `VALIDATION_ERROR` or `GENEALOGY_ERROR` keys, or values starting with `XXERRORXX` such as an unspecified protocol) and raise `SyncYmlError` listing where they are, as `flexiznam yaml-to-flexilims` expects. This check was lost in the 2023 refactor of `camp`.
- `camp.sync_data.upload_yaml`: an entity with an unknown `type` now raises `ValueError`. Before, it was skipped but its children were uploaded under the previous sibling entity (or the upload crashed with `UnboundLocalError` if it was the first one).
- `camp.sync_data.check_yaml_validity`: error markers from a previous check are now removed before checking again, so errors that have been fixed are no longer reported (and no longer block `upload_yaml`).
- `camp.sync_data.check_yaml_validity`: datasets that cannot be loaded (e.g. wrong genealogy, missing `extra_attributes`) are now reported as `VALIDATION_ERROR` instead of crashing the check. The genealogy is checked first, so `fixerrors=True` fixes it before the dataset is validated, and an empty `children:` entry no longer crashes.
- `camp.sync_data.upload_yaml`: a dataset without `extra_attributes` in the yaml no longer crashes with `KeyError`.
- `cli`: `check-flexilims-issues` crashed with `AttributeError` when duplicate names were found, ignored `-r/--root_name` for the path check, and printed nothing when `--target_file` was not given (the CSV is now printed). `process-yaml` showed only the error number for OS errors instead of the full message.
- `gui`: loading a yaml file showed the previously displayed data (or nothing) instead of the file content. Upload ignored the errors found by `check_yaml_validity` and could upload invalid data; errors are now shown in the tree and block the upload. Cancelling a folder dialog no longer clears the root folder or parses an empty path, and selecting or updating with no item selected no longer raises `KeyError`.

## v26.11.0

### Breaking changes

- Removed `other_relations` (never supported by the server, removed from `flexilims` 26.11.0).

### Bugfix

- Replace mutable `attributes={}` defaults with `attributes=None` in `add_experimental_session` and `add_entity`, and copy `attributes` in `add_experimental_session` so caller dicts are not mutated.

## v0.4.7

### Main changes

- GUI: Project IDs in dropdown and items in the treeview are now sorted alphabetically.

### Minor

- Update tests and testing resources.

## v0.4.6

### Main changes

- Add nice `__repr__` for datasets

### Minor

- Simplify the automatic setting of `is_raw` in `from_folder`

## v0.4.5

### Main changes

- harp_data can also be a new harp-python style folder.
- Add NeuropixelData dataset for onix npx data
- Add `BonsaiData` dataset for `.bonsai` workflow files.
- Add `ignore_folders` option to `create_yaml_dict` to ignore specified folders
  when parsing a directory. Hidden folders are always ignored.


### Bugfix

- Handle camera with _ in name correctly

### Minor

- GUI improvement. Clearer error message

## v0.4.4

### Bugfix

- `np.bool` object were uploaded as `str`

### Minor

- minor improvement to config

## v0.4.3

### Main changes

- Add an option for inverse filtering in `get_datasets` and `get_datasets_recursively`.
  Use `exclude_datasets` to filter out dataset with a specified value of an attribute.

### Bugfix

- `extra_attributes` of datasets is now always a dictionary and cannot be set to `None`
- `gui` can handle project paths defined in `"project_paths"` in the config file
- `HarpData` and `VisStimData` fix invalid names in csv. The handle in extra
  attributes is now the name of the file, replacing special characters by `_`.
- clearer error message when one dataset cannot be parsed during upload.

### Minor

- Relax requirement for python because of suite2p

## v0.4.2

### Main changes

- Add `get_processed_path` and `get_raw_path` to get the path of a dataset

### Minor

- Remove unused `get_child_dataset` function. Use argument of `get_dataset` instead.
- Switch to pyproject.toml for dependencies and clean code.

### Bugfix

- Add new `dateUpdated` flexilims field. It was added in the last database update.


## v0.4.1

### Bugfix

- Add new `dateUpdated` flexilims field. It was added in the last database update.

## v0.4

### Main changes

- New `SequencingData` class to handle sequencing data
- GUI can now be used to add data to flexilims with `flexiznam gui`
- Add a `conda_envs` field in the config file to use in conjunction with `znamutils`
- `get_children` can work with name or id (instead of id only)
- `check_flexilims_issues` can now add missing paths
- `Dataset.from_origin` has a new `extra_attributes` argument to match online datasets
  with specific attributes only.
- `delete_recursively` can delete all children of an entity
- Offline mode using downloaded copy of the database

### Minor
- `add_mouse` uploads birth and death dates in a human readable format instead.
- Add `conflicts` argument to `add_mouse` to overwrite existing mice
- `get_entities` does not raise warnings anymore if `name` is specified and `datatype`
is not. This is now supported upstream by `flexilims`
- Clearer error message when mouse info cannot be found in MCMS
- `load_param` can print the file used to read config with the `verbose` flag.

### Bugfixes

- `update_config` actually adds the new fields (i.e. fields that are in the default
config but not the local config) to the config file

## v0.3.11

### Bugfixes

- Fix bugs related to raw_data for projects not in main folder
- Add mouse works with alive animals


## v0.3.10

### Main changes

- Make `update_entity` safer by crashing if reserved fields are used as attributes.

## v0.3.9

### Main changes

- Replace crash for conflicting attributes by a warning

## v0.3.8

### Main changes

- Add `get_data_root` function to get `raw` or `processed` root for a project
- `get_children` can filter children by attributes before returning results
- refactor `get_datasets` to be non recursive and add filtering options. Also add
  multiple options to filter datasets and format output
- add `get_datasets_recursively` to get all datasets below a given entity

### Bugfixes

- return empty dataframe if `filter` in `get_children` filters out everything (instead
  of crashing)
- `update_flexilims` correctly uploads tuples parameters
- `update_flexilims` correctly uploads floats and np.float/np.int parameters
- `update_flexilims` can overwrite existing datasets (if `conflicts='overwrite'`)
- Add filelock for token creation to avoid concurrent access and move token to their own
  file

### Minor

- `harp_dataset.from_folder` will now match csv even if there is nothing before or after
  `harpmessage` in the file name (i.e. the file is `harpmessage.bin`, and all csvs in
  the folder will be matched)
- private function `config_tools._find_files` has now  a `create_if_missing` argument to
  create the file if it does not exist

## v0.3.7

### Main changes

- Separate `Dataset.from_dataseries` and `Dataset.from_flexilims` to avoid confusion

### Minor

- `get_children` output is filtered to contain only relevant columns when   `children_datatype` is not None

### Bugfixes
## v0.3.6

### Main changes

- New `SequencingData` class to handle sequencing data
- Add a `conda_envs` field in the config file to use in conjunction with `znamutils`
- `get_children` can work with name or id (instead of id only)

### Minor
- `add_mouse` uploads birth and death dates in a human readable format instead.
- `get_entities` does not raise warnings anymore if `name` is specified and `datatype`
is not. This is now supported upstream by `flexilims`

### Bugfixes

- `update_config` actually adds the new fields (i.e. fields that are in the default
config but not the local config) to the config file

## v0.3.5

### Main changes
- `flz.get_datasets` can return `Dataset` objects instead of path strings if
  `return_paths=False`
- New `OnixData` class to handle Onix data
- `get_flexilims_session` can now reuse token from a previous session
- Add a GUI module.

### Minor
- More generic `clean_recursively` replaces the `clean_dictionary_recursively`. It
  handle more complex nesting and replaces non finite float by their string repr.
- `CameraDataset` metadata can also be `.yml`, not only `.txt`.
- `Dataset.format(mode='yaml')` ensure yaml compatibility. (path to str, tuple to list,
  etc...)
- `add_experimental_session` can be done with `parent_id` (or `parent_name`).
- `add_dataset` can add a dataset to a mouse and does not require genealogy.


### Bugfixes
- Fix [#68](https://github.com/znamlab/flexiznam/issues/68). Dataset.format returns
  always the path in posix format.
- Fix [#88](https://github.com/znamlab/flexiznam/issues/88). Now make attributes JSON
  compatible before uploading to flexilims. This will replace special characters in
  attribute names by `_` in the database.
- Fix [#102](https://github.com/znamlab/flexiznam/issues/102). `add_mouse` now works
  with mice that have special character in their allele.
- `add_recording` and `add_sample` add the value online with the full name (including
  genealogy) rather than the short name.

## v0.3.4

### Main changes

- Use `pymcms` to get mouse data from MCMS
- Make `_lookup_project` non private. It is now `flz.utils.lookup_project`

### Bugfixes

- `clean_dictionary_recursively` replaces ndarray by list, which are JSON-compatible

### Minor

- `flz.lookup_project` uses `PARAMETERS` as default project source.

## v0.3.3

### Main changes
- New entry point: `add_genealogy` to add the genealogy field to existing entries.
- add `enforce_dataset_types` option to `config.yml`. This let the user decide if the
  dataset type must be defined in the config file or can be freely changed.
- `Dataset.from_flexilims` accepts `id` or `name`.

### Bugfixes
- `add_genealogy` now works with scanimage datasets
- `HarpData` does not match csv if the file name is only `harpmessage.bin`.
  See issue #93
- Adapt `add_mouse` to new MCMS page layout
- `flexiznam config --update` works even if the `secret_password` file does not exists
- `config --update` adds fields that are new in the default config to the current config

### Minor
- add `compare_dictionaries_recursively` in `utils`
- switch to `black` formatter
- add `pathlib` to requirement
- `Dataset` can now be imported from `flexiznam`

## v0.3.2

### Main changes
- Add CLI function: `check_flexilims_issues` to check for ill-named entity and invalid
  paths
- `update_config` now adds all project_ids to the default config (requires to have
  flexilims access)

### Breaking changes:
- `add_dataset` requires the genealogy argument
- `from_folder` uses a `folder_genealogy` argument instead of the previous `mouse`,
  `session` and ` recording` arguments
- `Dataset` creation requires `genealogy` instead of `name`
- `Dataset` has now a `Dataset.full_name` and `Dataset.short_name` property instead
  of a `Dataset.name`

### Main changes
- `from_origin` has a new `base_name` property to allow multiple datasets of the same
  `dataset_type` below the same origin.

### Minor
- `add_mouse` can be given a dictionary of info instead of reading them from MCMS (to
  allow for manual download)
- `add_experimental_session` uses parent path as base path. It means that parent must
  have a path
- `CameraData.from_folder` has an option to detect partial datasets (i.e. without
  timestamps or metadata)
- Reduce default verbosity of some functions
- `get_flexilims_sessions` can get a session without setting the project_id

## v0.3.0

### Breaking changes:
- All `flm_session` are now `flexilims_session` (harmonise with main functions)

### Main changes
- Compatible with flexilims v0.2. `None` and `''` can both be uploaded.
- Dataset.is_raw can be autodetermined from path. If this fails, it **must** be
  manually set.
- New function and CLI entry: `create_yaml` to create the skeleton of a yaml before
  parsing.
- Extensions for microscopy datasets are now defined in the config file.
- ScanImage datasets have a `stack_type` attribute, default to `calcium`.
- Authorise `overwrite` when adding samples, sessions, recordings, or datasets.
- Add  `flz.utils.check_flexilims_path` to verify that defined paths actually exist.
- Add `flz.utils.check_flexilims_names` to verify that entity names start with their
  parent's name.
- Add `flz.utils.add_genealogy` to add a `genealogy` field to flexilims entries. This
  field contains the list of parents ([mouse, session, recording] for instance) up to
  the short name of the current entity
- Add `flz.utils.add_missing_paths` to update flexilims to add `path` attribute to
  non-dataset entities that have a genealogy defined. The path is set to `project /
  Path(*genealogy)` if this folder exists in the processed or raw root directory.

### Bugfixes:
  - ScanImage datasets tif files were uploaded as `file_list` instead of `tif_files`
  - ScanImage dataset are recognised as such and not as MicroscopyData


### Misc and minor:
  - `get_entity` and `get_id` can work without specifying `datatype`
  - `get_children` works without specifying datatype
  - Tests are now using real data and require CAMP being mounted and configured.
  - Dataset project is set when setting `Dataset.flexilims_session`


## v0.2.2

- Names of files associated with `CameraData`, `HarpData` and `ScanimageData` datasets are now stored as extra attributes on Flexilims and not passed as separate arguments to the class constructors.
- `ScanimageData` are now detected by checking if TIFFs have metadata consistent with being created by Scanimage. Filenames of `ScanimageData` TIFFs have to follow the SI naming convention (`<acqname>_<acqnumber>_<filenumber>.tif` or `<acqname>_<acqnumber>.tif`, e.g. `zstack_00001_00001.tif`). Files from the same acquisition are grouped in the same dataset and their filenames are stored in the database. The benefit of this is that multiple acquisitions, each with multiple files, can now be stored in the same directory. This could create backward compatibility issues if you are using the `ScanimageData` class to access existing database entries. However, there should be no issues if you are only using it to add new data with `parse_yaml`.
