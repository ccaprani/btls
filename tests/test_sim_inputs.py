import numpy as np
import pytest
import pybtls as pb


@pytest.mark.parametrize(
    "step", [0.0, -0.01, float("nan"), float("inf"), -float("inf")]
)
def test_invalid_bridge_step(tmp_path, step):
    bridge = pb.Bridge(length=20.0, no_lane=1)
    sim = pb.Simulation(output_dir=tmp_path)
    with pytest.raises(ValueError, match="time_step"):
        sim.add_sim(
            bridge=bridge,
            traffic=pb.TrafficGenerator(no_lane=1),
            no_day=1,
            time_step=step,
        )
    assert sim.get_no_sim() == 0

    # Also protect callers that bypass the Python simulation queue.
    config = pb.OutputConfig()
    native = bridge._get_bridge(config)
    with pytest.raises(ValueError, match="time_step"):
        native.setCalcTimeStep(step)


def test_step_ignored_without_load_calculation(tmp_path):
    sim = pb.Simulation(output_dir=tmp_path)
    sim.add_sim(traffic=pb.TrafficGenerator(no_lane=1), no_day=1, time_step=0.0)
    assert sim.get_no_sim() == 1


@pytest.mark.parametrize("no_day", [2.5, 0, -1, "2", float("nan"), float("inf")])
def test_invalid_no_day(tmp_path, no_day):
    sim = pb.Simulation(output_dir=tmp_path)
    with pytest.raises(ValueError, match="no_day"):
        sim.add_sim(traffic=pb.TrafficGenerator(no_lane=1), no_day=no_day)
    assert sim.get_no_sim() == 0


@pytest.mark.parametrize("no_day", [1, 1.0, np.int64(1)])
def test_whole_no_day(tmp_path, no_day):
    # Arrivals at 01:00, 25:00 and 26:00. A one-day run processes the first
    # arrival after its nominal end, then stops.
    vehicles = []
    for hour in (1, 25, 26):
        vehicle = pb.Vehicle(no_axles=1)
        vehicle.set_axle_weights([100.0])
        vehicle.set_axle_spacings([0.0])
        vehicle.set_axle_widths([2.0])
        vehicle.set_time(hour * 3600.0)
        vehicle.set_velocity(20.0)
        vehicle.set_local_lane(1)
        vehicle.set_direction(1)
        vehicles.append(vehicle)
    loader = pb.TrafficLoader(no_lane=1)
    loader.add_traffic(vehicles)
    config = pb.OutputConfig()
    config.set_stats_output(write_flow_stats=True)

    sim = pb.Simulation(output_dir=tmp_path)
    sim.add_sim(traffic=loader, no_day=no_day, output_config=config, tag="days")
    sim.run(no_core=1)
    (flow,) = sim.get_output()["days"].read_data("traffic_statistics").values()
    assert flow["No. Vehicles"].sum() == 2
