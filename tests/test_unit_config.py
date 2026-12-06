import pytest
import yaml

from flexiznam.config import DEFAULT_CONFIG, config_tools
from flexiznam.errors import ConfigurationError


def test_create_load_and_update_config_without_network(tmp_path):
    config_tools.create_config(
        config_folder=tmp_path,
        overwrite=True,
        favorite_colour="dark",
    )

    parameters = config_tools.load_param(tmp_path)
    assert parameters["favorite_colour"] == "dark"
    assert parameters["mcms_username"] == DEFAULT_CONFIG["mcms_username"]

    config_tools.update_config(
        config_folder=tmp_path,
        add_all_projects=False,
        mcms_username="alfred",
        project_ids={"new_project": "new-id"},
    )
    updated = config_tools.load_param(tmp_path)
    assert updated["mcms_username"] == "alfred"
    assert updated["favorite_colour"] == "dark"
    assert updated["project_ids"]["new_project"] == "new-id"


def test_config_file_lookup_and_passwords(tmp_path):
    missing = tmp_path / "missing"
    with pytest.raises(ConfigurationError, match="Cannot find"):
        config_tools._find_file("config.yml", config_folder=missing)

    token_file = config_tools._find_file(
        "token.yml", config_folder=tmp_path, create_if_missing=True
    )
    assert token_file.read_text() == ""

    password_file = tmp_path / "passwords.yml"
    config_tools.add_password("service", "user", "secret", password_file)
    config_tools.add_password("service", "second", "other", password_file)
    assert config_tools.get_password("service", "user", password_file) == "secret"
    with pytest.raises(ConfigurationError, match="No password"):
        config_tools.get_password("missing", "user", password_file, allow_input=False)


def test_recursive_update_preserves_nested_values_and_checks_types():
    source = {"nested": {"kept": 1}, "value": 1}

    assert config_tools._recursive_update(
        source, {"nested": {"new": 2}, "value": 3}
    ) == {
        "nested": {"kept": 1, "new": 2},
        "value": 3,
    }
    with pytest.raises(AssertionError):
        config_tools._recursive_update({"nested": {}}, {"nested": 1})
    assert config_tools._recursive_update(
        {"nested": {}}, {"nested": 1}, skip_checks=True
    ) == {"nested": 1}


def test_create_config_uses_yaml_template_and_prevents_accidental_overwrite(tmp_path):
    template = tmp_path / "template.yml"
    template.write_text(yaml.safe_dump({"project_ids": {"project": "id"}, "value": 1}))

    config_tools.create_config(config_folder=tmp_path, template=template, value=2)
    assert config_tools.load_param(tmp_path)["value"] == 2
    with pytest.raises(IOError, match="already exists"):
        config_tools.create_config(config_folder=tmp_path, template=template)


def test_find_file_creates_parent_and_sets_mode(tmp_path, monkeypatch):
    fake_home = tmp_path / "home"
    fake_home.mkdir()
    monkeypatch.setattr(config_tools.Path, "home", lambda: fake_home)
    monkeypatch.chdir(tmp_path)

    # _find_file locates package-level config files directly (not config/config/)
    example = config_tools._find_file("secret_password_example.yml")
    assert example.name == "secret_password_example.yml"
    assert example.is_file()

    # create_if_missing creates ~/.flexiznam with 0700 and file with 0600
    token_file = config_tools._find_file(
        "flexilims_token.yml", create_if_missing=True, mode=0o600
    )
    assert token_file == fake_home / ".flexiznam" / "flexilims_token.yml"
    assert (token_file.stat().st_mode & 0o777) == 0o600
    assert (fake_home.joinpath(".flexiznam").stat().st_mode & 0o777) == 0o700


def test_passwords_permissions_empty_sections_and_allow_input(tmp_path, monkeypatch):
    fake_home = tmp_path / "home"
    fake_home.mkdir()
    monkeypatch.setattr(config_tools.Path, "home", lambda: fake_home)
    monkeypatch.chdir(tmp_path)

    # allow_input=False raises instead of prompting when secret_password.yml is missing
    with pytest.raises(ConfigurationError, match="No password file"):
        config_tools.get_password("flexilims", "alice", allow_input=False)

    pwd_file = tmp_path / "secret_password.yml"
    pwd_file.write_text("flexilims:\n")
    config_tools.add_password("flexilims", "alice", "pw1", password_file=pwd_file)
    assert (pwd_file.stat().st_mode & 0o777) == 0o600
    assert config_tools.get_password("flexilims", "alice", pwd_file) == "pw1"

    with pytest.raises(ConfigurationError, match="for user bob"):
        config_tools.get_password("flexilims", "bob", pwd_file, allow_input=False)


def test_empty_config_and_recursive_update_edge_cases(tmp_path):
    empty_cfg = tmp_path / "config.yml"
    empty_cfg.write_text("")
    assert config_tools.load_param(tmp_path) == {}

    with pytest.raises(AssertionError):
        config_tools._recursive_update(
            {"outer": {"inner": 1}}, {"outer": {"inner": {"deep": 2}}}
        )
    assert config_tools._recursive_update(
        {"outer": {"inner": 1}},
        {"outer": {"inner": {"deep": 2}}},
        skip_checks=True,
    ) == {"outer": {"inner": {"deep": 2}}}


def test_default_config_includes_all_registered_dataset_types():
    from flexiznam.schema import Dataset

    assert set(Dataset.SUBCLASSES) <= set(DEFAULT_CONFIG["dataset_types"])
