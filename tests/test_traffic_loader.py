from pathlib import Path

import pytest
import pybtls as pb


def make_vehicle(t, weight, speed=1.0):
    vehicle = pb.Vehicle(no_axles=2)
    vehicle.set_axle_weights([weight / 2] * 2)
    vehicle.set_axle_spacings([1.0, 0.0])
    vehicle.set_axle_widths([2.0, 2.0])
    vehicle.set_time(t)
    vehicle.set_velocity(speed)
    return vehicle


def _lane2_only_loader(tmp_path):
    # a two-lane recording whose lane 1 is empty: dir-1 local-lane-2 vehicles
    src = Path(__file__).parent / "test_data/test_traffic_file.txt"
    vehicles = pb.garage.read_garage_file(garage_path=src, garage_format=4)
    lane2 = [v for v in vehicles if v.get_direction() == 1 and v.get_local_lane() == 2][
        :20
    ]
    traffic_file = tmp_path / "lane2_only.txt"
    pb.garage.write_garage_file(lane2, traffic_file, 4)
    loader = pb.TrafficLoader(no_lane=2)
    loader.add_traffic(traffic=traffic_file, traffic_format=4)
    return loader


def test_traffic_loader_empty_lane_warns_and_continues():
    vehicle = pb.Vehicle(no_axles=1)
    vehicle.set_axle_weights([100.0])
    vehicle.set_axle_spacings([0.0])
    vehicle.set_axle_widths([2.0])
    vehicle.set_direction(1)
    vehicle.set_local_lane(1)
    vehicle.set_time(0.0)

    # Directly drive _get_traffic_loader() with lane 1 populated and lane 2
    # empty, bypassing add_traffic()'s file/list-derived lane-count logic
    # (which cannot leave the last lane empty).
    traffic_loader = pb.TrafficLoader(no_lane=2)
    traffic_loader._no_lane_dir_1 = 2
    traffic_loader._no_lane_dir_2 = 0
    traffic_loader._lanes_vehicles = [[vehicle], []]

    with pytest.warns(UserWarning):
        loader_list = traffic_loader._get_traffic_loader()

    assert len(loader_list) == 2
    # Standalone BTLS schedules all lanes by this C++ arrival time.
    assert loader_list[1].getNextArrivalTime() == pb.OutputConfig()._Time.LONG_TIME
    assert loader_list[1].getNextArrivalTime() > loader_list[0].getNextArrivalTime()
    loader_list[0].getNextVehicle()
    assert loader_list[1].getNextArrivalTime() == loader_list[0].getNextArrivalTime()


def test_traffic_loader_empty_lane_sim_still_processes_vehicles(tmp_path):
    """An empty first lane must not end the simulation before lane 2 runs."""
    src = Path(__file__).parent / "test_data/test_traffic_file.txt"
    vehicles = pb.garage.read_garage_file(garage_path=src, garage_format=4)
    # keep only dir-1 local-lane-2 vehicles: the file's max lane number stays
    # 2 (so add_traffic accepts no_lane=2) while global lane 1 has no vehicles
    lane2 = [v for v in vehicles if v.get_direction() == 1 and v.get_local_lane() == 2][
        :20
    ]
    traffic_file = tmp_path / "lane2_only.txt"
    pb.garage.write_garage_file(lane2, traffic_file, 4)

    loader = pb.TrafficLoader(no_lane=2)
    loader.add_traffic(
        traffic=traffic_file,
        traffic_format=4,
        use_average_speed=False,
        use_const_speed=True,
        const_speed_value=40.0,
    )

    il = pb.InfluenceLine(IL_type="built-in")
    il.set_IL(id=1, length=20.0)
    bridge = pb.Bridge(length=20.0, no_lane=2)
    bridge.add_load_effect(inf_line_surf=il, inf_weight=[1.0, 1.0], threshold=0.0)

    output_config = pb.OutputConfig()
    output_config.set_vehicle_file_output(
        write_vehicle_file=True,
        vehicle_file_format=4,
        vehicle_file_name="proof_traffic_file.txt",
    )

    sim = pb.Simulation(output_dir=tmp_path / "out")
    sim.add_sim(
        bridge=bridge,
        traffic=loader,
        output_config=output_config,
        time_step=0.5,
        min_gvw=35,
        tag="EmptyLane",
        track_progress=False,
    )
    sim.run(no_core=1)

    traffic_data = sim.get_output()["EmptyLane"].read_data("traffic")
    assert traffic_data, "no traffic output produced"
    df = next(iter(traffic_data.values()))
    # every vehicle read within the simulated window is written out
    assert len(df) == len(lane2), f"only {len(df)} of {len(lane2)} processed"


@pytest.mark.parametrize("active_lane", [[0], [3]], ids=["lane_0", "lane_3"])
def test_add_sim_active_lane_range(tmp_path, active_lane):
    # Lanes 0 and 3 are outside the two-lane recording
    sim = pb.Simulation(output_dir=tmp_path / "out")
    with pytest.raises(ValueError, match="active_lane must be"):
        sim.add_sim(
            traffic=_lane2_only_loader(tmp_path),
            output_config=pb.OutputConfig(),
            active_lane=active_lane,
        )


def test_add_sim_empty_active_lanes(tmp_path):
    sim = pb.Simulation(output_dir=tmp_path / "out")
    with pytest.raises(ValueError, match="No vehicles in any simulated lane."):
        sim.add_sim(
            traffic=_lane2_only_loader(tmp_path),
            output_config=pb.OutputConfig(),
            active_lane=[1],
        )


def test_active_lane_is_copied_when_queued(tmp_path):
    lane1 = make_vehicle(100.0, 100.0)
    lane2 = make_vehicle(800.0, 100.0)
    lane2.set_local_lane(2)
    loader = pb.TrafficLoader(no_lane=2)
    loader.add_traffic(traffic=[lane1, lane2])
    active = [1]
    cfg = pb.OutputConfig()
    cfg.set_vehicle_file_output(write_vehicle_file=True, vehicle_file_format=4)
    sim = pb.Simulation(output_dir=tmp_path)
    sim.add_sim(traffic=loader, output_config=cfg, active_lane=active, tag="selected")
    active[0] = 0
    sim.run(no_core=1)
    vehicles = pb.garage.read_garage_file(
        garage_path=tmp_path / "selected" / "output_traffic.txt", garage_format=4
    )
    assert [v.get_time() for v in vehicles] == [100.0]


def test_active_lane_empty_at_run_time(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    loader = _lane2_only_loader(tmp_path)
    sim = pb.Simulation(output_dir=tmp_path)
    sim.add_sim(traffic=loader, output_config=pb.OutputConfig(), active_lane=[2])
    loader._lanes_vehicles[1].clear()
    with pytest.warns(UserWarning), pytest.raises(ValueError, match="No vehicles"):
        sim.run(no_core=1)


@pytest.mark.parametrize(
    "shift, options, count",
    [
        (0, {}, 3),
        (0, {"no_day": None}, 3),
        (-3600, {}, 3),
        (0, {"no_day": 1}, 2),
    ],
)
def test_replay_duration_across_midnight(tmp_path, shift, options, count):
    # 23:50, 00:10 and 00:20. An explicit one-day simulation still processes
    # the first arrival after its nominal end before checking the clock again.
    times = [86400 + offset + shift for offset in (-600, 600, 1200)]
    vehicles = [make_vehicle(t, 100.0) for t in times]
    vehicles[1].set_local_lane(2)
    vehicles[2].set_local_lane(2)
    excluded = make_vehicle(times[-1] + 60, 100.0)
    excluded.set_local_lane(3)
    loader = pb.TrafficLoader(no_lane=3)
    loader.add_traffic(traffic=vehicles + [excluded])

    config = pb.OutputConfig()
    config.set_vehicle_file_output(write_vehicle_file=True, vehicle_file_format=4)
    sim = pb.Simulation(output_dir=tmp_path)
    sim.add_sim(
        traffic=loader,
        output_config=config,
        active_lane=[1, 2],
        tag="replay",
        track_progress=True,
        **options,
    )
    sim.run(no_core=1)
    recorded = pb.garage.read_garage_file(
        garage_path=tmp_path / "replay" / "output_traffic.txt", garage_format=4
    )
    assert [v.get_time() for v in recorded] == times[:count]
