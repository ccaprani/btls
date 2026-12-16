import pybtls as pb
import pytest


def _vehicle(time, axle_weights):
    vehicle = pb.Vehicle(no_axles=2)
    vehicle.set_time(time)
    vehicle.set_local_lane(1)
    vehicle.set_axle_weights(axle_weights)
    vehicle.set_axle_spacings([4.0, 0.0])
    vehicle.set_velocity(10.0)
    return vehicle


@pytest.mark.parametrize(
    "car_time",
    [None, 10.5, 100.0],
    ids=["truck-last", "car-last-while-truck-on-bridge", "car-after-truck-cleared"],
)
def test_last_vehicles_complete_their_crossing(tmp_path, car_time):
    # When the recorded traffic runs out, the bridge runs on until it is empty,
    # as doSimulation in PrepareSim.cpp does. The truck's crossing is the same
    # whether it is the last arrival, a car below min_gvw arrives while it is
    # on the bridge, or a car arrives after it has left.
    vehicles = [_vehicle(10.0, [50.0, 50.0])]
    if car_time is not None:
        vehicles.append(_vehicle(car_time, [5.0, 5.0]))

    traffic = pb.TrafficLoader(no_lane=1)
    traffic.add_traffic(traffic=vehicles)

    inf_line = pb.InfluenceLine(IL_type="built-in")
    inf_line.set_IL(id=1, length=20.0)
    bridge = pb.Bridge(length=20.0, no_lane=1)
    bridge.add_load_effect(inf_line_surf=inf_line, threshold=5.0)

    output_config = pb.OutputConfig()
    output_config.set_BM_output(write_summary=True)

    sim = pb.Simulation(output_dir=tmp_path)
    sim.add_sim(
        bridge=bridge,
        traffic=traffic,
        output_config=output_config,
        time_step=0.125,
        min_gvw=35,
        tag="run_on",
    )
    sim.run(no_core=1)
    output = sim.get_output()["run_on"]

    maxima = next(iter(output.read_data("BM_summary").values()))

    # Midspan moment of a 20 m simple span: 50 kN at midspan (ordinate 5) and
    # 50 kN 4 m behind it (ordinate 3).
    assert maxima["1-Truck Event"].tolist() == [400.0]
