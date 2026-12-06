import datetime
import os
import re
import warnings
from pathlib import Path
from typing import cast

import flexilims as flm
import pandas as pd
import portalocker
import yaml
from flexilims.utils import SPECIAL_CHARACTERS

import flexiznam
from flexiznam import mcms
from flexiznam.config import PARAMETERS, config_tools, get_password
from flexiznam.errors import ConfigurationError, FlexilimsError, NameNotUniqueError

warnings.simplefilter("always", DeprecationWarning)


def _format_project(project_id, prm):
    if project_id in prm["project_ids"]:
        return prm["project_ids"][project_id]
    if project_id is None or len(project_id) != 24:
        raise AttributeError('Invalid project: "%s"' % project_id)
    return project_id


def get_processed_path(data_path):
    """Return the path to the processed data.

    Args:
        data_path (str): Relative path to data

    Returns:
        pathlib.Path: Path to processed data

    """
    project = Path(data_path).parts[0]
    processed_path = get_data_root("processed", project=project)
    return processed_path / data_path


def get_raw_path(data_path):
    """Return the path to the raw data.

    Args:
        data_path (str): Relative path to data

    Returns:
        pathlib.Path: Path to raw data

    """
    project = Path(data_path).parts[0]
    raw_path = get_data_root("raw", project=project)
    return raw_path / data_path


def get_data_root(which, project=None, flexilims_session=None):
    """Get raw or processed path for a project

    Args:
        which (str): either "raw" or "processed"
        project (str, optional): name or id of the project. Optional if
            flexilims_session is provided
        flexilims_session (:py:class:`flexilims.Flexilims`, optional): a flexilims
            session with project set. Optional if project is provided.
    """
    if which not in ["raw", "processed"]:
        raise ValueError("which must be either 'raw' or 'processed'")

    if project is None:
        assert flexilims_session is not None, (
            "`flexilims_session` must be provided if `project` is None"
        )

        project = flexilims_session.project_id

    if project not in PARAMETERS["project_ids"]:
        proj = lookup_project(project, prm=None)
        assert proj is not None, f"Invalid project {project}"
        project = proj

    if project in PARAMETERS["project_paths"]:
        return Path(PARAMETERS["project_paths"][project][which])

    if which == "raw":
        return Path(PARAMETERS["data_root"]["raw"])
    return Path(PARAMETERS["data_root"]["processed"])


def lookup_project(project_id, prm=None):
    """
    Look up project name by hexadecimal id
    """
    if prm is None:
        prm = PARAMETERS
    try:
        proj = next(proj for proj, id in prm["project_ids"].items() if id == project_id)
        return proj
    except StopIteration:
        return None


def get_flexilims_session(
    project_id=None,
    username=None,
    password=None,
    reuse_token=True,
    timeout=10,
    offline_mode=None,
):
    """Open a new flexilims session by creating a new authentication token.

    Args:
        project_id (str): name of the project. Automatically converted to the
            corresponding hexadecimal ID by looking up the config file.
        username (str): (optional) flexilims username. If not provided, it is
            read from the config file.
        password (str): (optional) flexilims password. If not provided, it is
            read from the secrets file, or failing that triggers an input prompt.
        reuse_token (bool): (optional) if True, try to reuse an existing token
        timeout (int): (optional) timeout in seconds for the portalocker lock. Default
                to 10.
        offline_mode (bool): (optional) if True, will use an offline session. In this
            case, the `offline_yaml` parameter must be set in the config file. If
            not provided, will look for the `offline_mode` parameter in the config
            file. Default to None.


    Returns:
        :py:class:`flexilims.Flexilims`: Flexilims session object.
    """

    if project_id is not None:
        project_id = _format_project(project_id, PARAMETERS)
    else:
        warnings.warn("Starting flexilims session without setting project_id.")

    if offline_mode is None:
        offline_mode = PARAMETERS.get("offline_mode", False)

    if offline_mode:
        yaml_file = PARAMETERS.get("offline_yaml", None)
        if yaml_file is None:
            raise ConfigurationError("offline_mode is set but offline_yaml is not")
        yaml_file = Path(yaml_file)
        if not yaml_file.exists():
            yaml_file = get_data_root("processed", project=project_id) / yaml_file
        if not yaml_file.exists():
            raise ConfigurationError(f"offline_yaml file {yaml_file} not found")
        flexilims_session = flm.OfflineFlexilims(yaml_file, project_id=project_id)
        return flexilims_session

    if username is None:
        username = PARAMETERS["flexilims_username"]
    if password is None:
        password = get_password("flexilims", username)

    if reuse_token:
        today = datetime.datetime.now().strftime("%Y-%m-%d")
        token_file = config_tools._find_file(
            "flexilims_token.yml", create_if_missing=True, mode=0o600
        )
        try:
            os.chmod(token_file, 0o600)
        except OSError:
            pass
        with portalocker.Lock(token_file, "r+", timeout=timeout) as file_handle:
            tokinfo = yaml.safe_load(file_handle)
            if not isinstance(tokinfo, dict):
                tokinfo = {}
            token = tokinfo.get("token", None)
            date = tokinfo.get("date", None)
            cached_username = tokinfo.get("username", None)
            if date != today or not token or cached_username != username:
                token = None
            else:
                token = dict(Authorization=f"Bearer {token}")
            session = flm.Flexilims(
                username, password, project_id=project_id, token=token
            )
            if token is None:
                # we need to update the token
                token = session.session.headers["Authorization"].split(" ")[-1]
                file_handle.seek(0)
                file_handle.truncate()
                yaml.safe_dump(
                    dict(token=token, date=today, username=username), file_handle
                )
    else:
        session = flm.Flexilims(username, password, project_id=project_id, token=None)
    return session


def add_mouse(
    mouse_name,
    project_id=None,
    mouse_info=None,
    flexilims_session=None,
    get_mcms_data=True,
    mcms_animal_name=None,
    mcms_username=None,
    mcms_password=None,
    flexilims_username=None,
    flexilims_password=None,
    conflicts="abort",
):
    """Check if a mouse is already in the database and add it if it isn't

    Args:
        mouse_name (str): name of the mouse for flexilims
        project_id (str): hexadecimal project id or project name (used only if
                          flexilims_session is None)
        mouse_info (dict): a dictionary of mouse info that will be uploaded as
                           attributes. It will be used to update info from MCMS.
        flexilims_session (:py:class:`flexilims.Flexilims`): [optional] a flexilims
                          session to reuse identification token
        get_mcms_data (bool): Get the data from MCMS and add it to `mouse_info`? (
                              default True)
        mcms_animal_name (str): [optional] name of the mouse on MCMS if different from
                                flexilims name (not advised)
        mcms_username (str): [optional] username for MCMS. Will try to get it from
                             config if not provided
        mcms_password (str): [optional] password for MCMS. Will try to get it from
                             config if not provided
        flexilims_username (str): [optional] username for flexilims, used only if
                                  flexilims session is not provided
        flexilims_password (str): [optional] password for flexilims, used only if
                                  flexilims session is not provided
        conflicts (str): `abort`, `skip`, `update` or `overwrite` (see update_entity for
                        detailed description)

    Returns (dict):
        flexilims reply

    """

    if flexilims_session is None:
        flexilims_session = get_flexilims_session(
            project_id, flexilims_username, flexilims_password
        )

    mice_df = get_entities(flexilims_session=flexilims_session, datatype="mouse")
    if mouse_name in mice_df.index:
        if conflicts.lower() == "skip":
            print("Mouse already online")
            return mice_df.loc[mouse_name]
        elif conflicts.lower() == "abort":
            raise FlexilimsError("Mouse already online")
        is_online = True
    else:
        is_online = False

    if mouse_info is None:
        mouse_info = {}
    else:
        mouse_info = dict(mouse_info)

    if get_mcms_data:
        if mcms_username is None:
            mcms_username = PARAMETERS["mcms_username"]
        if mcms_animal_name is None:
            mcms_animal_name = mouse_name
        mcms_info = mcms.get_mouse_info(
            mouse_name=mcms_animal_name,
            username=mcms_username,
            password=mcms_password,
        )
        if not mcms_info:
            raise IOError(f"Could not get info for mouse {mouse_name} from MCMS")
        # flatten alleles and colony
        alleles = mcms_info.pop("alleles", [])
        for gene in alleles:
            gene_name = re.sub(
                SPECIAL_CHARACTERS, "_", gene["allele"]["shortAlleleSymbol"]
            )
            mcms_info[gene_name] = gene["genotype"]["name"]
        colony = mcms_info.pop("colony", None)
        if colony is not None:
            mcms_info["colony_prefix"] = colony["colonyPrefix"]
        # format birthdate
        for date_type in ["birth_date", "death_date"]:
            d = mcms_info.get(date_type)
            if d is not None:
                d = datetime.datetime.fromisoformat(d)
                # birthdate is at midnight or 23 depending on the time zone
                if d.hour <= 12:
                    date = d.strftime("%Y-%m-%d")
                else:
                    date = (d + datetime.timedelta(days=1)).strftime("%Y-%m-%d")
                mcms_info[date_type] = date
            elif date_type in mcms_info:
                mcms_info[date_type] = None
        # update mouse_info with mcms_info but prioritise mouse_info for conflicts
        mouse_info = dict(mcms_info, **mouse_info)

    # add the genealogy info, which is just [mouse_name]
    mouse_info["genealogy"] = [mouse_name]
    project_name = lookup_project(flexilims_session.project_id, PARAMETERS)
    mouse_info["path"] = str(Path(project_name) / mouse_name)
    if is_online:
        resp = update_entity(
            datatype="mouse",
            name=mouse_name,
            mode=conflicts,
            attributes=mouse_info,
            flexilims_session=flexilims_session,
        )
    else:
        resp = flexilims_session.post(
            datatype="mouse",
            name=mouse_name,
            attributes=mouse_info,
            strict_validation=False,
        )
    return resp


def add_experimental_session(
    date,
    flexilims_session,
    parent_name=None,
    parent_id=None,
    attributes=None,
    session_name=None,
    conflicts="abort",
):
    """Add a new session as a child entity of a mouse

    Args:
        date (str): date of the session. If `session_name` is not provided, will be
                    used as name
        flexilims_session (flexilims.Flexilims): flexilims session. Must contain project
            information.
        parent_name (str, optional): name of the parent, usually a mouse. Must exist on
            flexilims. Ignored and optional if parent_id is provided.
        parent_id (str, optional): hexadecimal id of the parent, usually a mouse. Must
            exist on flexilims. If provided, parent_name is ignored.
        attributes (dict, optional): dictionary of additional attributes
        session_name (str, optional): name of the session, usually in the shape
            `S20210420`.
        conflicts (str, optional): What to do if a session with that name already
            exists? Can be `skip`, `abort`, `update` or `overwrite` (see update_entity
            for detailed description)


    Returns:
        flexilims reply

    """

    if conflicts.lower() not in ("skip", "abort", "overwrite", "update"):
        raise AttributeError(
            "conflicts must be `skip`, `abort`, `overwrite` or `update`"
        )

    if parent_id is None:
        assert parent_name is not None, "Must provide either parent_name or parent_id"
        parent_df = get_entity(name=parent_name, flexilims_session=flexilims_session)
        parent_id = parent_df["id"]
    else:
        parent_df = get_entity(id=parent_id, flexilims_session=flexilims_session)

    if session_name is None:
        parsed_date = re.fullmatch(r"(\d\d\d\d)-(\d\d)-(\d\d)", date)
        if parsed_date:
            session_name = "S" + "".join(parsed_date.groups())
        else:
            session_name = "S%s" % date
            warnings.warn(
                "Cannot parse date `%s`. Session name will be: `%s`"
                % (date, session_name)
            )

    session_info = {"date": date}
    attributes = dict(attributes or {})
    if "genealogy" in attributes:
        warnings.warn(
            "Cannot set genealogy using attributes. Will be generated from parent",
            stacklevel=3,
        )

    attributes["genealogy"] = list(parent_df["genealogy"]) + [session_name]

    if ("date" in attributes) and (date != attributes["date"]):
        raise FlexilimsError(
            "Got two values for date: %s and %s" % (date, attributes["date"])
        )
    if "path" not in attributes:
        attributes["path"] = str(Path(parent_df.path) / session_name)
    session_info.update(attributes)
    session_full_name = "_".join(attributes["genealogy"])
    online_session = get_entity(
        datatype="session",
        name=session_full_name,
        flexilims_session=flexilims_session,
        format_reply=False,
    )
    if online_session is not None:
        if conflicts.lower() == "skip":
            print("A session named %s already exists" % session_full_name)
            return online_session
        elif conflicts.lower() == "abort":
            raise FlexilimsError(
                "A session named %s already exists" % session_full_name
            )
        else:
            resp = update_entity(
                datatype="session",
                name=session_full_name,
                id=online_session["id"],
                origin_id=parent_id,
                mode=conflicts,
                attributes=session_info,
                flexilims_session=flexilims_session,
            )
            return resp

    resp = flexilims_session.post(
        datatype="session",
        name=session_full_name,
        attributes=session_info,
        origin_id=parent_id,
        strict_validation=False,
    )
    return resp


def add_recording(
    session_id,
    recording_type,
    protocol,
    attributes=None,
    recording_name=None,
    conflicts="abort",
    flexilims_session=None,
    project_id=None,
):
    """Add a recording as a child of an experimental session

    Args:
        session_id (str): hexadecimal ID of the session. Must exist on flexilims
        recording_type (str): one of [two_photon, widefield, intrinsic, ephys,
            behaviour]
        protocol (str): experimental protocol (`retinotopy` for instance)
        attributes (dict):  dictionary of additional attributes (on top of protocol and
            recording_type)
        recording_name (str or None): name of the recording, usually in the shape
            `R152356`.
        conflicts (str): `skip`, `abort`, `update` or `overwrite` (see update_entity for
            detailed description)
        flexilims_session (:py:class:`flexilims.Flexilims`): flexilims session
        project_id (str): name of the project or hexadecimal project id (needed if
            session is not provided)

    Returns:
        flexilims reply

    """

    if flexilims_session is None:
        flexilims_session = get_flexilims_session(project_id)

    if conflicts.lower() not in ("skip", "abort", "overwrite", "update"):
        raise AttributeError(
            "conflicts must be `skip`, `abort`, `overwrite` or `update`"
        )

    parent_series = get_entity(flexilims_session=flexilims_session, id=session_id)
    if parent_series is None:
        raise FlexilimsError(f"Cannot find session with id `{session_id}`")
    recording_info = {"recording_type": recording_type, "protocol": protocol}

    if recording_name is None:
        recording_name = f"{protocol}_0"

    attributes = dict(attributes) if attributes is not None else {}
    if "path" not in attributes:
        attributes["path"] = str(Path(parent_series["path"]) / recording_name)
    if "genealogy" not in attributes:
        attributes["genealogy"] = list(parent_series["genealogy"]) + [recording_name]
    rec_full_name = "_".join(attributes["genealogy"])
    for key in recording_info.keys():
        if (key in attributes) and (attributes[key] != recording_info[key]):
            raise FlexilimsError(
                "Got two values for %s: "
                "`%s` and `%s`" % (key, attributes[key], recording_info[key])
            )
    recording_info.update(attributes)

    online_recording = get_entity(
        datatype="recording", name=rec_full_name, flexilims_session=flexilims_session
    )
    if online_recording is not None:
        if conflicts.lower() == "skip":
            print("A recording named %s already exists" % (rec_full_name))
            return online_recording
        elif conflicts.lower() == "abort":
            raise FlexilimsError("A recording named %s already exists" % rec_full_name)
        else:
            resp = update_entity(
                datatype="recording",
                name=rec_full_name,
                id=online_recording["id"],
                origin_id=session_id,
                mode=conflicts,
                attributes=recording_info,
                flexilims_session=flexilims_session,
            )
            return resp

    resp = flexilims_session.post(
        datatype="recording",
        name=rec_full_name,
        attributes=recording_info,
        origin_id=session_id,
        strict_validation=False,
    )
    return resp


def add_entity(
    datatype,
    name,
    origin_id=None,
    attributes=None,
    flexilims_session=None,
    project_id=None,
):
    """Add a new entity on flexilims. Name must be unique

    Args:
        datatype (str): flexilims type
        name (str): name on flexilims
        origin_id (str or None): hexadecimal id of the origin
        attributes (dict or None): attributes to update
        project_id (str): text name of the project
        flexilims_session (:py:class:`flexilims.Flexilims`): Flexylims session object

    Returns:
        flexilims reply

    """
    if attributes is None:
        attributes = {}
    assert (project_id is not None) or (flexilims_session is not None)
    if flexilims_session is None:
        flexilims_session = get_flexilims_session(project_id)

    try:
        rep = flexilims_session.post(
            datatype=datatype,
            name=name,
            attributes=attributes,
            origin_id=origin_id,
            strict_validation=False,
        )
    except OSError as err:
        if "already exist in the project " in err.args[0]:
            raise NameNotUniqueError(err.args[0])
        raise FlexilimsError(err.args[0])
    return rep


def add_sample(
    parent_id,
    attributes=None,
    sample_name=None,
    conflicts="skip",
    flexilims_session=None,
    project_id=None,
):
    """Add a sample as a child of a mouse or another sample

    Default conflict behaviour for samples is `skip`, as we will often add from
    the same sample multiple occasions.

    Args:
        parent_id (str): hexadecimal ID of the parent entity. Must exist on flexilims.
        attributes (dict): dictionary of additional attributes.
        sample_name (str or None): name of the sample.
        conflicts (str): `skip`, `abort`, `update` or `overwrite`: how to handle
                         conflicts.
        flexilims_session (:py:class:`flexilims.Flexilims`): flexilims session.
        project_id (str): name of the project or hexadecimal project id
            (required if session is not provided).

    Returns:
        flexilims reply

    """
    if flexilims_session is None:
        flexilims_session = get_flexilims_session(project_id)

    if conflicts.lower() not in ("skip", "abort", "update", "overwrite"):
        raise AttributeError(
            "conflicts must be `skip`, `abort`, `update` or `overwrite`"
        )
    attributes = dict(attributes) if attributes is not None else {}

    parent_df = get_entity(id=parent_id, flexilims_session=flexilims_session)
    if parent_df is None:
        raise FlexilimsError(f"Cannot find parent entity with id `{parent_id}`")
    genealogy = list(parent_df["genealogy"])

    if sample_name is None:
        sample_full_name = generate_name(
            "sample",
            "_".join(genealogy + ["sample_0"]),
            flexilims_session=flexilims_session,
        )
        sample_name = sample_full_name[len(parent_df["name"]) + 1 :]

    genealogy.append(sample_name)

    if "genealogy" in attributes:
        warnings.warn(
            "Cannot set genealogy in add_sample `attributes`. It will be "
            "generated from parent genealogy",
            stacklevel=3,
        )
    attributes["genealogy"] = genealogy
    sample_full_name = "_".join(genealogy)

    if "path" not in attributes:
        attributes["path"] = str(Path(parent_df["path"]) / sample_name)

    online_sample = get_entity(
        datatype="sample",
        name=sample_full_name,
        flexilims_session=flexilims_session,
        format_reply=False,
    )
    if online_sample is not None:
        if conflicts.lower() == "skip":
            print("A sample named %s already exists" % (sample_full_name))
            return online_sample
        elif conflicts.lower() == "abort":
            raise FlexilimsError("A sample named %s already exists" % sample_full_name)
        else:
            resp = update_entity(
                datatype="sample",
                name=sample_full_name,
                id=online_sample["id"],
                origin_id=parent_df["id"],
                mode=conflicts,
                attributes=attributes,
                flexilims_session=flexilims_session,
            )
            return resp

    resp = flexilims_session.post(
        datatype="sample",
        name=sample_full_name,
        attributes=attributes,
        origin_id=parent_df["id"],
        strict_validation=False,
    )
    return resp


def add_dataset(
    parent_id,
    dataset_type,
    created,
    path,
    is_raw="yes",
    project_id=None,
    flexilims_session=None,
    dataset_name=None,
    attributes=None,
    strict_validation=False,
    conflicts="append",
):
    """Add a dataset as a child of a recording, session, or sample

    Args:
        parent_id (str): hexadecimal ID of the parent (session or recording)
        dataset_type (str): dataset_type, must be a type define in the config file
        created (str): date of creation as text, usually in this format:
            '2021-05-24 14:56:41'
        path (str): path to the data relative to the project folder
        is_raw (str): `yes` or `no`, used to find the root directory
        project_id (str): hexadecimal ID or name of the project
        flexilims_session (:py:class:`flexilims.Flexilims`): authentication
            session for flexilims
        dataset_name (str): name of the dataset, will be autogenerated if not provided
        attributes (dict): optional attributes
        strict_validation (bool): default False, if True, only attributes in lab
            settings are allowed
        conflicts (str): `abort`, `skip`, `append`, `overwrite`, `update`, what to do
                         if a dataset with this name already exists? `abort` to crash,
                         `skip` to ignore and return the online version, `append` to
                         increment name and create a new dataset. `overwrite` will
                         set all existing attributes to None before updating, `update`
                         will update without clearing pre-existing attributes

    Returns:
        the flexilims response

    """
    if parent_id is None:
        raise AttributeError("`parent_id` must be provided to add dataset.")
    if flexilims_session is None:
        flexilims_session = get_flexilims_session(project_id)
    valid_conflicts = ("abort", "skip", "append", "overwrite", "update")
    if conflicts.lower() not in valid_conflicts:
        raise AttributeError("`conflicts` must be in [%s]" % ", ".join(valid_conflicts))

    parent = get_entity(flexilims_session=flexilims_session, id=parent_id)
    if parent is None:
        raise FlexilimsError(f"Cannot find parent entity with id `{parent_id}`")

    if dataset_name is None:
        dataset_name = f"{dataset_type}_0"

    dataset_info = {
        "dataset_type": dataset_type,
        "created": created,
        "path": path,
        "is_raw": is_raw,
        "genealogy": list(parent["genealogy"]),
    }
    reserved_attributes = ["dataset_type", "created", "path", "is_raw", "genealogy"]
    if attributes is not None:
        for attribute in attributes:
            assert attribute not in reserved_attributes
            dataset_info[attribute] = attributes[attribute]

    if conflicts.lower() == "append":
        parent_prefix = "_".join(dataset_info["genealogy"]) + "_"
        dataset_full_name = generate_name(
            "dataset",
            parent_prefix + dataset_name,
            flexilims_session=flexilims_session,
        )
        dataset_name = dataset_full_name[len(parent_prefix) :]
        dataset_info["genealogy"].append(dataset_name)
    else:
        dataset_info["genealogy"].append(dataset_name)
        dataset_full_name = "_".join(dataset_info["genealogy"])
        online_version = get_entity(
            "dataset", name=dataset_full_name, flexilims_session=flexilims_session
        )
        if online_version is not None:
            if conflicts.lower() == "abort":
                raise FlexilimsError(
                    "A dataset named %s already exists" % dataset_full_name
                )
            elif conflicts.lower() == "skip":
                print("A dataset named %s already exists" % dataset_full_name)
                return online_version
            else:
                resp = update_entity(
                    datatype="dataset",
                    name=dataset_full_name,
                    id=online_version["id"],
                    origin_id=parent_id,
                    mode=conflicts,
                    attributes=dataset_info,
                    flexilims_session=flexilims_session,
                )
                return resp

    resp = flexilims_session.post(
        datatype="dataset",
        name=dataset_full_name,
        origin_id=parent_id,
        attributes=dataset_info,
        strict_validation=strict_validation,
    )
    return resp


def update_entity(
    datatype,
    name=None,
    id=None,
    origin_id=None,
    mode="overwrite",
    attributes=None,
    flexilims_session=None,
    project_id=None,
):
    """Update one entity identified with its datatype and name or id

    Args:
        datatype (str): flexilims type
        name (str or None): name on flexilims
        id (str or None): id of the entity on flexilims
        origin_id (str or None): hexadecimal id of the origin
        mode (str): what to do with attributes that are not explicitly specified.

            `overwrite`
                (default) all attributes that already exist on flexilims but are not
                specified in the function call are set to 'null'.
            `update`
                update the attributes given in this call and do not change the
                others.

        attributes (dict or None): attributes to update
        project_id (str): text name of the project
        flexilims_session (:py:class:`flexilims.Flexilims`): Flexylims session object

    Returns:
        flexilims reply

    """
    if attributes is None:
        attributes = {}
    assert (name is not None) or (id is not None)
    assert (project_id is not None) or (flexilims_session is not None)
    if flexilims_session is None:
        flexilims_session = get_flexilims_session(project_id)
    entity = get_entity(
        datatype=datatype,
        name=name,
        id=id,
        flexilims_session=flexilims_session,
        format_reply=False,
    )
    if entity is None:
        err_msg = "Cannot find an entity of type `%s` named `%s`" % (datatype, name)
        raise FlexilimsError(err_msg)
    if mode.lower() == "overwrite":
        full_attributes = {k: None for k in entity["attributes"].keys()}
        full_attributes.update(attributes)
    elif mode.lower() == "update":
        full_attributes = attributes.copy()
    else:
        raise AttributeError("`mode` must be `overwrite` or `update`")
    if id is None:
        id = entity["id"]
    for attr in list(full_attributes.keys()):
        if attr in entity:
            warnings.warn("Attribute `%s` is a flexilims reserved keyword" % attr)
            del full_attributes[attr]
    rep = flexilims_session.update_one(
        id=id,
        datatype=datatype,
        origin_id=origin_id,
        name=None,
        attributes=full_attributes,
        strict_validation=False,
    )
    return rep


def get_entities(
    datatype,
    query_key=None,
    query_value=None,
    project_id=None,
    flexilims_session=None,
    name=None,
    origin_id=None,
    id=None,
    format_reply=True,
):
    """
    Get entities of a given type and format results.

    Entities can be filtered by name, id, origin, or attribute (using the
    `query_key` / `query_value` arguments).

    Args:
        datatype (str): type of Flexylims entity to fetch, e.g. 'mouse', 'session',
            'recording', or 'dataset'. This is the only mandatory argument.
        query_key (str): attribute to filter by.
        query_value (str): attribute value to select
        project_id (str): text name of the project. Either `project_id` or
            `flexilims_session` must be provided.
        flexilims_session (:py:class:`flexilims.Flexilims`): Flexylims session
            object. This is preferred to providing `project_id` as it avoids
            creating new authentication tokens.
        name (str): filter by name
        origin_id (str): filter by origin / parent
        id (str): filter by hexadecimal id
        format_reply (bool): (default True) whether to format the reply into a
            `Dataframe`. If this is set to false, a list of dictionaries will be
            returned instead.

    Returns:
        :py:class:`pandas.DataFrame`: containing all matching entities

    """
    # assert (project_id is not None) or (flexilims_session is not None)
    if flexilims_session is None:
        flexilims_session = get_flexilims_session(project_id)
    results = flexilims_session.get(
        datatype,
        query_key=query_key,
        query_value=query_value,
        name=name,
        origin_id=origin_id,
        id=id,
    )
    if not format_reply:
        return results
    results = format_results(results)
    if len(results):
        results = results.set_index("name", drop=False)
    return results


def get_entity(
    datatype=None,
    query_key=None,
    query_value=None,
    project_id=None,
    flexilims_session=None,
    name=None,
    origin_id=None,
    id=None,
    format_reply=True,
):
    """
    Get one entity and format result.

    Calls :py:meth:`flexiznam.main.get_entities` but expects only one result and
    returns a :py:class:`pandas.Series` instead of a :py:class:`pandas.DataFrame`.
    If multiple entities on the database match the query, raise a
    :py:class:`flexiznam.errors.NameNotUniqueError`, if nothing matches returns `None`.

    For best performance, provide the `id` of the entity and/or the `datatype`.
    Args:
        datatype (str): type of Flexylims entity to fetch, e.g. 'mouse', 'session',
            'recording', or 'dataset'. If None, will iterate on all datatype until the
            entity is found.
        query_key (str): attribute to filter by.
        query_value (str): attribute value to select
        project_id (str): text name of the project. Either `project_id` or
            `flexilims_session` must be provided.
        flexilims_session (:py:class:`flexilims.Flexilims`): Flexylims session
            object. This is preferred to providing `project_id` as it avoids
            creating new authentication tokens.
        name (str): filter by name
        origin_id (str): filter by origin / parent
        id (str): filter by hexadecimal id
        format_reply (bool): (default True) whether to format the reply into a
            `Dataframe`. If this is set to false, a list of dictionaries will be
            returned instead.

    Returns:
        :py:class:`pandas.Series`: containing the entity or dictionary if
        format_reply is False

    """

    if (datatype is None) and (name is None):
        # datatype is not specify, try everything
        args = [
            datatype,
            query_key,
            query_value,
            project_id,
            flexilims_session,
            name,
            origin_id,
            id,
            format_reply,
        ]
        for dt in ("mouse", "session", "sample", "recording", "dataset"):
            args[0] = dt
            entity = get_entity(*args)
            if entity is not None:
                return entity
        return None

    entity = get_entities(
        datatype=datatype,
        query_key=query_key,
        query_value=query_value,
        project_id=project_id,
        flexilims_session=flexilims_session,
        name=name,
        origin_id=origin_id,
        id=id,
        format_reply=format_reply,
    )
    if not len(entity):
        return None
    if len(entity) != 1:
        raise NameNotUniqueError("Found %d entities, not 1" % len(entity))
    if format_reply:
        return entity.iloc[0]
    return entity[0]


def get_datatype(name=None, id=None, project_id=None, flexilims_session=None):
    """Query Flexilims by name or id and return the entity's datatype.

    Args:
        name (str): (optional, if `id` is provided) name of the entity
        id (str): (optional, if `name` is provided) hexadecimal id of the entity
        project_id (str): (optional, if `flexilims_session` is provided)
            text name of the project
        flexilims_session (:py:class:`flexilims.Flexilims`): (optional, if
            `project_id` is provided) Flexylims session object

    Returns:
        str or None: datatype of the matching entity, or ``None`` if not found.

    """
    assert (project_id is not None) or (flexilims_session is not None)
    assert (name is not None) or (id is not None)
    if flexilims_session is None:
        flexilims_session = get_flexilims_session(project_id)
    resp = get_entity(
        datatype=None, name=name, id=id, flexilims_session=flexilims_session
    )
    if resp is None:
        return None
    return resp.get("type", None)


def get_id(name, datatype=None, project_id=None, flexilims_session=None):
    """Get database ID for entity by name"""
    assert (project_id is not None) or (flexilims_session is not None)
    if flexilims_session is None:
        flexilims_session = get_flexilims_session(project_id)

    entity = get_entity(
        datatype=datatype, flexilims_session=flexilims_session, name=name
    )
    if entity is None:
        raise FlexilimsError("Cannot find entity named `%s`" % name)
    return entity["id"]


def get_path(name, datatype="dataset", project_id=None, flexilims_session=None):
    """Get path for entity by name

    Parameters
    ----------
    name (str): name of the entity on flexilims
    datatype (str): datatype, 'mouse' or 'dataset' for instance
    project_id (str): hexadecimal project id
    flexilims_session (flm.Session): flexilims session object

    Returns
    -------
    path (str): path to the entity

    """
    assert (project_id is not None) or (flexilims_session is not None)
    if flexilims_session is None:
        flexilims_session = get_flexilims_session(project_id)

    entity = get_entity(
        datatype=datatype, flexilims_session=flexilims_session, name=name
    )
    return entity["path"]


def get_experimental_sessions(project_id=None, flexilims_session=None, mouse=None):
    """Get all sessions from a given mouse"""
    assert (project_id is not None) or (flexilims_session is not None)
    if flexilims_session is None:
        flexilims_session = get_flexilims_session(project_id)

    expts = format_results(flexilims_session.get(datatype="session"))

    if mouse is None:
        return expts
    else:
        mouse_id = get_id(mouse, flexilims_session=flexilims_session)
        return expts[expts["origin_id"] == mouse_id]


def get_children(
    parent_id=None,
    parent_name=None,
    children_datatype=None,
    project_id=None,
    flexilims_session=None,
    filter=None,
):
    """
    Get all entries belonging to a particular parent entity

    Args:
        parent_id (str): hexadecimal id of the parent entity
        parent_name (str): name of the parent entity.
        children_datatype (str or None): type of child entities to fetch (return all
                                         types if None)
        project_id (str): text name of the project
        flexilims_session (:py:class:`flexilims.Flexilims`): Flexylims session object
        filter (dict, None): filter to apply to the extra_attributes of the children

    Returns:
        DataFrame: containing all the relevant child entities

    """
    assert (project_id is not None) or (flexilims_session is not None)
    if flexilims_session is None:
        flexilims_session = get_flexilims_session(project_id)
    if parent_id is None:
        assert parent_name is not None, "Must provide either parent_id or parent_name"
        parent_id = get_id(parent_name, flexilims_session=flexilims_session)
    results = format_results(
        flexilims_session.get_children(parent_id), return_list=True
    )
    if not len(results):
        return pd.DataFrame(results)
    if children_datatype is not None:
        results = [r for r in results if r["type"] == children_datatype]
    if filter is not None:
        for key, value in filter.items():
            results = [r for r in results if key in r]
            results = [
                r
                for r in results
                if r[key] == value or (value is None and r[key] is None)
            ]

    results = pd.DataFrame(results)
    if len(results):
        results = results.set_index("name", drop=False)
    return results


def get_datasets_recursively(
    origin_id=None,
    origin_name=None,
    origin_series=None,
    dataset_type=None,
    filter_datasets=None,
    exclude_datasets=None,
    parent_type=None,
    filter_parents=None,
    return_paths=False,
    project_id=None,
    flexilims_session=None,
    _output=None,
):
    """Get datasets recursively from a parent entity

    For example, this is useful if you want to retrieve paths to all *scanimage*
    datasets associated with a given session.

    Args:
        origin_id (str): hexadecimal ID of the origin session. Not required if
            origin_name is provided.
        origin_name (str): text name of the origin session. Not required if origin_id
            is provided.
        origin_series (pandas.Series): series of the origin session. Not required if
            origin_id or origin_name is provided.
        dataset_type (str): type of the dataseet to filter by. If `None`,
            will return all datasets.
        filter_datasets (dict): dictionary of key-value pairs to filter datasets by.
        exclude_datasets (dict): dictionary of key-value pairs to exclude datasets by.
        parent_type (str): type of the parent entity. If `None`, will return all
        filter_parents (dict): dictionary of key-value pairs to filter parents by.
        return_paths (bool): if True, return a list of paths
        project_id (str): text name of the project. Not required if
            `flexilims_session` is provided.
        flexilims_session (:py:class:`flexilims.Flexilims`): Flexylims session object
        _output (list): internal argument used for recursion.

    Returns:
        dict: Dictionary with direct parent id as keys and lists of associated
            datasets, or dataset paths as values
    """
    if flexilims_session is None:
        assert project_id is not None, (
            "Must provide either project_id or flexilims_session"
        )
        flexilims_session = get_flexilims_session(project_id)

    if origin_series is None:
        if origin_id is None:
            origin_id = get_id(origin_name, flexilims_session=flexilims_session)
        origin_series = get_entity(id=origin_id, flexilims_session=flexilims_session)
        if origin_series is None:
            raise FlexilimsError(f"Cannot find entity with id `{origin_id}`")
    else:
        origin_id = origin_series["id"]
    origin_is_valid = True

    # initialize output if first call
    if _output is None:
        _output = {}

    # Before adding the datasets of this level, check if the parent is valid
    if (parent_type is not None) and (origin_series["type"] != parent_type):
        origin_is_valid = False
    if filter_parents is not None:
        for key, value in filter_parents.items():
            if origin_series.get(key, None) != value:
                origin_is_valid = False

    if origin_is_valid:
        ds = get_datasets(
            origin_id=origin_id,
            dataset_type=dataset_type,
            project_id=project_id,
            flexilims_session=flexilims_session,
            return_paths=return_paths,
            filter_datasets=filter_datasets,
            exclude_datasets=exclude_datasets,
        )
        # add only if there are datasets
        if len(ds):
            _output[origin_id] = ds

    # now recurse on children
    children = get_children(
        parent_id=origin_id,
        parent_name=origin_name,
        flexilims_session=flexilims_session,
    )
    for _, child in children.iterrows():
        if child.type == "dataset":
            continue
        get_datasets_recursively(
            origin_series=child,
            dataset_type=dataset_type,
            project_id=project_id,
            flexilims_session=flexilims_session,
            return_paths=return_paths,
            filter_datasets=filter_datasets,
            exclude_datasets=exclude_datasets,
            parent_type=parent_type,
            filter_parents=filter_parents,
            _output=_output,
        )
    return _output


def get_datasets(
    origin_id=None,
    origin_name=None,
    dataset_type=None,
    project_id=None,
    flexilims_session=None,
    filter_datasets=None,
    exclude_datasets=None,
    allow_multiple=True,
    return_paths=False,
    return_dataseries=False,
):
    """
    Args:
        origin_id (str): hexadecimal ID of the origin session. Not required if
            origin_name is provided.
        origin_name (str): text name of the origin session. Not required if origin_id
            is provided.
        dataset_type (str): type of the dataseet to filter by. If `None`,
            will return all datasets.
        project_id (str): text name of the project. Not required if
            `flexilims_session` is provided.
        flexilims_session (:py:class:`flexilims.Flexilims`): Flexylims session object
        filter_datasets (dict): dictionary of key-value pairs to filter datasets by.
        exclude_datasets (dict): dictionary of key-value pairs to exclude datasets by.
            This acts as inverse filter.
        allow_multiple (bool): if True, allow multiple datasets to be returned,
            otherwise ensure that only one dataset exists online and return it.
        return_paths (bool): if True, return a list of paths
        return_dataseries (bool): if True, a dataframe or a dataseries



    """
    assert (project_id is not None) or (flexilims_session is not None)
    if flexilims_session is None:
        flexilims_session = get_flexilims_session(project_id)
    else:
        project_id = lookup_project(flexilims_session.project_id, PARAMETERS)

    if origin_id is None:
        assert origin_name is not None, "Must provide either origin_id or origin_name"
    if filter_datasets is None:
        filter_datasets = {}
    if dataset_type is not None:
        filter_datasets.update({"dataset_type": dataset_type})

    datasets = get_children(
        parent_id=origin_id,
        parent_name=origin_name,
        children_datatype="dataset",
        flexilims_session=flexilims_session,
        filter=filter_datasets,
    )

    if exclude_datasets is not None:
        keep_dataset = pd.Series(True, index=datasets.index)
        for key, value in exclude_datasets.items():
            if key not in datasets.columns:
                continue
            keep_dataset &= datasets[key] != value
        datasets = datasets[keep_dataset]

    if return_dataseries:
        result = datasets
    else:
        result = [
            flexiznam.Dataset.from_dataseries(
                dataseries=ds, flexilims_session=flexilims_session
            )
            for _, ds in datasets.iterrows()
        ]
        if return_paths:
            result = [ds.path_full for ds in result]

    if not allow_multiple:
        assert len(result) <= 1, f"Found {len(result)} datasets. Expected 1."
        if len(result) == 0:
            return None
        return cast(pd.DataFrame, result).iloc[0] if return_dataseries else result[0]
    return result


def generate_name(datatype, name, flexilims_session=None, project_id=None):
    """
    Generate a number for incrementally increasing the numeric suffix

    """
    assert (project_id is not None) or (flexilims_session is not None)
    if flexilims_session is None:
        flexilims_session = get_flexilims_session(project_id)
    parts = name.split("_")
    if not parts[-1].isnumeric():
        root = name + "_"
        suffix = 0
    else:
        root = "_".join(parts[:-1])
        if root:
            root += "_"
            suffix = int(parts[-1])
        else:
            root = parts[-1] + "_"
            suffix = 0
    while (
        get_entity(
            datatype, name="%s%s" % (root, suffix), flexilims_session=flexilims_session
        )
        is not None
    ):
        suffix += 1
    name = "%s%s" % (root, suffix)
    return name


def format_results(results, return_list=False):
    """Make request output a nice DataFrame

    This will crash if any attribute is also present in the flexilims reply,
    i.e. if an attribute is named:
    'id', 'type', 'name', 'incrementalId', 'incrementalIdGroupLevel', 'createdBy',
    'dateCreated', 'dateUpdated', 'origin_id', 'objects', 'customEntities', or 'project'

    Args:
        results (:obj:`list` of :obj:`dict`): Flexilims reply
        return_list (bool): if True, return a list of dicts instead of a DataFrame

    Returns:
        :py:class:`pandas.DataFrame`: Reply formatted as a DataFrame

    """
    for result in results:
        for attr_name, attr_value in result["attributes"].items():
            if attr_name in result:
                warnings.warn("An entity should not have %s as attribute" % attr_name)
            else:
                result[attr_name] = attr_value
        result.pop("attributes")
    if return_list:
        return results
    return pd.DataFrame(results)


def delete_recursively(source_id, flexilims_session, do_it=False):
    """Delete an entity and all its children recursively

    Args:
        source_id (str): hexadecimal ID of the entity to delete
        flexilims_session (:py:class:`flexilims.Flexilims`): Flexylims session object
        do_it (bool): if True, will actually delete the entities

    Returns:
        list: hexadecimal IDs of the entities to delete

    """
    to_delete = [source_id]

    def _get_children(parent_id):
        children = get_children(
            parent_id=parent_id, flexilims_session=flexilims_session
        )
        for _, child in children.iterrows():
            to_delete.append(child["id"])
            if child["type"] != "dataset":
                _get_children(child["id"])

    _get_children(source_id)
    if do_it:
        for child_id in to_delete:
            flexilims_session.delete(child_id)
    return to_delete
