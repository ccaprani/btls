"""
The output/read readers on hand-written files: header sniffing, empty files,
column naming, row windows, and the event files' embedded vehicles.
"""

import pybtls as pb
import pytest
from pathlib import Path
from pybtls.output.output_manager import _OutputManager
from pybtls.output.read import (
    read_AE,
    read_BM_All,
    read_BM_S,
    read_BM_V,
    read_E_CS,
    read_E_IS,
    read_FE,
    read_FR,
    read_POT_C,
    read_POT_S,
    read_POT_V,
    read_TH,
    read_TS,
)
from pybtls.output.read.event_file import read_event_file

GARAGE = Path(__file__).parent / "test_data/garage.txt"


def _event_file_text(vehicles, tmp_path):
    """One event with a single load effect and its vehicles in MON format."""

    vehicle_file = tmp_path / "vehicles.txt"
    pb.garage.write_garage_file(vehicles, vehicle_file, 4)
    lines = ["1", f"        1     500.0          100.0     10.00{len(vehicles):4d}"]
    lines += vehicle_file.read_text().splitlines()
    return "\n".join(lines) + "\n"


def test_read_TS_detects_axle_classifier_header(tmp_path):
    path = tmp_path / "FlowData_1_1.txt"
    path.write_text(
        "        Hour   #Vehicles     #Trucks       #Cars     0: Default"
        "        1: Car     2: 2-axle     3: 3-axle     4: 4-axle     5: 5-axle\n"
        "           1          10           5           5              0"
        "             5             2             1             1             1\n"
    )

    df = read_TS(path)

    assert list(df.columns) == [
        "Hour",
        "No. Vehicles",
        "No. Trucks",
        "No. Cars",
        "0: Default",
        "1: Car",
        "2: 2-axle",
        "3: 3-axle",
        "4: 4-axle",
        "5: 5-axle",
    ]
    assert df["2: 2-axle"].iloc[0] == 2
    assert df["5: 5-axle"].iloc[0] == 1
    assert not df.isna().any().any()


def test_read_TS_detects_pattern_classifier_header(tmp_path):
    path = tmp_path / "FlowData_1_1.txt"
    path.write_text(
        "        Hour   #Vehicles     #Trucks       #Cars     0: Default"
        "        1: Car 2: Pattern 11 3: Pattern 123 4: Pattern 12"
        " 5: Pattern 1233 6: Pattern 122 7: Pattern 112 8: Pattern 113\n"
        "           1          10           5           5              0"
        "             5             1             1             1"
        "             1             0             0             1\n"
    )

    df = read_TS(path)

    assert list(df.columns) == [
        "Hour",
        "No. Vehicles",
        "No. Trucks",
        "No. Cars",
        "0: Default",
        "1: Car",
        "2: Pattern 11",
        "3: Pattern 123",
        "4: Pattern 12",
        "5: Pattern 1233",
        "6: Pattern 122",
        "7: Pattern 112",
        "8: Pattern 113",
    ]
    assert not df.isna().any().any()


def test_read_TS_empty_file(tmp_path):
    path = tmp_path / "FlowData_1_1.txt"
    path.write_text("")

    df = read_TS(path)

    assert len(df) == 0
    # empty file cannot be classified: pin the fallback (pattern) schema so a
    # fallback change is a conscious decision
    assert list(df.columns[:4]) == ["Hour", "No. Vehicles", "No. Trucks", "No. Cars"]
    assert len(df.columns) == 13


def test_read_FE_max_min_not_swapped_regardless_of_chronological_order(tmp_path):
    path = tmp_path / "BL_20.0_Fatigue.txt"
    # Event 1: the minimum occurs before the maximum (min written on line 1).
    # Event 2: the maximum occurs before the minimum (max written on line 1).
    path.write_text(
        "        1000.00\t         100.00\t     10.00\n"
        "              3\t         150.00\t     50.00\n"
        "        2000.00\t         200.00\t     60.00\n"
        "              4\t         250.00\t      5.00\n"
    )

    df = read_FE(path)

    assert len(df) == 2
    assert df["No. Vehicles"].tolist() == [3, 4]

    assert df["Effect 1 Max Time"].iloc[0] == 150.0
    assert df["Effect 1 Max Amplitude"].iloc[0] == 50.0
    assert df["Effect 1 Min Time"].iloc[0] == 100.0
    assert df["Effect 1 Min Amplitude"].iloc[0] == 10.0

    assert df["Effect 1 Max Time"].iloc[1] == 200.0
    assert df["Effect 1 Max Amplitude"].iloc[1] == 60.0
    assert df["Effect 1 Min Time"].iloc[1] == 250.0
    assert df["Effect 1 Min Amplitude"].iloc[1] == 5.0


def test_read_FE_empty_file(tmp_path):
    path = tmp_path / "BL_20.0_Fatigue.txt"
    path.write_text("")

    df = read_FE(path)

    assert len(df) == 0
    assert list(df.columns) == ["Start Time", "No. Vehicles"]


def test_read_AE_empty_file(tmp_path):
    path = tmp_path / "BL_20.0_AllEvents.txt"
    path.write_text("")
    df = read_AE(path)
    assert len(df) == 0
    assert list(df.columns) == ["Start Time", "No. Vehicles"]


@pytest.mark.parametrize("heading", ["NO. TRUCKS", "NO. VEHICLES"])
def test_read_TH_vehicle_count(tmp_path, heading):
    path = tmp_path / "TH_20.txt"
    path.write_text(f"TIME (s)\t{heading}\tEFFECTS\n1.250\t3\t42.0\n")
    df = read_TH(path)
    assert df["No. Vehicles"].tolist() == [3]


def test_read_TH_empty_file(tmp_path):
    path = tmp_path / "TH_20.0.txt"
    path.write_text("")
    df = read_TH(path)
    assert len(df) == 0
    assert list(df.columns) == ["Time", "No. Vehicles"]


def test_read_POT_C_empty_file(tmp_path):
    path = tmp_path / "PT_C_20.0.txt"
    path.write_text("")
    df = read_POT_C(path)
    assert len(df) == 0
    assert list(df.columns) == ["Block"]


def test_read_POT_S_empty_file(tmp_path):
    path = tmp_path / "PT_S_20.0_1.txt"
    path.write_text("")
    df = read_POT_S(path)
    assert len(df) == 0
    assert list(df.columns) == ["Peak Index", "Time", "No. Vehicles", "Peak Value"]


def test_read_FR_empty_file(tmp_path):
    path = tmp_path / "FR_20.0_1.txt"
    path.write_text("")
    df = read_FR(path)
    assert len(df) == 0
    assert list(df.columns) == ["Amplitude", "No. Cycles"]


def test_read_BM_S_empty_file(tmp_path):
    path = tmp_path / "BM_S_20.0_1.txt"
    path.write_text("")
    df = read_BM_S(path)
    assert len(df) == 0
    assert list(df.columns) == ["Block Index"]


def test_read_E_IS_empty_file(tmp_path):
    path = tmp_path / "SS_IS_20.0_1.txt"
    path.write_text("")
    df = read_E_IS(path)
    assert len(df) == 0
    assert list(df.columns) == [
        "Index",
        "Time",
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


@pytest.mark.parametrize("reader, prefix", [(read_E_IS, "1 60"), (read_E_CS, "1")])
def test_read_windows_statistics(tmp_path, reader, prefix):
    path = tmp_path / "statistics.txt"
    path.write_text(
        "header\n"
        f"{prefix} 1 1 1 400 400 400 -nan(ind) -nan(ind) -nan(ind) -nan(ind) 1\n"
    )

    df = reader(path)
    assert df.loc[0, "Mean"] == 400.0
    assert df[["Std Dev", "Variance", "Skewness", "Kurtosis"]].isna().all().all()


def test_read_E_IS_invalid_statistic(tmp_path):
    path = tmp_path / "statistics.txt"
    path.write_text("header\n1 60 1 1 1 400 400 400 0 0 invalid 0 1\n")
    with pytest.raises(ValueError):
        read_E_IS(path)


def test_read_E_CS_empty_file(tmp_path):
    path = tmp_path / "SS_CS_20.0_1.txt"
    path.write_text("")
    df = read_E_CS(path)
    assert len(df) == 0
    assert list(df.columns) == [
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


@pytest.mark.parametrize(
    "reader", [read_event_file, read_BM_All, read_BM_V, read_POT_V]
)
def test_read_event_file_family_empty_file(tmp_path, reader):
    path = tmp_path / "BM_V_20.0_1.txt"
    path.write_text("")
    df = reader(path)
    assert len(df) == 0
    assert list(df.columns) == [
        "Index",
        "Effect",
        "Value",
        "Time",
        "Position on Bridge",
        "No. Vehicles",
        "Vehicles",
    ]


def test_read_AE_has_no_vehicles_column(tmp_path):
    path = tmp_path / "BL_20.0_AllEvents.txt"
    path.write_text("100.000\t3\t50.0\n")
    df = read_AE(path)
    assert "No. Vehicles" in df.columns
    assert df["No. Vehicles"].iloc[0] == 3


def test_read_event_file_has_no_vehicles_column(tmp_path):
    vehicles = pb.garage.read_garage_file(garage_path=GARAGE, garage_format=4)[:3]
    path = tmp_path / "BM_V_20.0_1.txt"
    path.write_text(_event_file_text(vehicles, tmp_path))
    df = read_event_file(path, 4)
    assert "No. Vehicles" in df.columns
    assert df["No. Vehicles"].iloc[0] == 3
    assert len(df["Vehicles"].iloc[0]) == 3


def test_read_FE_has_no_vehicles_column(tmp_path):
    path = tmp_path / "BL_20.0_Fatigue.txt"
    path.write_text("1000.00\t100.00\t10.00\n3\t150.00\t50.00\n")
    df = read_FE(path)
    assert "No. Vehicles" in df.columns
    assert df["No. Vehicles"].iloc[0] == 3


def test_read_E_CS_keeps_no_trucks_column(tmp_path):
    # E_cumulative_statistics genuinely reports truck counts; must not rename.
    path = tmp_path / "SS_CS_20.0_1.txt"
    path.write_text("header\n" "1 10 8 5 1.0 5.0 3.0 0.5 0.25 0.1 -0.2 0 0 0\n")
    df = read_E_CS(path)
    assert "No. Trucks" in df.columns
    assert df["No. Trucks"].iloc[0] == 5


def test_read_POT_S_peak_index_offset_by_start_line(tmp_path):
    path = tmp_path / "PT_S_20.0_1.txt"
    path.write_text(
        "1 100 2 50\n" "2 200 2 51\n" "3 1300 3 53\n" "4 1400 3 54\n" "5 1500 2 55\n"
    )

    df = read_POT_S(path, start_line=3, no_lines=2)

    assert df["Peak Index"].tolist() == [3, 4]
    assert df["Time"].tolist() == [1300, 1400]
    assert df["Peak Value"].tolist() == [53, 54]


def test_read_event_file_parses_vehicles_in_the_written_format(tmp_path):
    # The C++ event writers serialise the event vehicles with
    # Output.VehicleFile.FILE_FORMAT (default 4 = MON), so parsing them as
    # CASTOR silently mis-reads every axle count and weight.
    vehicles = pb.garage.read_garage_file(garage_path=GARAGE, garage_format=4)[:2]
    path = tmp_path / "BM_V_20.0_1.txt"
    path.write_text(_event_file_text(vehicles, tmp_path))

    df = read_event_file(path, file_format=4)

    read_vehicles = df["Vehicles"].iloc[0]
    assert [v.get_no_axles() for v in read_vehicles] == [v.get_no_axles() for v in vehicles]
    # MON stores weights as integer kg, so the round trip is exact to 0.01 kN.
    assert [v.get_gvw() for v in read_vehicles] == pytest.approx(
        [v.get_gvw() for v in vehicles], abs=0.01
    )


def test_read_BM_S_pads_short_rows_with_zero(tmp_path):
    # a block's row lists one value per bucket the block opened; a shorter row
    # had no event of the missing sizes, which the engine writes as 0.0 when it
    # did open the bucket, so the reader pads with that value rather than NaN
    path = tmp_path / "BM_S_20.0_1.txt"
    path.write_text("1\t10\n2\t12\t20\n3\n")
    df = read_BM_S(path)
    assert list(df.columns) == ["Block Index", "1-Truck Event", "2-Truck Event"]
    assert df["1-Truck Event"].tolist() == [10.0, 12.0, 0.0]
    assert df["2-Truck Event"].tolist() == [0.0, 20.0, 0.0]
    assert not df.isna().any().any()


@pytest.mark.parametrize(
    "key, file_name",
    [
        ("BM_by_no_trucks", "BM_V_20.0_1.txt"),
        ("BM_by_mixed", "BM_V_20.0_All.txt"),
        ("POT_vehicle", "PT_V_20.0_1.txt"),
    ],
)
def test_read_data_parses_event_vehicles_in_the_configured_format(
    tmp_path, key, file_name
):
    vehicles = pb.garage.read_garage_file(garage_path=GARAGE, garage_format=4)[:2]
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    (run_dir / file_name).write_text(_event_file_text(vehicles, tmp_path))

    output_config = pb.OutputConfig()
    output_config.set_vehicle_file_output(vehicle_file_format=4)
    output_config.set_BM_output(write_vehicle=True, write_mixed=True)
    output_config.set_POT_output(write_vehicle=True)

    data = _OutputManager(tmp_path, "run", output_config).read_data(key)

    read_vehicles = data[Path(file_name).stem]["Vehicles"].iloc[0]
    assert [v.get_no_axles() for v in read_vehicles] == [v.get_no_axles() for v in vehicles]
    assert [v.get_gvw() for v in read_vehicles] == pytest.approx(
        [v.get_gvw() for v in vehicles], abs=0.01
    )


# This complete MON record has five whitespace-separated fields, like an effect.
MON_VEHICLE = "        115102010102030000 2 2 2300010014500101000110001050012000    0"
EFFECT = "        1     500.0          100.0     10.00   1"


@pytest.mark.parametrize("reader", [read_BM_All, read_BM_V, read_POT_V])
def test_read_event_file_five_field_vehicle(tmp_path, reader):
    path = tmp_path / "events.txt"
    path.write_text(
        f"1\n{EFFECT}\n{MON_VEHICLE}\n2 400.0 99.0 8.0 0\n2\n{EFFECT}\n{MON_VEHICLE}\n"
    )
    df = reader(path, file_format=4)
    assert df["Index"].tolist() == [1, 1, 2]
    assert df["Effect"].tolist() == [1, 2, 1]
    assert [len(vehicles) for vehicles in df["Vehicles"]] == [1, 0, 1]
    assert df["Vehicles"].iloc[0][0].get_no_axles() == 2


@pytest.mark.parametrize("record", ["", MON_VEHICLE[:-1], "2\n", EFFECT])
def test_read_event_file_truncated_vehicle(tmp_path, record):
    path = tmp_path / "events.txt"
    path.write_text(f"1\n{EFFECT}\n{record}")
    with pytest.raises(ValueError, match="Truncated vehicle"):
        read_event_file(path, file_format=4)


@pytest.mark.parametrize("file_format", [1, 2, 3, 4])
def test_read_data_keeps_original_vehicle_format(tmp_path, file_format):
    vehicles = pb.garage.read_garage_file(garage_path=GARAGE, garage_format=4)[:1]
    run_dir = tmp_path / "run"
    run_dir.mkdir()
    path = run_dir / "BM_V_20_All.txt"
    pb.garage.write_garage_file(vehicles, path, file_format)
    path.write_text(f"1\n{EFFECT}\n" + path.read_text())

    config = pb.OutputConfig()
    config.set_vehicle_file_output(vehicle_file_format=file_format)
    config.set_BM_output(write_mixed=True)
    output = _OutputManager(tmp_path, "run", config)
    config.set_vehicle_file_output(vehicle_file_format=1 if file_format == 4 else 4)
    df = output.read_data("BM_by_mixed")[path.stem]
    vehicle = df["Vehicles"].iloc[0][0]
    assert vehicle.get_no_axles() == vehicles[0].get_no_axles()
    assert vehicle.get_gvw() == pytest.approx(vehicles[0].get_gvw(), abs=0.5)


def test_read_TS_legacy_axle_counts(tmp_path):
    path = tmp_path / "FlowData_1_1.txt"
    path.write_text(
        "Hour #Vehicles #Trucks #Cars 2-Axles 3-Axles 4-Axles 5-Axles\n"
        "1 10 5 5 2 1 1 1\n"
    )
    df = read_TS(path)
    assert df.columns[4:].tolist() == ["2-Axles", "3-Axles", "4-Axles", "5-Axles"]
    assert df.iloc[0, 4:].tolist() == [2, 1, 1, 1]


@pytest.mark.parametrize("data,start_line", [("", 1), ("1\t0\t0\t\n", 2)])
def test_read_POT_C_empty_window(tmp_path, data, start_line):
    path = tmp_path / "PT_C_20.txt"
    path.write_text("Block\tLE 1\tLE 2\t\n" + data)
    df = read_POT_C(path, start_line=start_line)
    assert df.empty
    assert df.columns.tolist() == ["Block", "Effect 1", "Effect 2"]


def test_vehicle_dataframe_dates():
    vehicle = pb.Vehicle(no_axles=2)
    vehicle.set_axle_weights([50.0, 60.0])
    vehicle.set_axle_spacings([4.0, 0.0])
    vehicle.set_axle_widths([2.0, 2.0])
    time = (2 * 250 + 3 * 25 + 16) * 86400 + 12.5
    vehicle.set_time(time)
    assert vehicle._get_all_properties()[1:4] == (17, 4, 2)
    df = pb.utils.vehicle_list_to_df([vehicle])
    assert df.columns[:4].tolist() == ["Head", "Year", "Month", "Day"]
    assert df.loc[0, ["Year", "Month", "Day"]].tolist() == [2, 4, 17]
    restored = pb.utils.df_to_vehicle_list(df[df.columns[::-1]])[0]
    assert restored.get_time() == time
    assert restored._get_all_properties()[1:4] == (17, 4, 2)
