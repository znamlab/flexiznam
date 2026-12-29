import pandas as pd
import pytest

import flexiznam
from flexiznam.errors import DatasetError
from flexiznam.schema import (
    BonsaiData,
    CameraData,
    Dataset,
    HarpData,
    MicroscopyData,
    NeuropixelData,
    OnixData,
    ScanimageData,
    SequencingData,
    VisStimData,
    scanimage_data,
)


@pytest.fixture
def patched_params(monkeypatch, tmp_path):
    raw_root = tmp_path / "raw"
    raw_root.mkdir()
    params = {
        "project_ids": {"proj": "a" * 24},
        "data_root": {"raw": str(raw_root), "processed": str(raw_root)},
        "project_paths": {},
        "dataset_types": [
            "scanimage",
            "camera",
            "harp",
            "microscopy",
            "sequencing",
            "onix",
            "bonsai",
            "neuropixel",
            "visstim",
        ],
        "enforce_dataset_types": True,
        "microscopy_extensions": [".czi", ".png", ".gif", ".tif", ".tiff"],
        "sequencing_extensions": [".fastq.gz", ".fastq", ".bam"],
    }
    import flexiznam.main as main_mod
    import flexiznam.schema.datasets as ds_mod

    monkeypatch.setattr(ds_mod, "PARAMETERS", params)
    monkeypatch.setattr(ds_mod.flz, "PARAMETERS", params)
    monkeypatch.setattr(main_mod, "PARAMETERS", params)
    return raw_root


def test_dotted_folder_names_preserved_across_all_subclasses(
    patched_params, monkeypatch
):
    folder = patched_params / "proj" / "BRAC7448.2d"
    folder.mkdir(parents=True)

    (folder / "wf.bonsai").touch()
    (folder / "cam_video.mp4").touch()
    (folder / "cam_timestamps.csv").touch()
    (folder / "cam_metadata.yml").touch()
    (folder / "harp_harpmessage_0.bin").touch()
    (folder / "img.png").touch()
    (folder / "probe_ephys_0.raw").touch()
    (folder / "rhd2164-ephys_2023-09-15T16_52_22.raw").touch()
    (folder / "breakout-di_2023-09-15T16_52_22.csv").touch()
    (folder / "acq_00001_00001.tif").touch()
    (folder / "sample.fastq.gz").touch()
    (folder / "FrameLog.csv").touch()

    monkeypatch.setattr(
        scanimage_data,
        "parse_si_filename",
        lambda p: (
            {
                "file_stem": "acq",
                "acq_num": "00001",
                "acq_uid": "acq_00001",
                "file_num": "00001",
            }
            if p.name == "acq_00001_00001.tif"
            else None
        ),
    )

    for cls in (
        BonsaiData,
        CameraData,
        HarpData,
        MicroscopyData,
        NeuropixelData,
        OnixData,
        ScanimageData,
        SequencingData,
        VisStimData,
    ):
        found = cls.from_folder(folder, is_raw=True, project="proj", verbose=False)
        assert found, f"No dataset found for {cls.__name__}"
        ds = next(iter(found.values()))
        assert ds.genealogy[0] == "BRAC7448.2d", cls.__name__


def test_camera_data_rejects_non_metadata_extensions(patched_params):
    cam_dir = patched_params / "cam_dir"
    cam_dir.mkdir()
    (cam_dir / "cam_video.mp4").touch()
    (cam_dir / "cam_timestamps.csv").touch()
    (cam_dir / "cam_metadata.csv").touch()
    (cam_dir / "cam_metadata.yml").touch()

    found = CameraData.from_folder(cam_dir, is_raw=True, project="proj", verbose=False)
    assert list(found.keys()) == ["cam"]
    assert found["cam"].metadata_file == "cam_metadata.yml"


def test_dataset_from_dataseries_ignores_nan_columns(patched_params):
    df = pd.DataFrame(
        [
            {
                "id": "d1",
                "name": "m1_wf",
                "type": "dataset",
                "dataset_type": "bonsai",
                "is_raw": "yes",
                "path": "proj/m1",
                "genealogy": ["m1", "wf"],
                "project": "a" * 24,
                "origin_id": "m-id",
                "file": "wf.bonsai",
                "only_on_first": 1.0,
            },
            {
                "id": "d2",
                "name": "m1_wf2",
                "type": "dataset",
                "dataset_type": "bonsai",
                "is_raw": "yes",
                "path": "proj/m1",
                "genealogy": ["m1", "wf2"],
                "project": "a" * 24,
                "origin_id": "m-id",
                "file": "wf2.bonsai",
            },
        ]
    ).set_index("name", drop=False)

    ds2 = Dataset.from_dataseries(df.loc["m1_wf2"])
    assert isinstance(ds2, BonsaiData)
    assert "only_on_first" not in ds2.extra_attributes


@pytest.mark.parametrize("is_raw, root", [("yes", "raw"), ("NO", "processed")])
def test_path_from_dataseries_matches_dataset(patched_params, tmp_path, is_raw, root):
    roots = {"raw": tmp_path / "input", "processed": tmp_path / "output"}
    flexiznam.PARAMETERS["project_paths"]["proj"] = roots
    row = pd.Series(
        {
            "project": "a" * 24,
            "path": "folder.v1/file.txt",
            "is_raw": is_raw,
            "dataset_type": "bonsai",
            "genealogy": ["example"],
        },
        name="example",
    )
    expected = roots[root] / row["path"]
    assert Dataset.from_dataseries(row).path_full == expected
    assert Dataset.path_from_dataseries(row) == expected


def test_path_from_dataseries_only_needs_path_fields(patched_params, tmp_path):
    flexiznam.PARAMETERS["data_root"]["processed"] = str(tmp_path / "out")
    row = pd.Series({"path": "proj/file.txt", "is_raw": False})
    assert Dataset.path_from_dataseries(row) == tmp_path / "out" / "proj/file.txt"

    row = pd.Series({"path": "proj/raw/file.txt", "is_raw": float("nan")})
    assert Dataset.path_from_dataseries(row) == patched_params / "proj/raw/file.txt"

    absolute = tmp_path / "already-rooted.txt"
    assert Dataset.path_from_dataseries(pd.Series({"path": absolute})) == absolute


def test_path_from_dataseries_rejects_incomplete_rows(patched_params):
    with pytest.raises(DatasetError, match="path is missing"):
        Dataset.path_from_dataseries(pd.Series({"path": pd.NA}))
    with pytest.raises(DatasetError, match="Unknown project"):
        Dataset.path_from_dataseries(pd.Series({"path": "proj", "project": "other"}))
    with pytest.raises(DatasetError, match="Unknown project"):
        Dataset.path_from_dataseries(pd.Series({"path": "other/file", "is_raw": True}))
    with pytest.raises(DatasetError, match="Cannot guess"):
        Dataset.path_from_dataseries(pd.Series({"path": "proj/file.txt"}))
    with pytest.raises(DatasetError, match="yes.*no"):
        Dataset.path_from_dataseries(
            pd.Series({"path": "proj/file.txt", "is_raw": "?"})
        )


def test_csv_files_setters_preserve_dicts_and_visstim_is_valid(patched_params):
    harp = HarpData(
        path=patched_params,
        is_raw=True,
        extra_attributes={"binary_file": "x.bin", "csv_files": {"a": "a.csv"}},
        project="proj",
    )
    harp.csv_files = {"b": "b.csv"}
    assert harp.csv_files == {"b": "b.csv"}
    with pytest.raises(TypeError):
        harp.csv_files = "bad"

    vis = VisStimData(path=patched_params, is_raw=True, project="proj")
    assert vis.is_valid() is False
    vis.csv_files = {"log": "FrameLog.csv"}
    assert vis.csv_files == {"log": "FrameLog.csv"}
    (patched_params / "FrameLog.csv").touch()
    assert vis.is_valid() is True
    with pytest.raises(TypeError):
        vis.csv_files = ["not", "a", "dict"]


def test_onix_partial_dataset_returns_empty_dict_not_none(tmp_path):
    folder = tmp_path / "BRAC7448.2d"
    folder.mkdir()
    (folder / "breakout-di_2023-09-15T16_52_22.csv").touch()

    assert OnixData.from_folder(folder, is_raw=True, verbose=False) == {}
    # Dataset.from_folder should not crash with TypeError on partial Onix folder
    assert Dataset.from_folder(folder, is_raw=True, verbose=False) == {}


def test_scanimage_parse_si_filename_multichannel_and_is_valid(
    patched_params, monkeypatch
):
    class FakeTiff:
        def __init__(self, frames_per_file):
            self.is_scanimage = True
            self.scanimage_metadata = {
                "FrameData": {"SI.hScan2D.logFramesPerFile": frames_per_file}
            }

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    monkeypatch.setattr(scanimage_data, "TiffFile", lambda *_: FakeTiff(100))
    finite = scanimage_data.parse_si_filename(
        patched_params / "my_acq_00001_00002_chan1.tif"
    )
    assert finite == {
        "file_stem": "my_acq",
        "acq_num": "00001",
        "acq_uid": "my_acq_00001",
        "file_num": "00002",
        "channel": "chan1",
    }

    monkeypatch.setattr(scanimage_data, "TiffFile", lambda *_: FakeTiff(float("inf")))
    inf_res = scanimage_data.parse_si_filename(
        patched_params / "my_acq_00001_chan2.tif"
    )
    assert inf_res == {
        "file_stem": "my_acq",
        "acq_num": "00001",
        "acq_uid": "my_acq_00001",
        "channel": "chan2",
    }

    # is_valid handles missing folder and missing/None csv_files
    ds = ScanimageData(
        path=patched_params / "missing_dir",
        is_raw=True,
        extra_attributes={"tif_files": ["a.tif"], "stack_type": "calcium"},
        project="proj",
    )
    assert ds.is_valid() is False
    assert "does not exist" in ds.is_valid(return_reason=True)

    ds_dir = patched_params / "si_dir"
    ds_dir.mkdir()
    (ds_dir / "a.tif").touch()
    ds_no_csv = ScanimageData(
        path=ds_dir,
        is_raw=True,
        extra_attributes={"tif_files": ["a.tif"], "stack_type": "calcium"},
        project="proj",
    )
    assert ds_no_csv.is_valid() is True

    # Two acquisitions matching the exact same CSV stem+acq_num raise IOError
    (ds_dir / "acq_00001_00001.tif").touch()
    (ds_dir / "acq_00001_chan2_00001.tif").touch()
    (ds_dir / "acq_00001.csv").touch()
    monkeypatch.setattr(
        scanimage_data,
        "parse_si_filename",
        lambda p: (
            {
                "file_stem": "acq",
                "acq_num": "00001",
                "acq_uid": "acq_00001_chan2" if "chan2" in p.name else "acq_00001",
                "file_num": "00001",
            }
            if p.name.startswith("acq_00001") and p.suffix == ".tif"
            else None
        ),
    )
    with pytest.raises(IOError, match="matched with 2 scanimage"):
        ScanimageData.from_folder(ds_dir, is_raw=True, project="proj", verbose=False)


def test_scanimage_parse_si_filename_missing_metadata_raises(tmp_path, monkeypatch):
    class FakeTiff:
        is_scanimage = True
        scanimage_metadata = None

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

    monkeypatch.setattr(scanimage_data, "TiffFile", lambda *_: FakeTiff())
    with pytest.raises(IOError, match="Could not read ScanImage metadata"):
        scanimage_data.parse_si_filename(tmp_path / "my_acq_00001.tif")
