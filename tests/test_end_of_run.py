import pybtls as pb
import pytest
import subprocess
import sys
from pathlib import Path
from utils import make_il7_bridge, loader_from_rows

_INVALID_RUN_SCRIPT = """
import sys
from pathlib import Path
import pybtls as pb
from utils import loader_from_rows, make_il7_bridge

root, case, message = sys.argv[1:]
speed = {"zero_speed": 0.0, "nan_speed": float("nan"), "inf_speed": float("inf")}
step = {"zero_step": 0.0, "nan_step": float("nan"), "tiny_step": 1e-18}
traffic = loader_from_rows([(10.0, 100.0, speed.get(case, 1.0))])
bridge = pb.Bridge(length=20.0, no_lane=1) if case == "no_effects" else make_il7_bridge()
cfg = pb.OutputConfig()
cfg.set_BM_output(write_mixed=True)
sim = pb.Simulation(output_dir=Path(root))
sim.add_sim(bridge=bridge, traffic=traffic, no_day=1, output_config=cfg,
            time_step=step.get(case, 0.1), min_gvw=10, tag=case)
cwd = Path.cwd()
try:
    sim.run(no_core=1)
except ValueError as exc:
    assert message in str(exc), exc
    assert Path.cwd() == cwd
else:
    raise AssertionError("Invalid simulation completed")
"""


def _run_loader(root, tag, rows, cfg, min_gvw=10):
    """Simulate one day of the rows; return its output manager."""
    sim = pb.Simulation(output_dir=Path(root))
    sim.add_sim(
        bridge=make_il7_bridge(),
        traffic=loader_from_rows(rows),
        no_day=1,
        output_config=cfg,
        time_step=0.1,
        min_gvw=min_gvw,
        tag=tag,
    )
    sim.run(no_core=1)
    return sim.get_output()[tag]


def _config(**buffer):
    cfg = pb.OutputConfig()
    cfg.set_stats_output(
        write_overall=True, write_intervals=True, write_flow_stats=True, **buffer
    )
    cfg.set_POT_output(write_summary=True, write_counter=True, **buffer)
    cfg.set_BM_output(write_summary=True, **buffer)
    return cfg


def _nominal_truck():
    v = pb.Vehicle(no_axles=2)
    v.set_axle_weights([100.0, 100.0])
    v.set_axle_spacings([4.0, 0.0])
    v.set_axle_widths([2.0, 2.0])
    return v


def test_late_events_buffer_size(tmp_path):
    # Both trucks arrive before midnight. The 200 kN truck is alone only
    # after the first truck leaves the bridge on day 2.
    rows = [(0.0, 1.0), (86395.0, 100.0), (86399.0, 200.0), (86400.5, 1.0)]
    out = {
        size: _run_loader(tmp_path, f"buffer-{size}", rows, _config(buffer_size=size))
        for size in (1, 10000)
    }
    for key in (
        "BM_summary",
        "POT_counter",
        "E_cumulative_statistics",
        "E_interval_statistics",
        "traffic_statistics",
    ):
        small = out[1].read_data(key)
        large = out[10000].read_data(key)
        assert small.keys() == large.keys()
        for stem in small:
            # Undefined moments compare equal when NaNs occur in the same cells.
            assert small[stem].equals(large[stem]), stem

    bm = out[1].read_data("BM_summary")["BM_S_20_Eff_1"]
    assert bm["Block Index"].tolist() == [1, 2]
    assert bm["1-Truck Event"].tolist() == [100.0, 200.0]
    assert bm["2-Truck Event"].tolist() == [300.0, 0.0]
    counter = out[1].read_data("POT_counter")["PT_C_20"]
    assert counter["Block"].tolist() == [1, 2]
    assert counter["Effect 1"].tolist() == [2, 1]
    intervals = out[1].read_data("E_interval_statistics")["SS_S_20_Eff_1"]
    assert intervals["Index"].tolist() == list(range(1, 26))
    assert intervals["No. Events"].tolist() == [0] * 23 + [2, 1]
    flow = out[1].read_data("traffic_statistics")["FlowData_1_1"]
    assert flow["No. Vehicles"].tolist() == [1] + [0] * 22 + [2]


def test_recorded_traffic_cut_by_no_day(tmp_path):
    # The last truck crosses in full; the car after the end is not in the run
    rows = [(0.0, 1.0), (86390.0, 100.0), (86420.0, 1.0)]
    out = _run_loader(tmp_path, "cpu", rows, _config())
    assert out.read_data("BM_summary")["BM_S_20_Eff_1"]["1-Truck Event"].tolist() == [
        100.0
    ]
    assert len(out.read_data("POT_summary")["PT_S_20_Eff_1"]) == 1
    assert len(out.read_data("traffic_statistics")["FlowData_1_1"]) == 24


def test_recorded_traffic_end_of_file(tmp_path):
    # Events [10, 20), [20, 31), [31, 41) s and one for the third truck
    rows = [(10.0, 100.0), (20.0, 100.0), (100.0, 100.0)]
    out = _run_loader(tmp_path, "cpu", rows, _config(), min_gvw=0)
    n_events = int(out.read_data("E_cumulative_statistics")["SS_C_20"]["No. Events"][0])
    assert n_events == 4
    assert len(out.read_data("POT_summary")["PT_S_20_Eff_1"]) == 4


def test_light_arrivals_do_not_end_events(tmp_path):
    # Cars below min_gvw arrive while the truck is on the bridge
    rows = [(0.0, 100.0), (5.0, 1.0), (10.0, 1.0), (30.0, 1.0)]
    out = _run_loader(tmp_path, "cpu", rows, _config())
    stats = out.read_data("E_cumulative_statistics")["SS_C_20"]
    assert int(stats["No. Events"][0]) == 1
    assert len(out.read_data("POT_summary")["PT_S_20_Eff_1"]) == 1
    flow = out.read_data("traffic_statistics")["FlowData_1_1"]
    assert int(flow["No. Cars"].iloc[0]) == 3


def test_generated_traffic_end_time(tmp_path):
    # One lane, a truck every 1000 s
    lfc = pb.LaneFlowComposition(lane_index=1, lane_dir=1)
    lfc.assign_lane_data(
        hourly_truck_flow=[100] * 24,
        hourly_car_flow=[0] * 24,
        hourly_speed_mean=[100] * 24,
        hourly_speed_std=[0] * 24,
        hourly_truck_composition=[[25.0, 25.0, 25.0, 25.0] for _ in range(24)],
    )
    traffic = pb.TrafficGenerator(no_lane=1)
    traffic.add_lane(
        vehicle_gen=pb.VehicleGenNominal(
            nominal_vehicle=_nominal_truck(), COV_list=[0.0, 0.0]
        ),
        headway_gen=pb.HeadwayGenConstant(constant_speed=36.0, constant_gap=1000.0),
        lfc=lfc,
    )
    traffic.set_start_time(0.0)

    cfg = pb.OutputConfig()
    cfg.set_vehicle_file_output(write_vehicle_file=True, vehicle_file_format=4)

    sim = pb.Simulation(output_dir=tmp_path)
    sim.add_sim(traffic=traffic, no_day=1, output_config=cfg, tag="gen")
    sim.run(no_core=1)

    vehicles = pb.garage.read_garage_file(
        garage_path=tmp_path / "gen" / "output_traffic.txt", garage_format=4
    )
    times = [v.get_time() for v in vehicles]
    assert max(times) <= 86400.0
    assert max(times) > 86400.0 - 3600.0
    # 86.4 arrivals in the day, give or take the first
    assert abs(len(times) - 86400.0 / 1000.0) <= 1.0


@pytest.mark.parametrize(
    "case, message",
    [
        ("zero_speed", "non-positive velocity"),
        ("nan_speed", "non-finite"),
        ("inf_speed", "non-finite"),
        ("zero_step", "time step"),
        ("nan_step", "time step"),
        ("tiny_step", "too small"),
        ("no_effects", "at least one load effect"),
    ],
)
def test_invalid_final_crossing(tmp_path, case, message):
    # Isolate native crashes and infinite loops from the test runner.
    proc = subprocess.run(
        [sys.executable, "-c", _INVALID_RUN_SCRIPT, str(tmp_path), case, message],
        cwd=Path(__file__).parent,
        capture_output=True,
        text=True,
        timeout=30,
    )
    assert proc.returncode == 0, proc.stderr


def test_flow_only_without_load_effects(tmp_path):
    cfg = pb.OutputConfig()
    cfg.set_stats_output(write_flow_stats=True)
    sim = pb.Simulation(output_dir=tmp_path)
    sim.add_sim(
        bridge=pb.Bridge(length=20.0, no_lane=1),
        traffic=loader_from_rows([(10.0, 100.0)]),
        output_config=cfg,
        tag="flow",
    )
    sim.run(no_core=1)
    flow = sim.get_output()["flow"].read_data("traffic_statistics")["FlowData_1_1"]
    assert flow["No. Vehicles"].sum() == 1
