from pathlib import Path

import pandas as pd
import pytest
import yaml

from flexiznam.camp import sync_data


def test_create_yaml_writes_generated_structure(monkeypatch, tmp_path):
    source = tmp_path / "session"
    source.mkdir()
    target = tmp_path / "acquisition.yml"
    generated = {"project": "project", "children": {"session": {}}}
    monkeypatch.setattr(sync_data, "create_yaml_dict", lambda *_, **__: generated)

    sync_data.create_yaml(source, "project", "origin", target)

    assert yaml.safe_load(target.read_text()) == generated
    monkeypatch.setattr("builtins.input", lambda _: "no")
    with pytest.raises(FileExistsError, match="overwrite"):
        sync_data.create_yaml(source, "project", "origin", target)


def test_create_yaml_dict_uses_origin_and_formats_output(monkeypatch, tmp_path):
    session_folder = tmp_path / "session"
    session_folder.mkdir()
    origin = pd.Series({"genealogy": ["mouse", "session"]})
    captured = {}
    monkeypatch.setattr(sync_data.flz, "get_flexilims_session", lambda **_: "session")
    monkeypatch.setattr(sync_data.flz, "get_entity", lambda **_: origin)
    monkeypatch.setattr(
        sync_data,
        "_create_yaml_dict",
        lambda **kwargs: captured.update(kwargs) or {"recording": {}},
    )

    result = sync_data.create_yaml_dict(session_folder, "project", "origin")

    assert result == {
        "root_folder": str(tmp_path),
        "origin_name": "origin",
        "children": {"recording": {}},
        "project": "project",
    }
    assert captured["genealogy"] == ["mouse", "session"]
    assert captured["level_folder"] == session_folder


def test_parse_yaml_uses_yaml_metadata_and_checks_result(monkeypatch, tmp_path):
    root = tmp_path / "raw"
    session_folder = root / "session"
    session_folder.mkdir(parents=True)
    source = {
        "root_folder": str(root),
        "origin_name": "origin",
        "project": "project",
        "children": {"session": {}},
    }
    origin = pd.Series({"genealogy": ["mouse", "session"]})
    captured = {}
    monkeypatch.setattr(sync_data.flz, "get_flexilims_session", lambda **_: "session")
    monkeypatch.setattr(sync_data.flz, "get_entity", lambda **_: origin)
    monkeypatch.setattr(
        sync_data,
        "_create_yaml_dict",
        lambda **kwargs: captured.update(kwargs) or {"session": {"datasets": []}},
    )
    monkeypatch.setattr(sync_data, "check_yaml_validity", lambda *args: (args[0], []))

    result = sync_data.parse_yaml(source)

    assert result["root_folder"] == str(root)
    assert result["children"] == {"session": {"datasets": []}}
    assert captured["only_datasets"] is True
    assert captured["level_folder"] == session_folder


def test_check_yaml_validity_checks_metadata_and_descendants(monkeypatch):
    yaml_data = {
        "root_folder": "/raw",
        "origin_name": "origin",
        "project": "project",
        "children": {"session": {}},
    }
    origin = pd.Series({"genealogy": ["mouse", "session"]})
    monkeypatch.setattr(sync_data.flz, "get_flexilims_session", lambda **_: "session")
    monkeypatch.setattr(sync_data.flz, "get_entity", lambda **_: origin)
    monkeypatch.setattr(
        sync_data, "_check_recursively", lambda children, **kwargs: [kwargs]
    )

    result, errors = sync_data.check_yaml_validity(
        yaml_data,
        root_folder=Path("/raw"),
        origin_name="origin",
        project="project",
    )

    assert result is yaml_data
    assert errors[0]["origin_genealogy"] == ["mouse", "session"]
    with pytest.raises(AssertionError, match="project is"):
        sync_data.check_yaml_validity(yaml_data, project="other")


def test_create_yaml_dict_only_datasets_is_recursive(monkeypatch, tmp_path):
    sess = tmp_path / "proj" / "mouse1" / "S20240101"
    (sess / "R182758_Proto" / "sub").mkdir(parents=True)
    monkeypatch.setattr(
        sync_data.Dataset, "from_folder", classmethod(lambda cls, *_, **__: {})
    )

    # only_datasets=True should NOT create levels for nested folders
    top = {
        "S20240101": {
            "type": "session",
            "children": {"R182758_Proto": {"type": "recording"}},
        }
    }
    sync_data._create_yaml_dict(
        sess,
        project="proj",
        genealogy=("mouse1",),
        format_yaml=True,
        parent_dict=top,
        only_datasets=True,
    )
    assert "sub" not in top["S20240101"]["children"]["R182758_Proto"]["children"]


def test_create_yaml_dict_recording_and_session_regexes(monkeypatch, tmp_path):
    sess = tmp_path / "proj" / "mouse1" / "S20240101"
    for name in ("R182758_Proto", "R182758", "Retina", "S"):
        (sess / name).mkdir(parents=True)
    monkeypatch.setattr(
        sync_data.Dataset, "from_folder", classmethod(lambda cls, *_, **__: {})
    )

    full = {}
    sync_data._create_yaml_dict(
        sess,
        project="proj",
        genealogy=("mouse1",),
        format_yaml=True,
        parent_dict=full,
        only_datasets=False,
    )
    children = full["S20240101"]["children"]
    assert children["R182758_Proto"]["type"] == "recording"
    assert children["R182758_Proto"]["protocol"] == "Proto"
    assert children["R182758"]["type"] == "recording"
    assert children["R182758"]["protocol"] == "XXERRORXX PROTOCOL NOT SPECIFIED"
    assert children["Retina"]["type"] == "sample"
    assert children["S"]["type"] == "sample"


def _create_bonsai_level(
    monkeypatch, tmp_path, level_folder, link_project=False, ds_subpath="."
):
    """Run _create_yaml_dict on a recording folder containing one bonsai dataset"""
    if link_project:
        # project folder is a symlink to a folder with another name
        (tmp_path / "storage" / "real_name").mkdir(parents=True)
        (tmp_path / "proj").symlink_to(tmp_path / "storage" / "real_name")
    rec = tmp_path / "proj" / "mouse1" / "S20240101" / "R182758_Proto"
    rec.mkdir(parents=True)
    monkeypatch.chdir(rec.parent)

    from flexiznam.schema.bonsai_data import BonsaiData

    monkeypatch.setattr(
        sync_data.flz,
        "PARAMETERS",
        {
            "project_ids": {"proj": "a" * 24},
            "data_root": {"raw": str(tmp_path), "processed": str(tmp_path)},
            "project_paths": {},
            "dataset_types": ["bonsai"],
            "enforce_dataset_types": False,
        },
    )
    # from_folder builds the dataset path from the folder it is given
    ds = BonsaiData(
        path=Path(level_folder) / ds_subpath,
        is_raw=True,
        genealogy=("R182758_Proto", "wf"),
        extra_attributes={"file": "wf.bonsai"},
        project="proj",
    )
    monkeypatch.setattr(
        sync_data.Dataset,
        "from_folder",
        classmethod(lambda cls, *_, **__: {"wf": ds}),
    )

    out = {}
    sync_data._create_yaml_dict(
        Path(level_folder),
        project="proj",
        genealogy=("mouse1", "S20240101"),
        format_yaml=True,
        parent_dict=out,
    )
    return out["R182758_Proto"]["children"]["wf"]


def test_create_yaml_dict_dataset_path_from_relative_folder(monkeypatch, tmp_path):
    # relative folder, as given by `flexiznam create-yaml -s R182758_Proto`
    ds_yaml = _create_bonsai_level(monkeypatch, tmp_path, "R182758_Proto")
    assert ds_yaml["path"] == "proj/mouse1/S20240101/R182758_Proto"


def test_create_yaml_dict_dataset_path_keeps_symlinks(monkeypatch, tmp_path):
    rec = tmp_path / "proj" / "mouse1" / "S20240101" / "R182758_Proto"
    ds_yaml = _create_bonsai_level(monkeypatch, tmp_path, rec, link_project=True)
    assert ds_yaml["path"] == "proj/mouse1/S20240101/R182758_Proto"


def test_create_yaml_dict_dataset_path_to_file_in_folder(monkeypatch, tmp_path):
    # e.g. sequencing datasets point to a file inside the folder
    ds_yaml = _create_bonsai_level(
        monkeypatch, tmp_path, "R182758_Proto", ds_subpath="sample.fastq.gz"
    )
    assert ds_yaml["path"] == "proj/mouse1/S20240101/R182758_Proto/sample.fastq.gz"


def test_create_yaml_dict_dataset_yaml_has_no_project(monkeypatch, tmp_path):
    rec = tmp_path / "proj" / "mouse1" / "S20240101" / "R182758_Proto"
    ds_yaml = _create_bonsai_level(monkeypatch, tmp_path, rec)
    assert ds_yaml["path"] == "proj/mouse1/S20240101/R182758_Proto"
    assert "project" not in ds_yaml


def test_parse_yaml_accepts_str_root_and_validates_out(monkeypatch, tmp_path):
    root = tmp_path / "raw"
    (root / "S20240101").mkdir(parents=True)
    source = {
        "root_folder": str(tmp_path / "old"),
        "origin_name": "mouse1",
        "project": "proj",
        "children": {"S20240101": {"type": "session"}},
    }
    origin = pd.Series({"genealogy": ["mouse1"]})
    monkeypatch.setattr(sync_data.flz, "get_flexilims_session", lambda **_: "sess")
    monkeypatch.setattr(sync_data.flz, "get_entity", lambda **_: origin)
    monkeypatch.setattr(
        sync_data.Dataset, "from_folder", classmethod(lambda cls, *_, **__: {})
    )

    with pytest.raises(FileNotFoundError):
        sync_data.parse_yaml(source, root_folder=str(tmp_path / "does_not_exist"))

    parsed = sync_data.parse_yaml(source, root_folder=str(root))
    assert parsed["root_folder"] == str(root)
    # a root_folder different from the one in the yaml must not fail validation
    parsed = sync_data.parse_yaml(source, root_folder=root)
    assert parsed["root_folder"] == str(root)


def test_upload_yaml_rejects_yaml_with_errors(monkeypatch):
    from flexiznam.errors import SyncYmlError

    # must fail before any flexilims call
    class NoFlexilims(Exception):
        pass

    def no_flexilims(**_):
        raise NoFlexilims()

    monkeypatch.setattr(sync_data.flz, "get_flexilims_session", no_flexilims)
    monkeypatch.setattr(sync_data.flz, "get_entity", no_flexilims)

    def upload(children):
        sync_data.upload_yaml(
            {"project": "proj", "origin_name": "mouse1", "children": children}
        )

    # error key, even without XXERRORXX value
    with pytest.raises(SyncYmlError, match="still contains errors") as err:
        upload({"S1": {"type": "session", "PATH_ERROR": ""}})
    assert "S1 > PATH_ERROR" in str(err.value)
    # XXERRORXX value in a nested level
    with pytest.raises(SyncYmlError) as err:
        upload(
            {
                "S1": {
                    "type": "session",
                    "children": {
                        "R1": {
                            "type": "recording",
                            "protocol": "XXERRORXX PROTOCOL NOT SPECIFIED",
                        }
                    },
                }
            }
        )
    assert "S1 > children > R1 > protocol" in str(err.value)
    # XXERRORXX value in a list
    with pytest.raises(SyncYmlError) as err:
        upload({"S1": {"type": "session", "genealogy": ["mouse1", "XXERRORXX"]}})
    assert "S1 > genealogy > 1" in str(err.value)
    # a clean yaml goes on to flexilims
    with pytest.raises(NoFlexilims):
        upload({"S1": {"type": "session", "genealogy": ["mouse1", "S1"]}})


def test_upload_yaml_rejects_unknown_type(monkeypatch):
    origin = pd.Series({"id": "m1"})
    added_samples = []
    monkeypatch.setattr(sync_data.flz, "get_flexilims_session", lambda **_: "sess")
    monkeypatch.setattr(sync_data.flz, "get_entity", lambda **_: origin)
    monkeypatch.setattr(
        sync_data.flz,
        "add_experimental_session",
        lambda **_: pd.Series({"id": "s1"}),
    )
    monkeypatch.setattr(
        sync_data.flz, "add_sample", lambda **kw: added_samples.append(kw)
    )
    with pytest.raises(ValueError, match="Unknown entity type `typo` for `X`"):
        sync_data.upload_yaml(
            {
                "project": "proj",
                "origin_name": "mouse1",
                "children": {
                    "S20240101": {"type": "session"},
                    "X": {"type": "typo", "children": {"sub": {"type": "sample"}}},
                },
            }
        )
    # children of X must not be uploaded under the previous sibling
    assert added_samples == []


def _check_yaml_children(monkeypatch, tmp_path, dataset=None):
    """Session > recording > bonsai dataset yaml children, with data on disk"""
    raw_root = tmp_path / "raw"
    ds_folder = raw_root / "proj" / "mouse1" / "S20240101" / "R182758_Proto"
    ds_folder.mkdir(parents=True)
    (ds_folder / "wf.bonsai").touch()
    params = {
        "project_ids": {"proj": "a" * 24},
        "data_root": {"raw": str(raw_root), "processed": str(raw_root)},
        "project_paths": {},
        "dataset_types": ["bonsai"],
        "enforce_dataset_types": False,
    }
    import flexiznam.main as main_mod
    import flexiznam.schema.datasets as ds_mod

    monkeypatch.setattr(sync_data.flz, "PARAMETERS", params)
    monkeypatch.setattr(ds_mod, "PARAMETERS", params)
    monkeypatch.setattr(main_mod, "PARAMETERS", params)
    # root_folder for _check_recursively contains the session folder
    (tmp_path / "mouse1" / "S20240101" / "R182758_Proto").mkdir(parents=True)
    if dataset is None:
        dataset = {
            "type": "dataset",
            "dataset_type": "bonsai",
            "is_raw": "yes",
            "path": "proj/mouse1/S20240101/R182758_Proto",
            "genealogy": ["mouse1", "S20240101", "R182758_Proto", "wf"],
            "extra_attributes": {"file": "wf.bonsai"},
        }
    return {
        "S20240101": {
            "type": "session",
            "genealogy": ["mouse1", "S20240101"],
            "children": {
                "R182758_Proto": {
                    "type": "recording",
                    "genealogy": ["mouse1", "S20240101", "R182758_Proto"],
                    "children": {"wf": dataset},
                }
            },
        }
    }


def _check(children, tmp_path, **kwargs):
    return sync_data._check_recursively(
        children,
        origin_genealogy=["mouse1"],
        root_folder=tmp_path / "mouse1",
        project="proj",
        genealogy=[],
        **kwargs,
    )


def test_check_recursively_clears_previous_errors(monkeypatch, tmp_path):
    children = _check_yaml_children(monkeypatch, tmp_path)
    session = children["S20240101"]
    dataset = session["children"]["R182758_Proto"]["children"]["wf"]
    # errors from a previous check, that have since been fixed
    session["PATH_ERROR"] = "XXERRORXX folder does not exist"
    dataset["GENEALOGY_ERROR"] = "XXERRORXX genealogy is not correct"
    assert _check(children, tmp_path) == {}
    assert "PATH_ERROR" not in session
    assert "GENEALOGY_ERROR" not in dataset


def test_check_recursively_reports_invalid_datasets(monkeypatch, tmp_path):
    children = _check_yaml_children(monkeypatch, tmp_path)
    recording = children["S20240101"]["children"]["R182758_Proto"]
    dataset = recording["children"]["wf"]
    assert _check(children, tmp_path) == {}

    # wrong genealogy is reported, not raised by Dataset.from_dataseries
    dataset["genealogy"] = ["wrong"]
    errors = _check(children, tmp_path)
    assert len(errors) == 1
    assert "GENEALOGY_ERROR" in dataset
    assert "VALIDATION_ERROR" in dataset
    # and fixed before validation with fixerrors
    assert _check(children, tmp_path, fixerrors=True) == {}
    assert dataset["genealogy"] == ["mouse1", "S20240101", "R182758_Proto", "wf"]

    # missing extra_attributes is a validation error, not a KeyError
    del dataset["extra_attributes"]
    assert len(_check(children, tmp_path)) == 1
    assert "VALIDATION_ERROR" in dataset

    # empty `children:` in the yaml is loaded as None
    recording["children"] = None
    assert _check(children, tmp_path) == {}


def test_upload_yaml_dataset_without_extra_attributes(monkeypatch):
    added = []
    monkeypatch.setattr(sync_data.flz, "get_flexilims_session", lambda **_: "sess")
    monkeypatch.setattr(
        sync_data.flz, "get_entity", lambda **_: pd.Series({"id": "m1"})
    )
    monkeypatch.setattr(
        sync_data.flz,
        "add_dataset",
        lambda **kw: added.append(kw) or pd.Series({"id": "d1"}),
    )
    sync_data.upload_yaml(
        {
            "project": "proj",
            "origin_name": "mouse1",
            "children": {
                "ds": {
                    "type": "dataset",
                    "created": None,
                    "dataset_type": "bonsai",
                    "path": "proj/mouse1",
                    "is_raw": "yes",
                }
            },
        }
    )
    assert added[0]["attributes"] == {}
