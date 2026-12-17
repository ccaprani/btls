"""CPU day chunks use independent streams and return one result per request."""

from threading import Lock

import pandas as pd
import pybtls as pb
import pytest


def _traffic():
    truck = pb.Vehicle(no_axles=2)
    truck.set_axle_weights([196.2, 196.2])
    truck.set_axle_spacings([4.0, 0.0])
    truck.set_axle_widths([2.0, 2.0])
    lane = pb.LaneFlowComposition(lane_index=1, lane_dir=1)
    lane.assign_lane_data(hourly_truck_flow=[1] * 24, hourly_car_flow=[0] * 24)
    traffic = pb.TrafficGenerator(no_lane=1)
    traffic.add_lane(
        vehicle_gen=pb.VehicleGenNominal(truck, [0.2, 0.0]),
        headway_gen=pb.HeadwayGenConstant(72.0, 3600.0),
        lfc=lane,
    )
    traffic.set_gvm_limit(
        40.0,
        adherence_probability=1.0,
        adherence_cov=0.0,
        enforcement_uptime=0.0,
        enforcement_tolerance_t=0.0,
        enforcement_uncertainty_t=0.0,
    )
    return traffic


def _run(root, cores):
    il = pb.InfluenceLine(IL_type="built-in")
    il.set_IL(id=1, length=20.0)
    bridge = pb.Bridge(length=20.0, no_lane=1)
    bridge.add_load_effect(il, threshold=0.0)
    cfg = pb.OutputConfig()
    cfg.set_BM_output(
        write_vehicle=True, write_mixed=True, write_summary=True, write_coincident=True
    )
    cfg.set_POT_output(
        write_vehicle=True,
        write_summary=True,
        write_counter=True,
        write_coincident=True,
        buffer_size=4,
    )
    cfg.set_stats_output(
        write_flow_stats=True, write_intervals=True, write_overall=True
    )
    cfg.set_fatigue_output(write_fatigue_event=True, write_rainflow_output=True)
    cfg.set_event_output(write_time_history=True, write_each_event=True)
    cfg.set_vehicle_file_output(write_vehicle_file=True)
    sim = pb.Simulation(root)
    sim.add_sim(bridge, _traffic(), 2, cfg, no_chunk=2, seed=42, tag="split")
    assert not cfg._Output.Fatigue.WRITE_RAINFLOW_RESIDUALS
    sim.add_sim(traffic=_traffic(), no_day=1, output_config=cfg, seed=42)
    assert sim.get_no_sim() == 2
    # Sending the whole Simulation with each task would try to pickle this.
    sim._lock = Lock()
    sim.run(no_core=cores)
    assert list(sim.get_output()) == ["split", "Sim_2"]
    return sim.get_output()["split"]


def test_independent_chunks_reproduce_across_core_counts(tmp_path):
    single = _run(tmp_path / "serial", 1)
    pooled = _run(tmp_path / "pool", 2)
    path = tmp_path / "result.pkl"
    pb.save_output({"split": pooled}, path)
    pooled = pb.load_output(path)["split"]
    assert pooled.master_seed == 42
    assert pooled.no_chunk == 2
    for key in (
        "time_history",
        "all_events",
        "E_interval_statistics",
        "E_cumulative_statistics",
        "fatigue_events",
        "POT_summary",
        "traffic",
        "traffic_statistics",
        "BM_summary",
        "BM_coincident",
        "POT_coincident",
        "POT_counter",
        "fatigue_rainflow",
    ):
        expected = single.read_data(key)
        actual = pooled.read_data(key)
        assert actual.keys() == expected.keys()
        for name in expected:
            pd.testing.assert_frame_equal(actual[name], expected[name])

    for key in ("BM_by_mixed", "BM_by_no_trucks", "POT_vehicle"):
        for frame in pooled.read_data(key).values():
            assert frame["Time"].max() > 86400
            assert frame["Vehicles"].iloc[-1][0].get_time() > 86400

    # The midnight arrival counts in hour 24. Its crossing has no duration
    # left in this chunk, so it opens no extra event or block.
    (traffic,) = pooled.read_data("traffic").values()
    assert len(traffic) == 48
    assert traffic["GVW"].max() <= 40 * 9.81 + 0.1
    assert traffic["GVW"].tolist()[:24] != traffic["GVW"].tolist()[24:]
    (flow,) = pooled.read_data("traffic_statistics").values()
    assert flow["Hour"].tolist() == list(range(1, 49))
    assert flow["No. Vehicles"].tolist() == [1] * 48
    (bm,) = pooled.read_data("BM_coincident").values()
    assert bm["Index"].tolist() == [1, 2]
    (pot,) = pooled.read_data("POT_coincident").values()
    assert pot["Index"].tolist() == list(range(1, 47))
    assert pot["Time"].is_monotonic_increasing
    assert pot["Time"].iloc[22] < 86400 < pot["Time"].iloc[23]


def test_invalid_chunks_are_rejected_before_queueing(tmp_path):
    sim = pb.Simulation(tmp_path)
    cfg = pb.OutputConfig()
    traffic = _traffic()

    def add(count=2, days=2, source=traffic):
        sim.add_sim(traffic=source, no_day=days, no_chunk=count, output_config=cfg)

    for count in (0, -1, 1.5, True):
        with pytest.raises(ValueError, match="no_chunk"):
            add(count=count)
    for days in (0, None, 3):
        with pytest.raises(ValueError, match="no_day"):
            add(days=days)
    recorded = pb.TrafficLoader(1)
    vehicle = pb.Vehicle(no_axles=2)
    vehicle.set_direction(1)
    vehicle.set_local_lane(1)
    vehicle.set_velocity(20.0)
    vehicle.set_time(1.0)
    recorded.add_traffic([vehicle])
    with pytest.raises(ValueError, match="TrafficGenerator"):
        add(source=recorded)
    traffic.set_start_time(1.0)
    with pytest.raises(ValueError, match="start time"):
        add()
    traffic.set_start_time(0.0)
    cfg.set_BM_output(block_size_days=2, write_coincident=True)
    with pytest.raises(ValueError, match="BM block"):
        add()
    cfg.set_BM_output(block_size_days=1, write_coincident=True)
    cfg.set_POT_output(write_counter=True, POT_size_days=2)
    with pytest.raises(ValueError, match="POT block"):
        add()
    cfg.set_POT_output(write_counter=True)
    cfg.set_stats_output(write_intervals=True, interval_size=123)
    with pytest.raises(ValueError, match="statistics interval"):
        add()
    assert sim.get_no_sim() == 0


def test_chunk_directories_are_distinct_and_inside_root(tmp_path):
    sim = pb.Simulation(tmp_path)
    cfg = pb.OutputConfig()
    for tag in ("", "../escape", str(tmp_path / "absolute")):
        with pytest.raises(ValueError, match="output root"):
            sim.add_sim(
                traffic=_traffic(), no_day=2, no_chunk=2, output_config=cfg, tag=tag
            )
    sim.add_sim(traffic=_traffic(), no_day=2, no_chunk=2, output_config=cfg, tag="a")
    with pytest.raises(ValueError, match="separate output directories"):
        sim.add_sim(traffic=_traffic(), no_day=1, output_config=cfg, tag="a/chunk_000")
