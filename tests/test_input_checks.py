from pathlib import Path

import pytest
import pybtls as pb
from pybtls.lib.libbtls import _Bridge


def make_vehicle(t, direction=1, lane=1):
    vehicle = pb.Vehicle(no_axles=2)
    vehicle.set_axle_weights([50.0, 50.0])
    vehicle.set_axle_spacings([4.0, 0.0])
    vehicle.set_axle_widths([2.0, 2.0])
    vehicle.set_time(t)
    vehicle.set_velocity(10.0)
    vehicle.set_direction(direction)
    vehicle.set_local_lane(lane)
    return vehicle


def test_vehicle_in_lane_zero_is_rejected():
    # Without the check it lands in the last lane through Python's list[-1]
    vehicles = [make_vehicle(10.0, lane=1), make_vehicle(20.0, lane=2), make_vehicle(30.0, lane=0)]
    loader = pb.TrafficLoader(no_lane=2)
    with pytest.raises(RuntimeError, match="lane 0"):
        loader.add_traffic(traffic=vehicles)


def test_vehicle_with_unknown_direction_is_rejected():
    # Without the check it is placed in lane 1 after a console warning
    vehicles = [make_vehicle(10.0, lane=1), make_vehicle(20.0, direction=3, lane=1)]
    loader = pb.TrafficLoader(no_lane=1)
    with pytest.raises(RuntimeError, match="direction 3"):
        loader.add_traffic(traffic=vehicles)


@pytest.mark.parametrize(
    "road, direction, lane",
    [
        ((3, 1, 3, 0), 1, 3),  # global lane 3 is one past a two-lane bridge
        ((4, 2, 2, 2), 2, 1),  # global lane 4
    ],
)
def test_bridge_rejects_vehicle_beyond_its_lanes(road, direction, lane):
    # Without the check the vehicle is dropped after a console message
    config = pb.OutputConfig()
    config._setRoad(*road)
    bridge = _Bridge(config)
    bridge.setLength(20.0)
    bridge.initializeLanes(2)
    with pytest.raises(RuntimeError, match="bridge has 2 lanes"):
        bridge.addVehicle(make_vehicle(0.0, direction=direction, lane=lane))


def test_negative_count_in_BTLSin_is_rejected(tmp_path, monkeypatch):
    # Without the check -1 days becomes 18446744073709551615 days
    lines = (Path(__file__).parent / "test_data/BTLSin.txt").read_text().splitlines()
    i = lines.index("// No. of days of traffic simulation:") + 1
    lines[i] = "-1"
    btlsin = tmp_path / "BTLSin.txt"
    btlsin.write_text("\n".join(lines) + "\n")
    monkeypatch.chdir(tmp_path)
    with pytest.raises(RuntimeError, match="-1"):
        pb.run(str(btlsin))
