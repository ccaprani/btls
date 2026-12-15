import pybtls as pb
import pytest


@pytest.mark.parametrize("buffer_size", [2, 10])
def test_skipped_blocks(tmp_path, buffer_size):
    # A two-event buffer flushes between the trucks at 225 s and 240 s.
    # Both belong to block 4, including the truck on its upper boundary.
    # The last vehicle is below min_gvw and lets the previous truck clear the bridge.
    vehicles = []
    for time in (10.0, 225.0, 240.0, 250.0, 270.0):
        vehicle = pb.Vehicle(no_axles=2)
        vehicle.set_time(time)
        vehicle.set_local_lane(1)
        vehicle.set_axle_weights([50.0, 50.0] if time < 270.0 else [5.0, 5.0])
        vehicle.set_axle_spacings([4.0, 0.0])
        vehicle.set_velocity(10.0)
        vehicles.append(vehicle)

    traffic = pb.TrafficLoader(no_lane=1)
    traffic.add_traffic(traffic=vehicles)

    inf_line = pb.InfluenceLine(IL_type="built-in")
    inf_line.set_IL(id=1, length=20.0)
    bridge = pb.Bridge(length=20.0, no_lane=1)
    bridge.add_load_effect(inf_line_surf=inf_line, threshold=5.0)

    output_config = pb.OutputConfig()
    output_config.set_BM_output(
        write_summary=True,
        block_size_days=0,
        block_size_secs=60,
        buffer_size=buffer_size,
    )
    output_config.set_POT_output(
        write_counter=True, POT_size_days=0, POT_size_secs=60, buffer_size=buffer_size
    )
    output_config.set_stats_output(
        write_intervals=True, interval_size=60, buffer_size=buffer_size
    )

    sim = pb.Simulation(output_dir=tmp_path)
    sim.add_sim(
        bridge=bridge,
        traffic=traffic,
        output_config=output_config,
        time_step=0.125,
        min_gvw=35,
        tag="gap",
    )
    sim.run(no_core=1)
    output = sim.get_output()["gap"]

    maxima = next(iter(output.read_data("BM_summary").values()))
    counts = next(iter(output.read_data("POT_counter").values()))
    stats = next(iter(output.read_data("E_interval_statistics").values()))

    # Blocks 2 and 3 are empty. Output stops with the last event in block 5.
    assert maxima["Block Index"].tolist() == [1, 2, 3, 4, 5]
    assert maxima["1-Truck Event"].tolist() == [400.0, 0.0, 0.0, 400.0, 400.0]
    assert counts["Block"].tolist() == [1, 2, 3, 4, 5]
    assert counts["Effect 1"].tolist() == [1, 0, 0, 2, 1]
    assert stats["Index"].tolist() == [1, 2, 3, 4, 5]
    assert stats["No. Events"].tolist() == [1, 0, 0, 2, 1]
