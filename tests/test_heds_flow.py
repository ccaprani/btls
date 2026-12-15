import pybtls as pb
import pytest
import re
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


def test_heds_flow_above_top_band():
    # Run in a child process, so that a crash fails only this test
    root = Path(__file__).parent / "temp_heds_top_band"
    remove_folder(root)
    code = (
        "import sys; from pathlib import Path; sys.path.insert(0, sys.argv[1]); "
        "import test_heds_flow as t; "
        "print('HEDS_VEHICLES=%d' % len(t._run(Path(sys.argv[2]), 300, 0)))"
    )
    result = subprocess.run(
        [sys.executable, "-c", code, str(Path(__file__).parent), str(root)],
        capture_output=True,
        text=True,
        timeout=120,
    )
    remove_folder(root)

    assert result.returncode == 0, result.stderr[-2000:]
    assert result.stdout.count("is above the highest HeDS flow interval") == 1
    found = re.findall(r"^HEDS_VEHICLES=(\d+)$", result.stdout, flags=re.M)
    assert len(found) == 1, result.stdout[-2000:]
    # Top band (230 /h) about 6640 vehicles a day, lowest band (70 /h) about 5790
    assert 6300 <= int(found[0]) <= 7100
