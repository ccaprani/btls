"""Chunk-local files keep their original dates, event IDs and block indices."""

import numpy as np
import pandas as pd
import pytest

import pybtls as pb
from pybtls.output._merge import merge_cumulative_stats, merge_rows
from pybtls.output.chunked_manager import _ChunkedOutputManager
from pybtls.output.output_manager import _OutputManager


def test_coincident_indices_include_silent_chunks_and_nonpeaks(tmp_path):
    config = pb.OutputConfig()
    config.set_BM_output(write_coincident=True)
    config.set_POT_output(write_coincident=True)
    header = "Index\tMax Effect\tTime\tMax Value\tEffect 1\tEffect 2\n"
    peaks = "1\t1\t5\t8\t8\t2\n1\t2\t6\t4\t2\t4\n"
    chunks = []
    for tag, count, rows in [("a", 7, peaks), ("b", 4, ""), ("c", 2, peaks)]:
        folder = tmp_path / tag
        folder.mkdir()
        (folder / "PT_CLE_20.txt").write_text(header + rows)
        (folder / "BM_CLE_20.txt").write_text(
            header + (rows or "1\t1\tnan\tnan\tnan\tnan\n")
        )
        chunk = _OutputManager(tmp_path, tag, config)
        chunk._event_count = count
        chunks.append(chunk)
    output = _ChunkedOutputManager(chunks, [2, 2, 2], "all")
    bm = output.read_data("BM_coincident")["BM_CLE_20"]
    assert bm["Index"].tolist() == [1, 1, 3, 5, 5]
    assert bm.loc[2, ["Time", "Max Value", "Effect 1", "Effect 2"]].isna().all()
    pot = output.read_data("POT_coincident")["PT_CLE_20"]
    assert pot["Index"].tolist() == [1, 1, 12, 12]
    assert pot["Time"].tolist() == [5, 6, 345605, 345606]
    assert pot["Effect 2"].tolist() == [2, 4, 2, 4]


def test_sparse_vehicle_files_and_shifted_arrivals():
    vehicle = pb.Vehicle(no_axles=1)
    vehicle.set_time(2)
    row = pd.DataFrame({"Index": [1], "Time": [5], "Vehicles": [[vehicle]]})
    merged = merge_rows("BM_by_no_trucks", [None, row], [0, 1], [0, 4])
    assert merged.loc[0, "Index"] == 5
    assert merged.loc[0, "Time"] == 86405
    assert merged.loc[0, "Vehicles"][0].get_time() == 86402
    assert vehicle.get_time() == 2


def test_peak_ids_restart_at_flushes():
    rows = pd.DataFrame({"Index": [1, 1, 1, 1], "Effect": [1, 2, 1, 2]})
    merged = merge_rows("POT_vehicle", [rows, rows], [0, 1], [0, 0])
    assert merged["Index"].tolist() == [1, 1, 2, 2, 3, 3, 4, 4]


def test_summary_pads_absent_categories_only():
    a = pd.DataFrame({"Block Index": [1], "1-Truck Event": [np.nan]})
    b = pd.DataFrame({"Block Index": [1], "1-Truck Event": [4], "2-Truck Event": [8]})
    merged = merge_rows("BM_summary", [a, b], [0, 2], [0, 2])
    assert merged["Block Index"].tolist() == [1, 3]
    assert merged["2-Truck Event"].tolist() == [0, 8]
    assert pd.isna(merged.loc[0, "1-Truck Event"])


def test_dates_and_intervals_follow_chunk_start():
    traffic = pd.DataFrame({"Head": [1001], "Year": [0], "Month": [10], "Day": [25]})
    merged = merge_rows("traffic", [None, traffic], [0, 1], [0, 0])
    assert merged.iloc[0].tolist() == [1001, 1, 1, 1]
    interval = pd.DataFrame({"Index": [1], "Time": [3600]})
    merged = merge_rows("E_interval_statistics", [interval, interval], [0, 1], [0, 24])
    assert merged["Index"].tolist() == [1, 25]
    assert merged["Time"].tolist() == [3600, 90000]


def test_cumulative_moments_include_singleton_and_empty_chunks():
    # Reconstruct raw observations [1, 3, 5] from two partial summaries.
    fields = [
        "Effect",
        "No. Events",
        "No. Vehicles",
        "No. Trucks",
        "Min",
        "Max",
        "Mean",
        "Std Dev",
        "Variance",
        "Skewness",
        "Kurtosis",
    ]
    rows = [
        [1, 0, 0, 0, 0, 0, 0, 0, 0, np.nan, np.nan],
        [1, 2, 4, 2, 1, 3, 2, 1.41, 2, 0, -2],
        [1, 1, 1, 1, 5, 5, 5, np.nan, np.nan, np.nan, np.nan],
    ]
    frames = [pd.DataFrame([row], columns=fields) for row in rows]
    pd.testing.assert_frame_equal(merge_cumulative_stats(frames[:1]), frames[0])
    merged = merge_cumulative_stats(frames)
    assert merged.iloc[0].tolist() == pytest.approx(
        [1, 3, 5, 3, 1, 5, 3, 2, 4, 0, -1.5]
    )
    assert pd.isna(merge_cumulative_stats(frames[2:]).loc[0, "Variance"])


def test_rainflow_closes_residuals_once_and_requires_all_sidecars(tmp_path):
    config = pb.OutputConfig()
    config.set_fatigue_output(write_rainflow_output=True)
    chunks = []
    for tag, samples in [("a", "0\n4\n"), ("b", "0\n")]:
        folder = tmp_path / tag
        folder.mkdir()
        (folder / "FR_20_1.txt").write_text("Amplitude No. Cycles\n4.0 1.0\n")
        (folder / "FRR_20_1.txt").write_text("1 0.0\n" + samples)
        chunks.append(_OutputManager(tmp_path, tag, config))
    output = _ChunkedOutputManager(chunks, [1, 1], "all")
    bins = output.read_data("fatigue_rainflow")["FR_20_1"]
    assert bins.values.tolist() == [[4.0, 3.0]]
    (tmp_path / "b" / "FRR_20_1.txt").unlink()
    with pytest.raises(FileNotFoundError, match="FRR_20_1"):
        output.read_data("fatigue_rainflow")
