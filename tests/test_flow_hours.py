import pybtls as pb
from pathlib import Path

TEMPLATE_FILE = Path(__file__).parent / "test_data" / "test_traffic_file.txt"


def _write_traffic(path, arrivals):
    """Write a one-lane MON traffic file with a vehicle at each (h, min, s) on day 0."""
    template = TEMPLATE_FILE.read_text().splitlines()[0]
    template = template[:44] + "10" + template[46:]  # lane 1, direction 1
    lines = []
    for h, mi, s in arrivals:
        ms = int(round(s * 1000))
        lines.append(
            template[:9] + f"{1:2d}{1:2d}{2010:4d}{h:2d}{mi:2d}{ms:5d}" + template[26:]
        )
    path.write_text("\n".join(lines) + "\n")


def _flow_hours(tmp_path, arrivals):
    """Run one day with no bridge; return {hour: no. of vehicles} from FlowData."""
    traffic_file = tmp_path / "traffic.txt"
    _write_traffic(traffic_file, arrivals)

    loader = pb.TrafficLoader(no_lane=1)
    loader.add_traffic(
        traffic=traffic_file,
        traffic_format=4,
        use_average_speed=False,
        use_const_speed=True,
        const_speed_value=40.0,
    )
    config = pb.OutputConfig()
    config.set_stats_output(write_flow_stats=True)

    sim = pb.Simulation(output_dir=tmp_path / "sim")
    sim.add_sim(
        bridge=None, traffic=loader, no_day=1, output_config=config, tag="S", seed=1
    )
    sim.run(no_core=1)

    rows = (tmp_path / "sim" / "S" / "FlowData_1_1.txt").read_text().splitlines()[1:]
    rows = [(int(r.split()[0]), int(r.split()[1])) for r in rows if r.strip()]
    assert [hour for hour, _ in rows] == list(range(1, 25))
    return dict(rows)


def test_flow_hours_after_gap(tmp_path):
    # Vehicles at 0:30, 5:30, 5:40 and 9:00: the gaps are longer than one hour
    hours = _flow_hours(tmp_path, [(0, 30, 0), (5, 30, 0), (5, 40, 0), (9, 0, 0)])

    # flow hour h is ((h-1)*3600, h*3600]
    assert hours[1] == 1
    assert hours[6] == 2
    assert hours[9] == 1  # 9:00:00 exactly is the end of hour 9
    # hours without vehicles have rows of zeros
    assert sum(hours.values()) == 4
    assert all(n == 0 for h, n in hours.items() if h not in (1, 6, 9))


def test_flow_hour_boundary(tmp_path):
    # A vehicle at exactly 3600.0 s is in hour 1, i.e. (0, 3600]
    hours = _flow_hours(tmp_path, [(0, 30, 0), (1, 0, 0), (1, 30, 0)])

    assert hours[1] == 2
    assert hours[2] == 1
    assert sum(hours.values()) == 3
