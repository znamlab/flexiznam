import importlib.util
import sys
from pathlib import Path
from unittest.mock import MagicMock, patch


def _load_flexigui_with_mocked_tk():
    mock_tk = MagicMock()

    class FakeTk:
        pass

    mock_tk.Tk = FakeTk
    mock_flz = MagicMock()
    mock_flz.PARAMETERS = {"project_ids": {"proj": "a" * 24}}
    mock_sync = MagicMock()
    modules = {
        "tkinter": mock_tk,
        "tkinter.ttk": MagicMock(),
        "ttkwidgets": MagicMock(),
        "flexiznam": mock_flz,
        "flexiznam.camp": MagicMock(),
        "flexiznam.camp.sync_data": mock_sync,
    }
    gui_path = Path(__file__).resolve().parents[1] / "flexiznam" / "gui" / "flexigui.py"
    spec = importlib.util.spec_from_file_location("_test_flexigui_mod", gui_path)
    assert spec is not None and spec.loader is not None
    flexigui_mod = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, modules):
        spec.loader.exec_module(flexigui_mod)
    with patch.object(flexigui_mod.FlexiGui, "__init__", return_value=None):
        gui = flexigui_mod.FlexiGui()
    gui.FLEXILIMS_ONLY_FIELDS = ("children", "project", "origin_id")
    gui.treeview = MagicMock()
    gui.textview = MagicMock()
    gui.recording_info_label = MagicMock()
    gui.selected_item = MagicMock()
    gui.project = MagicMock()
    gui.origin_name = MagicMock()
    gui.root_folder = MagicMock()
    gui.conflicts = MagicMock()
    gui.sb_msg = MagicMock()
    gui._entity_by_itemid = {}
    gui.contains_errors = False
    gui.data = {}
    return flexigui_mod, gui, mock_flz, mock_sync


def test_load_yaml_passes_remove_unchecked_false(tmp_path):
    yml = tmp_path / "acq.yml"
    yml.write_text("project: proj\norigin_name: m1\nroot_folder: /r\nchildren: {}\n")
    flexigui_mod, gui, _, _ = _load_flexigui_with_mocked_tk()
    gui.update_data = MagicMock()
    gui.report = MagicMock()

    with patch.object(
        flexigui_mod.filedialog, "askopenfilename", return_value=str(yml)
    ):
        gui.load_yaml()

    gui.update_data.assert_called_once_with(remove_unchecked=False)
    assert gui.data["origin_name"] == "m1"


def test_upload_honors_check_yaml_validity_errors():
    flexigui_mod, gui, mock_flz, _ = _load_flexigui_with_mocked_tk()
    gui.report = MagicMock()
    gui._check_options_are_set = MagicMock(return_value=True)
    gui.data = {
        "project": "proj",
        "origin_name": "m1",
        "root_folder": "/r",
        "children": {"S1": {"type": "session"}},
    }
    gui.project.get.return_value = "proj"
    gui.origin_name.get.return_value = "m1"
    gui.root_folder.get.return_value = "/r"
    gui.conflicts.get.return_value = "abort"
    gui.get_checked_data = MagicMock(return_value=dict(gui.data))
    gui.update_data = MagicMock()

    # Errors returned by check_yaml_validity must block upload
    mock_flz.camp.sync_data.check_yaml_validity.return_value = (
        dict(gui.data),
        {"/r/S1": {"PATH_ERROR": "XXERRORXX missing"}},
    )
    with patch.object(flexigui_mod.messagebox, "showerror") as showerr:
        gui.upload()
    showerr.assert_called_once()
    mock_flz.camp.sync_data.upload_yaml.assert_not_called()

    # Validated clean data proceeds to upload
    validated = {
        "project": "proj",
        "origin_name": "m1",
        "root_folder": "/r",
        "children": {},
    }
    mock_flz.camp.sync_data.check_yaml_validity.return_value = (validated, {})
    gui.contains_errors = False
    gui.upload()
    mock_flz.camp.sync_data.upload_yaml.assert_called_once()
    assert (
        mock_flz.camp.sync_data.upload_yaml.call_args.kwargs["source_yaml"] == validated
    )


def test_cancel_dialogs_and_empty_focus_guards():
    flexigui_mod, gui, _, _ = _load_flexigui_with_mocked_tk()
    gui.report = MagicMock()
    gui._check_options_are_set = MagicMock(return_value=True)
    gui.root_folder.get.return_value = "/existing"

    with patch.object(flexigui_mod.filedialog, "askdirectory", return_value=""):
        gui.parse_folder()
        gui.chg_root_folder()
    gui.root_folder.set.assert_not_called()

    gui.treeview.focus.return_value = ""
    gui.on_treeview_select(MagicMock())
    gui.textview.get.return_value = "some: yaml\n"
    gui.update_item()
