import pickle
import pybtls as pb
from pathlib import Path

TRAFFIC_FILE = Path(__file__).parent / "test_data" / "test_traffic_file.txt"

# files whose content depends on the vehicle class
STAT_FILES = ("SS_C_20.txt", "FlowData_1_1.txt", "FlowData_2_3.txt")


def _loader():
    loader = pb.TrafficLoader(no_lane=4)
    loader.add_traffic(traffic=TRAFFIC_FILE, traffic_format=4)
    return loader


def _add(sim, tag):
    il = pb.InfluenceLine(IL_type="built-in")
    il.set_IL(id=1, length=20.0)
    bridge = pb.Bridge(length=20.0, no_lane=4)
    bridge.add_load_effect(inf_line_surf=il, threshold=5.0)

    config = pb.OutputConfig()
    config.set_stats_output(write_flow_stats=True, write_overall=True)

    sim.add_sim(
        bridge=bridge,
        traffic=_loader(),
        output_config=config,
        time_step=0.1,
        min_gvw=35,
        tag=tag,
    )


def test_vehicle_pickle_keeps_class():
    vehicles = [v for lane in _loader()._lanes_vehicles for v in lane]
    # state: (properties, class ID, pattern, description); class 0 is a car
    truck = next(v for v in vehicles if v.__getstate__()[1] != 0)
    state = truck.__getstate__()
    assert len(state) == 4

    clone = pickle.loads(pickle.dumps(truck))
    assert clone.__getstate__() == state


def test_vehicle_state_without_class():
    # The state of a vehicle pickled by an earlier version is its properties alone
    properties = _loader()._lanes_vehicles[0][0]._get_all_properties()

    earlier = pb.Vehicle.__new__(pb.Vehicle)
    earlier.__setstate__(properties)
    # it loads with the default class
    assert earlier.__getstate__() == (properties, 0, "", "default")


def test_loader_stats_same_on_two_cores(tmp_path):
    # A run on more than one core pickles each simulation's traffic for a worker
    sim = pb.Simulation(output_dir=tmp_path)
    _add(sim, "one")
    sim.run(no_core=1)

    sim = pb.Simulation(output_dir=tmp_path)
    for tag in ("a", "b"):
        _add(sim, tag)
    sim.run(no_core=2)

    for name in STAT_FILES:
        text = (tmp_path / "one" / name).read_text()
        for tag in ("a", "b"):
            assert (tmp_path / tag / name).read_text() == text
