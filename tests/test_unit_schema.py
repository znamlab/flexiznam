import pytest

from flexiznam.schema import (
    BonsaiData,
    CameraData,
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
