from pathlib import Path

import numpy as np
import pandas as pd

from data.ingestion.signal_loader import infer_file_format, load_signal_preview
from data.preprocessing.signal_reader import SignalReader


def test_csv_loader(tmp_path: Path) -> None:
    p = tmp_path / "x.csv"
    p.write_text("ch1\n0.1\n0.2\n", encoding="utf-8")
    preview = load_signal_preview(p, 100)
    assert preview["file_format"] == "csv"
    assert preview["sample_count"] == 2


def test_npy_loader(tmp_path: Path) -> None:
    p = tmp_path / "x.npy"
    np.save(p, np.array([1.0, 2.0, 3.0]))
    preview = load_signal_preview(p, 100)
    assert preview["file_format"] == "npy"
    assert preview["channel_count"] == 1


def test_npz_loader_and_reader(tmp_path: Path) -> None:
    p = tmp_path / "x.npz"
    np.savez(p, signal=np.array([[1.0, 2.0], [3.0, 4.0]]))
    preview = load_signal_preview(p, 100)
    assert preview["file_format"] == "npz"
    assert preview["channel_count"] == 2
    data = SignalReader.read_path(p)
    assert data.shape == (2, 2)


def test_parquet_loader_and_reader(tmp_path: Path) -> None:
    p = tmp_path / "x.parquet"
    pd.DataFrame({"ch1": [1.0, 2.0], "ch2": [3.0, 4.0], "label": ["a", "b"]}).to_parquet(p)
    preview = load_signal_preview(p, 100)
    assert preview["file_format"] == "parquet"
    assert preview["channel_count"] == 2
    data = SignalReader.read_path(p)
    assert data.shape == (2, 2)


def test_infer_file_format(tmp_path: Path) -> None:
    p = tmp_path / "x.csv"
    p.write_text("a\n1\n", encoding="utf-8")
    assert infer_file_format(p) == "csv"
    assert infer_file_format(tmp_path / "x.npz") == "npz"
    assert infer_file_format(tmp_path / "x.parquet") == "parquet"
