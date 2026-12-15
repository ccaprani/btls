import pybtls as pb
import pytest
import subprocess
import sys
from pathlib import Path
from utils import remove_folder

NO_DAY = 1


def _run(out_dir, truck_flow, car_flow):
    """One HeDS lane at constant hourly flows; return the generated vehicles."""
    garage = pb.garage.read_garage_file(
        garage_path=Path(__file__).parent / "test_data/garage.txt", garage_format=4
    )
    kernel = [[1.0, 0.08], [1.0, 0.05], [1.0, 0.02]]
    lfc = pb.LaneFlowComposition(lane_index=1, lane_dir=1)
    lfc.assign_lane_data(
        hourly_truck_flow=[truck_flow] * 24,
        hourly_car_flow=[car_flow] * 24,
        hourly_speed_mean=[40 / 3.6 * 10] * 24,
        hourly_speed_std=[5.0] * 24,
        hourly_truck_composition=[[25.0, 25.0, 25.0, 25.0] for _ in range(24)],
    )
    traffic_gen = pb.TrafficGenerator(no_lane=1)
    traffic_gen.add_lane(
        vehicle_gen=pb.VehicleGenGarage(garage=garage, kernel=kernel),
        headway_gen=pb.HeadwayGenHeDS(),
        lfc=lfc,
    )
    traffic_gen.set_start_time(0.0)

    inf_line = pb.InfluenceLine(IL_type="built-in")
    inf_line.set_IL(id=1, length=20.0)
    bridge = pb.Bridge(length=20.0, no_lane=1)
    bridge.add_load_effect(inf_line_surf=inf_line, threshold=5.0)

    output_config = pb.OutputConfig()
    output_config.set_vehicle_file_output(write_vehicle_file=True)

    sim = pb.Simulation(output_dir=out_dir)
    sim.add_sim(
        bridge=bridge,
        traffic=traffic_gen,
        no_day=NO_DAY,
        output_config=output_config,
        time_step=0.1,
        min_gvw=35,
        tag="heds",
        seed=7,
    )
    sim.run(no_core=1)
    return next(iter(sim.get_output()["heds"].read_data("traffic").values()))


def test_heds_ignores_car_flow(tmp_path):
    # Both runs use the same truck rate and seed.
    trucks = _run(tmp_path / "trucks", 80, 0)
    mixed = _run(tmp_path / "mixed", 80, 320)
    assert trucks.equals(mixed)


def test_heds_truck_rate():
    root = Path(__file__).parent / "temp_heds_rate"
    remove_folder(root)
    truck_flow, car_flow = 80, 320
    vehicles = _run(root, truck_flow, car_flow)
    remove_folder(root)

    # Rate from the truck flow alone; 10% is over four SDs of the daily count
    arrivals_per_hour = len(vehicles) / (24 * NO_DAY)
    assert arrivals_per_hour == pytest.approx(truck_flow, rel=0.10)


def test_heds_top_band(tmp_path):
    # Keep the out-of-bounds regression in a child process.
    code = """
import sys
from pathlib import Path
sys.path.insert(0, sys.argv[1])
import test_heds_flow as t

root = Path(sys.argv[2])
top = t._run(root / "top", 230, 0)
limit = t._run(root / "limit", 250, 0)
# The exponential tail still uses 250 trucks/h, even with the same short headways.
assert len(limit) > len(top) > 0
"""
    result = subprocess.run(
        [sys.executable, "-c", code, str(Path(__file__).parent), str(tmp_path)],
        capture_output=True,
        text=True,
        timeout=120,
    )
    assert result.returncode == 0, result.stderr[-2000:]
    assert result.stdout.count("***Warning: HeDS") == 1
    assert "HeDS lane 1 exceeds 230 trucks/h" in result.stdout
    assert "230 trucks/h distribution" in result.stdout


@pytest.mark.parametrize("rate", [250.0001, 500])
def test_heds_rejects_excess_truck_flow(tmp_path, rate):
    with pytest.raises(ValueError, match="limit of 250 trucks/h per lane") as exc:
        _run(tmp_path / "invalid", rate, 0)
    assert f"HeDS lane 1 reaches {rate} trucks/h" in str(exc.value)
    assert not (tmp_path / "invalid").exists()


def test_heds_rejects_missing_truck_flow(tmp_path):
    with pytest.raises(ValueError, match="finite truck flow"):
        _run(tmp_path / "invalid", float("nan"), 0)


def test_heds_checks_last_hour_in_native_model():
    lfc = pb.LaneFlowComposition(lane_index=2, lane_dir=1)
    lfc.assign_lane_data(
        hourly_truck_flow=[80] * 23 + [251],
        hourly_car_flow=[0] * 24,
        hourly_speed_mean=[200] * 24,
        hourly_speed_std=[5] * 24,
    )
    with pytest.raises(ValueError, match="HeDS lane 2 reaches 251 trucks/h"):
        pb.HeadwayGenHeDS()._get_generator(lfc._get_LFC())
