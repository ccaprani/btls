"""
Output integrity: block and interval indices, silent intervals, statistics cross-checks.
"""

import pybtls as pb
import pytest
from pathlib import Path
from utils import remove_folder

NO_DAY = 2


def _make_bridge():
    inf_line = pb.InfluenceLine(IL_type="built-in")
    inf_line.set_IL(id=1, length=20.0)
    bridge = pb.Bridge(length=20.0, no_lane=2)
    bridge.add_load_effect(inf_line_surf=inf_line, threshold=5.0)
    return bridge


def _make_traffic(trucks_per_hour: list[int]):
    garage = pb.garage.read_garage_file(
        garage_path=Path(__file__).parent / "test_data/garage.txt", garage_format=4
    )
    kernel = [[1.0, 0.08], [1.0, 0.05], [1.0, 0.02]]
    traffic_gen = pb.TrafficGenerator(no_lane=2)
    for lane_index, lane_dir in ((1, 1), (2, 2)):
        lfc = pb.LaneFlowComposition(lane_index=lane_index, lane_dir=lane_dir)
        lfc.assign_lane_data(
            hourly_truck_flow=trucks_per_hour,
            hourly_car_flow=[2] * 24,
            hourly_speed_mean=[40 / 3.6 * 10] * 24,
            hourly_speed_std=[5.0] * 24,
            hourly_truck_composition=[[25.0, 25.0, 25.0, 25.0] for _ in range(24)],
        )
        traffic_gen.add_lane(
            vehicle_gen=pb.VehicleGenGarage(garage=garage, kernel=kernel),
            headway_gen=pb.HeadwayGenFreeflow(),
            lfc=lfc,
        )
    traffic_gen.set_start_time(0.0)
    return traffic_gen


def _run(
    traffic, out_dir: Path, tag: str, interval_size: int = 3600, pot_secs: int = 0
):
    output_config = pb.OutputConfig()
    output_config.set_event_output(write_each_event=True)
    output_config.set_BM_output(
        write_vehicle=False, write_summary=True, write_mixed=False
    )
    output_config.set_POT_output(
        write_vehicle=False,
        write_summary=False,
        write_counter=True,
        POT_size_days=0 if pot_secs else 1,
        POT_size_secs=pot_secs,
        buffer_size=2,  # flush closed blocks during silent gaps
    )
    output_config.set_stats_output(
        write_flow_stats=False,
        write_overall=True,
        write_intervals=True,
        interval_size=interval_size,
    )

    sim = pb.Simulation(output_dir=out_dir)
    sim.add_sim(
        bridge=_make_bridge(),
        traffic=traffic,
        no_day=NO_DAY,
        output_config=output_config,
        time_step=0.1,
        min_gvw=35,
        tag=tag,
        seed=99,
    )
    sim.run(no_core=1)
    return sim.get_output()[tag]


@pytest.fixture(scope="module")
def outputs():
    root = Path(__file__).parent / "temp_integrity"
    remove_folder(root)
    # "sparse": ~1 truck/h with 10-min intervals/blocks, so many intervals
    # carry no events - exercises the silent-block paths.
    # NB zero hourly flow is not usable here: it permanently silences the lane.
    results = {
        "busy": _run(_make_traffic([60] * 24), root, "busy"),
        "sparse": _run(
            _make_traffic([1] * 24), root, "sparse", interval_size=600, pot_secs=600
        ),
    }
    yield results
    remove_folder(root)


def test_interval_indices_complete_and_aligned(outputs):
    # Every interval of the simulation must be present exactly once.
    data = outputs["busy"].read_data("E_interval_statistics")
    for df in data.values():
        assert df["Index"].tolist() == list(range(1, NO_DAY * 24 + 1))
        assert df["Time"].tolist() == [3600 * i for i in range(1, NO_DAY * 24 + 1)]

    data = outputs["sparse"].read_data("E_interval_statistics")
    for df in data.values():
        assert df["Index"].tolist() == list(range(1, NO_DAY * 144 + 1))


def test_block_indices_complete_and_aligned(outputs):
    data = outputs["busy"].read_data("POT_counter")
    for df in data.values():
        assert df["Block"].tolist() == list(range(1, NO_DAY + 1))

    data = outputs["sparse"].read_data("POT_counter")
    for df in data.values():
        assert df["Block"].tolist() == list(range(1, NO_DAY * 144 + 1))

    for which in ("busy", "sparse"):
        data = outputs[which].read_data("BM_summary")
        for df in data.values():
            assert df["Block Index"].tolist() == list(range(1, NO_DAY + 1))


def test_silent_intervals_have_zero_events(outputs):
    # With ~1 truck/h and 10-minute intervals, most intervals carry no
    # events - they must exist with No. Events == 0 rather than shifting
    # later events into earlier rows.
    data = outputs["sparse"].read_data("E_interval_statistics")
    for df in data.values():
        empty = df[df["No. Events"] == 0]
        assert len(empty) > len(df) / 2
        assert (empty["Mean"] == 0.0).all()
        assert (empty["Std Dev"] == 0.0).all()


def test_interval_stats_sum_to_cumulative(outputs):
    out = outputs["busy"]
    intervals = next(iter(out.read_data("E_interval_statistics").values()))
    stats = next(iter(out.read_data("E_cumulative_statistics").values()))
    assert intervals["No. Events"].sum() == stats["No. Events"].sum()
