from pathlib import Path

import numpy as np
import pandas as pd
import pytest
import yaml

from flexiznam import main, utils
from flexiznam.errors import FlexilimsError, NameNotUniqueError


class FakeSession:
    def __init__(self, results, project_id="project-id"):
        self.results = results
        self.project_id = project_id
        self.calls = []

    def get(self, datatype, **kwargs):
        self.calls.append((datatype, kwargs))
        return [
            {**result, "attributes": dict(result["attributes"])}
            for result in self.results.get(datatype, [])
        ]


def test_project_paths_and_lookup(monkeypatch):
    parameters = {
        "project_ids": {"project": "project-id"},
        "project_paths": {
            "project": {"raw": "/project/raw", "processed": "/project/out"}
        },
        "data_root": {"raw": "/raw", "processed": "/out"},
    }
    monkeypatch.setattr(main, "PARAMETERS", parameters)

    assert main._format_project("project", parameters) == "project-id"
    assert main._format_project("a" * 24, parameters) == "a" * 24
    with pytest.raises(AttributeError, match="Invalid project"):
        main._format_project("unknown", parameters)

    assert main.lookup_project("project-id") == "project"
    assert main.lookup_project("missing") is None
    assert main.get_data_root("raw", project="project") == Path("/project/raw")
    assert main.get_data_root("processed", project="project-id") == Path("/project/out")
    assert main.get_data_root("raw", flexilims_session=FakeSession({})) == Path(
        "/project/raw"
    )
    assert main.get_raw_path("project/a/file") == Path("/project/raw/project/a/file")
    assert main.get_processed_path("project/a/file") == Path(
        "/project/out/project/a/file"
    )
    with pytest.raises(ValueError, match="which"):
        main.get_data_root("archive", project="project")
    with pytest.raises(AssertionError, match="flexilims_session"):
        main.get_data_root("raw")


def test_get_entities_and_entity_formatting():
    results = {
        "mouse": [
            {
                "id": "mouse-id",
                "name": "mouse-1",
                "type": "mouse",
                "attributes": {"sex": "F"},
            }
        ]
    }
    session = FakeSession(results)

    entities = main.get_entities("mouse", name="mouse-1", flexilims_session=session)
    assert entities.loc["mouse-1", "sex"] == "F"
    assert session.calls == [
        (
            "mouse",
            {
                "query_key": None,
                "query_value": None,
                "name": "mouse-1",
                "origin_id": None,
                "id": None,
            },
        )
    ]

    entity = main.get_entity("mouse", name="mouse-1", flexilims_session=session)
    assert entity["id"] == "mouse-id"
    assert (
        main.get_entity("mouse", name="missing", flexilims_session=FakeSession({}))
        is None
    )


def test_get_entity_rejects_non_unique_results():
    session = FakeSession(
        {
            "mouse": [
                {"id": "one", "name": "one", "type": "mouse", "attributes": {}},
                {"id": "two", "name": "two", "type": "mouse", "attributes": {}},
            ]
        }
    )

    with pytest.raises(NameNotUniqueError, match="not 1"):
        main.get_entity("mouse", flexilims_session=session)


def test_entity_helpers_find_ids_paths_and_datatypes(monkeypatch):
    session = FakeSession({})
    responses = {
        None: pd.Series({"id": "session-id", "path": "p", "type": "session"}),
        "session": pd.Series({"id": "session-id", "path": "p", "type": "session"}),
    }

    def fake_get_entity(datatype=None, **_):
        return responses.get(datatype)

    monkeypatch.setattr(main, "get_entity", fake_get_entity)

    assert main.get_datatype(name="session", flexilims_session=session) == "session"
    assert (
        main.get_id("session", datatype="session", flexilims_session=session)
        == "session-id"
    )
    assert (
        main.get_path("session", datatype="session", flexilims_session=session) == "p"
    )

    responses[None] = None
    responses["session"] = None
    assert main.get_datatype(name="missing", flexilims_session=session) is None
    with pytest.raises(FlexilimsError, match="Cannot find"):
        main.get_id("missing", flexilims_session=session)


def test_get_experimental_sessions_filters_by_mouse(monkeypatch):
    session = FakeSession(
        {
            "session": [
                {
                    "id": "one",
                    "name": "one",
                    "type": "session",
                    "origin_id": "mouse-id",
                    "attributes": {},
                },
                {
                    "id": "two",
                    "name": "two",
                    "type": "session",
                    "origin_id": "other-id",
                    "attributes": {},
                },
            ]
        }
    )
    monkeypatch.setattr(main, "get_id", lambda *_, **__: "mouse-id")

    sessions = main.get_experimental_sessions(flexilims_session=session, mouse="mouse")
    assert list(sessions["id"]) == ["one"]


def test_generate_name_increments_until_available(monkeypatch):
    existing = {"sample_2", "sample_3"}
    monkeypatch.setattr(
        main,
        "get_entity",
        lambda _, name, **__: {"name": name} if name in existing else None,
    )

    assert (
        main.generate_name("sample", "sample_2", flexilims_session=FakeSession({}))
        == "sample_4"
    )
    assert (
        main.generate_name("sample", "sample", flexilims_session=FakeSession({}))
        == "sample_0"
    )


def test_format_results_flattens_attributes_and_warns_on_reserved_name():
    results = [
        {"id": "one", "name": "mouse", "attributes": {"sex": "F", "id": "duplicate"}}
    ]

    with pytest.warns(UserWarning, match="should not have id"):
        formatted = main.format_results(results)

    assert formatted.loc[0, "sex"] == "F"
    assert formatted.loc[0, "id"] == "one"


def test_compare_series_and_nested_dictionaries():
    differences = utils.compare_series(
        pd.Series({"same": 1, "changed": (1, 2), "left": "left"}),
        pd.Series({"same": 1, "changed": [2, 1], "right": "right"}),
        series_name=("before", "after"),
    )

    assert differences.loc["changed"].to_dict() == {"before": [1, 2], "after": [2, 1]}
    assert differences.loc["left"].to_dict() == {"before": "left", "after": "NA"}
    assert differences.loc["right"].to_dict() == {"before": "NA", "after": "right"}
    assert utils.compare_dictionaries_recursively(
        {"same": 1, "nested": {"old": 1}, "left": 1},
        {"same": 1, "nested": {"old": 2, "new": 3}, "right": 4},
    ) == {
        "right": ("NOT PRESENT", 4),
        "left": (1, "NOT PRESENT"),
        "nested": {"new": ("NOT PRESENT", 3), "old": (1, 2)},
    }


def test_clean_recursively_handles_json_values_and_errors():
    cleaned = utils.clean_recursively(
        {
            "bad?key": (np.int64(2), np.inf),
            "path": Path("project/data"),
            "nested": [{"keep": np.bool_(True), "remove": "x"}],
        },
        keys="remove",
    )

    assert cleaned == {
        "bad_key": [2, "inf"],
        "path": "project/data",
        "nested": [{"keep": True}],
    }
    with pytest.raises(IOError, match="pandas"):
        utils.clean_recursively(pd.Series([1]))
    unknown = object()
    with pytest.warns(UserWarning, match="unknown type"):
        assert utils.clean_recursively(unknown) == str(unknown)


def test_get_flexilims_session_token_cache_overwrite_and_username(
    tmp_path, monkeypatch
):
    fake_home = tmp_path / "home"
    fake_home.mkdir()
    monkeypatch.setattr(main.config_tools.Path, "home", lambda: fake_home)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(
        main,
        "PARAMETERS",
        {
            "project_ids": {"proj": "a" * 24},
            "flexilims_username": "alice",
            "offline_mode": False,
        },
    )

    created_tokens = []

    class FakeFlmSession:
        def __init__(self, username, password, project_id=None, token=None):
            created_tokens.append((username, token))
            self.project_id = project_id
            if token is None:
                issued = f"tok-{username}-{len(created_tokens)}"
            else:
                issued = token["Authorization"].split(" ")[-1]
            self.session = type(
                "ReqSess", (), {"headers": {"Authorization": f"Bearer {issued}"}}
            )()

    monkeypatch.setattr(main.flm, "Flexilims", FakeFlmSession)

    # First login for alice caches token with 0600 permissions
    main.get_flexilims_session("proj", username="alice", password="pw")
    token_file = fake_home / ".flexiznam" / "flexilims_token.yml"
    assert (token_file.stat().st_mode & 0o777) == 0o600
    saved = yaml.safe_load(token_file.read_text())
    assert saved["username"] == "alice"
    assert saved["token"] == "tok-alice-1"

    # Reused for same user
    main.get_flexilims_session("proj", username="alice", password="pw")
    assert created_tokens[-1] == ("alice", {"Authorization": "Bearer tok-alice-1"})

    # Different user ignores alice's token and overwrites (not appends)
    main.get_flexilims_session("proj", username="bob", password="pw")
    assert created_tokens[-1] == ("bob", None)
    saved2 = yaml.safe_load(token_file.read_text())
    assert saved2 == {
        "token": "tok-bob-3",
        "date": saved["date"],
        "username": "bob",
    }

    # Cached None token triggers refresh instead of sending "Bearer None"
    token_file.write_text(
        yaml.safe_dump({"token": None, "date": saved["date"], "username": "bob"})
    )
    main.get_flexilims_session("proj", username="bob", password="pw")
    assert created_tokens[-1] == ("bob", None)


class FakeWriteSession(FakeSession):
    def __init__(self, results=None, project_id="a" * 24):
        super().__init__(results or {}, project_id=project_id)
        self.posts = []
        self.updates = []

    def get(self, datatype=None, **kwargs):
        self.calls.append((datatype, kwargs))
        items = self.results.get(datatype, [])
        if kwargs.get("id") is not None:
            items = [item for item in items if item.get("id") == kwargs["id"]]
        if kwargs.get("name") is not None:
            items = [item for item in items if item.get("name") == kwargs["name"]]
        return [{**item, "attributes": dict(item["attributes"])} for item in items]

    def post(self, datatype, name, attributes, origin_id=None, strict_validation=True):
        record = {
            "id": f"{datatype}-{len(self.posts) + 1}",
            "type": datatype,
            "name": name,
            "origin_id": origin_id,
            "attributes": dict(attributes),
        }
        self.posts.append(record)
        self.results.setdefault(datatype, []).append(record)
        return record

    def update_one(
        self,
        id,
        datatype,
        origin_id=None,
        name=None,
        attributes=None,
        strict_validation=True,
    ):
        record = {
            "id": id,
            "datatype": datatype,
            "origin_id": origin_id,
            "name": name,
            "attributes": dict(attributes or {}),
        }
        self.updates.append(record)
        return record


def test_add_mouse_mcms_dates_and_allele_sanitization(monkeypatch):
    project_id = "a" * 24
    monkeypatch.setattr(
        main,
        "PARAMETERS",
        {"project_ids": {"proj": project_id}, "mcms_username": "mcms_user"},
    )
    sess = FakeWriteSession(project_id=project_id)

    mcms_payload = {
        "birth_date": "2024-01-15T23:00:00",
        "death_date": None,
        "alleles": [
            {
                "allele": {"shortAlleleSymbol": "Ai14 (RCL-tdT)"},
                "genotype": {"name": "Het"},
            }
        ],
        "colony": {"colonyPrefix": "BRAC"},
    }
    monkeypatch.setattr(main.mcms, "get_mouse_info", lambda **_: dict(mcms_payload))

    caller_info = {"custom": "value"}
    resp = main.add_mouse(
        "mouse1",
        mouse_info=caller_info,
        flexilims_session=sess,
        get_mcms_data=True,
    )
    assert caller_info == {"custom": "value"}
    assert resp["attributes"]["birth_date"] == "2024-01-16"
    assert resp["attributes"]["death_date"] is None
    assert resp["attributes"]["Ai14 (RCL_tdT)"] == "Het"
    assert resp["attributes"]["colony_prefix"] == "BRAC"

    # Both dates None should not raise UnboundLocalError
    monkeypatch.setattr(
        main.mcms,
        "get_mouse_info",
        lambda **_: {
            "birth_date": None,
            "death_date": None,
            "alleles": [],
            "colony": {"colonyPrefix": "BRAC"},
        },
    )
    resp2 = main.add_mouse("mouse2", flexilims_session=sess, get_mcms_data=True)
    assert resp2["attributes"]["birth_date"] is None
    assert resp2["attributes"]["death_date"] is None

    # Empty mcms_info should raise IOError before popping fields
    monkeypatch.setattr(main.mcms, "get_mouse_info", lambda **_: {})
    with pytest.raises(IOError, match="Could not get info for mouse mouse3"):
        main.add_mouse("mouse3", flexilims_session=sess, get_mcms_data=True)


def test_add_recording_sets_path_genealogy_and_preserves_caller_dict():
    sess = FakeWriteSession(
        results={
            "session": [
                {
                    "id": "sess-1",
                    "name": "mouse1_S20240101",
                    "type": "session",
                    "attributes": {
                        "genealogy": ["mouse1", "S20240101"],
                        "path": "project/mouse1/S20240101",
                    },
                }
            ]
        }
    )
    caller_attrs = {"notes": "ok"}
    resp = main.add_recording(
        session_id="sess-1",
        recording_type="two_photon",
        protocol="retinotopy",
        attributes=caller_attrs,
        flexilims_session=sess,
    )

    assert caller_attrs == {"notes": "ok"}
    assert resp["name"] == "mouse1_S20240101_retinotopy_0"
    assert resp["attributes"]["genealogy"] == ["mouse1", "S20240101", "retinotopy_0"]
    assert resp["attributes"]["path"] == "project/mouse1/S20240101/retinotopy_0"

    with pytest.raises(FlexilimsError, match="Cannot find session"):
        main.add_recording(
            session_id="missing",
            recording_type="two_photon",
            protocol="retinotopy",
            flexilims_session=sess,
        )


def test_add_sample_preserves_caller_attributes():
    sess = FakeWriteSession(
        results={
            "mouse": [
                {
                    "id": "mouse-1",
                    "name": "mouse1",
                    "type": "mouse",
                    "attributes": {
                        "genealogy": ["mouse1"],
                        "path": "project/mouse1",
                    },
                }
            ]
        }
    )
    caller_attrs = {"tissue": "cortex"}
    resp = main.add_sample(
        parent_id="mouse-1",
        sample_name="slice_1",
        attributes=caller_attrs,
        flexilims_session=sess,
    )

    assert caller_attrs == {"tissue": "cortex"}
    assert resp["name"] == "mouse1_slice_1"
    assert resp["attributes"]["genealogy"] == ["mouse1", "slice_1"]
    assert resp["attributes"]["path"] == "project/mouse1/slice_1"


def test_add_dataset_default_name_and_append_increments_full_name():
    sess = FakeWriteSession(
        results={
            "recording": [
                {
                    "id": "rec-1",
                    "name": "mouse1_S20240101_R1",
                    "type": "recording",
                    "attributes": {
                        "genealogy": ["mouse1", "S20240101", "R1"],
                        "path": "project/mouse1/S20240101/R1",
                    },
                }
            ]
        }
    )

    resp0 = main.add_dataset(
        parent_id="rec-1",
        dataset_type="scanimage",
        created="2024-01-01 12:00:00",
        path="project/mouse1/S20240101/R1",
        dataset_name=None,
        conflicts="abort",
        flexilims_session=sess,
    )
    assert resp0["name"] == "mouse1_S20240101_R1_scanimage_0"
    assert resp0["attributes"]["genealogy"] == [
        "mouse1",
        "S20240101",
        "R1",
        "scanimage_0",
    ]

    resp1 = main.add_dataset(
        parent_id="rec-1",
        dataset_type="scanimage",
        created="2024-01-01 12:00:00",
        path="project/mouse1/S20240101/R1",
        dataset_name="scanimage_0",
        conflicts="append",
        flexilims_session=sess,
    )
    assert resp1["name"] == "mouse1_S20240101_R1_scanimage_1"
    assert resp1["attributes"]["genealogy"] == [
        "mouse1",
        "S20240101",
        "R1",
        "scanimage_1",
    ]


def test_get_datatype_uses_entity_type_from_response():
    session = FakeSession(
        {
            None: [
                {
                    "id": "sess-1",
                    "name": "mouse1_S20240101",
                    "type": "session",
                    "attributes": {},
                }
            ]
        }
    )
    assert (
        main.get_datatype(name="mouse1_S20240101", flexilims_session=session)
        == "session"
    )
    assert len(session.calls) == 1
    assert session.calls[0][0] is None


def test_get_datasets_recursively_propagates_filters_and_inits_session(monkeypatch):
    entities = {
        "mouse-1": pd.Series({"id": "mouse-1", "name": "mouse1", "type": "mouse"}),
        "sess-1": pd.Series({"id": "sess-1", "name": "mouse1_S1", "type": "session"}),
    }
    fake_sess = FakeSession({})
    monkeypatch.setattr(main, "get_flexilims_session", lambda project_id: fake_sess)
    monkeypatch.setattr(
        main,
        "get_id",
        lambda name, flexilims_session=None: "mouse-1" if name == "mouse1" else None,
    )
    monkeypatch.setattr(
        main,
        "get_entity",
        lambda id=None, **_: entities.get(id),
    )
    monkeypatch.setattr(
        main,
        "get_children",
        lambda parent_id=None, **_: (
            pd.DataFrame([entities["sess-1"]])
            if parent_id == "mouse-1"
            else pd.DataFrame()
        ),
    )
    captured_exclude = []

    def fake_get_datasets(**kwargs):
        captured_exclude.append((kwargs["origin_id"], kwargs["exclude_datasets"]))
        return ["ds1"]

    monkeypatch.setattr(main, "get_datasets", fake_get_datasets)

    out = main.get_datasets_recursively(
        origin_name="mouse1",
        project_id="proj",
        parent_type="session",
        exclude_datasets={"flag": "bad"},
    )
    assert out == {"sess-1": ["ds1"]}
    assert captured_exclude == [("sess-1", {"flag": "bad"})]

    with pytest.raises(FlexilimsError, match="Cannot find entity"):
        main.get_datasets_recursively(origin_id="missing", flexilims_session=fake_sess)


def test_utils_add_genealogy_nan_origin_and_missing_parent(monkeypatch):
    mouse = pd.Series(
        {"id": "m1", "name": "mouse1", "type": "mouse", "origin_id": np.nan},
        name="mouse1",
    )
    child = pd.Series(
        {"id": "s1", "name": "mouse1_S1", "type": "session", "origin_id": "m1"},
        name="mouse1_S1",
    )
    entities = {"mouse1": mouse, "m1": mouse, "mouse1_S1": child, "s1": child}
    updates = []

    monkeypatch.setattr(utils, "check_flexilims_names", lambda **_: None)
    monkeypatch.setattr(
        utils.flz,
        "get_entity",
        lambda datatype=None, name=None, id=None, flexilims_session=None: entities.get(
            id or name
        ),
    )
    monkeypatch.setattr(
        utils.flz,
        "get_children",
        lambda pid, flexilims_session=None: (
            pd.DataFrame([child]).set_index("name", drop=False)
            if pid == "m1"
            else pd.DataFrame()
        ),
    )
    monkeypatch.setattr(
        utils.flz,
        "update_entity",
        lambda *args, **kwargs: updates.append((args, kwargs)),
    )

    added = utils.add_genealogy(
        FakeSession({}), root_name="mouse1", recursive=True, verbose=False
    )
    assert added == ["mouse1", "mouse1_S1"]
    assert updates[0][1]["attributes"] == {"genealogy": ["mouse1"]}
    assert updates[1][1]["attributes"] == {"genealogy": ["mouse1", "S1"]}

    with pytest.raises(FlexilimsError, match="Cannot find entity named `unknown`"):
        utils.add_genealogy(FakeSession({}), root_name="unknown")


def test_utils_add_missing_paths_checks_filesystem(tmp_path, monkeypatch):
    raw_root = tmp_path / "raw"
    raw_root.mkdir()
    params = {
        "project_ids": {"proj": "p" * 24},
        "data_root": {"raw": str(raw_root)},
        "project_paths": {},
    }
    monkeypatch.setattr(main, "PARAMETERS", params)
    monkeypatch.setattr(utils.flz, "PARAMETERS", params)

    entity_no_dir = pd.Series(
        {
            "id": "s1",
            "name": "m1_S1",
            "type": "session",
            "project": "p" * 24,
            "genealogy": ["m1", "S1"],
        }
    )
    missing_df = pd.DataFrame(
        [{"name": "m1_S1", "datatype": "session", "msg": "path not defined"}]
    )
    monkeypatch.setattr(utils, "check_flexilims_paths", lambda *_, **__: missing_df)
    monkeypatch.setattr(utils.flz, "get_entity", lambda **_: entity_no_dir)

    with pytest.raises(IOError, match="No folder corresponding to path exists"):
        utils.add_missing_paths(FakeSession({}))

    # Create folder and verify update_entity succeeds
    (raw_root / "proj" / "m1" / "S1").mkdir(parents=True)
    updated = []
    monkeypatch.setattr(
        utils.flz, "update_entity", lambda *args, **kwargs: updated.append(kwargs)
    )
    utils.add_missing_paths(FakeSession({}))
    assert updated[0]["attributes"] == {"path": "proj/m1/S1"}

    # Missing genealogy raises cleanly formatted FlexilimsError
    no_gen = pd.Series(
        {"id": "s1", "name": "m1_S1", "type": "session", "project": "p" * 24}
    )
    monkeypatch.setattr(utils.flz, "get_entity", lambda **_: no_gen)
    with pytest.raises(
        FlexilimsError, match="Attribute genealogy not defined for m1_S1"
    ):
        utils.add_missing_paths(FakeSession({}))


def test_utils_check_path_nan_path_and_dataset_errors(monkeypatch):
    # _check_path treats np.nan path as "path not defined" and marks
    # OSError/DatasetError as is_error=1
    out = []
    nan_row = pd.Series({"id": "s1", "type": "session", "path": np.nan}, name="m1_S1")
    utils._check_path(out, nan_row, FakeSession({}), recursive=False, error_only=False)
    assert out[0][2] == "path not defined"
    assert out[0][4] == 1

    out_ds = []
    bad_ds = pd.Series({"id": "d1", "type": "dataset", "path": "p/x"}, name="ds1")
    monkeypatch.setattr(
        utils.Dataset,
        "from_dataseries",
        lambda **_: (_ for _ in ()).throw(OSError("broken")),
    )
    utils._check_path(
        out_ds, bad_ds, FakeSession({}), recursive=False, error_only=False
    )
    assert out_ds[0][4] == 1
