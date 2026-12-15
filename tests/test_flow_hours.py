import pybtls as pb
from pathlib import Path

TEMPLATE_FILE = Path(__file__).parent / "test_data" / "test_traffic_file.txt"


def _write_traffic(path, arrivals, day=1):
    """Write a one-lane MON traffic file with a vehicle at each (h, min, s)."""
    with TEMPLATE_FILE.open() as file:
        template = file.readline().rstrip("\n")
    template = template[:44] + "10" + template[46:]  # lane 1, direction 1
    lines = []
    for h, mi, s in arrivals:
        ms = int(round(s * 1000))
        lines.append(
            template[:9] + f"{day:2d}{1:2d}{2010:4d}{h:2d}{mi:2d}{ms:5d}" + template[26:]
        )
    path.write_text("\n".join(lines) + "\n")


def _flow_hours(tmp_path, arrivals, day=1):
    """Return the hourly vehicle counts from a one-day traffic simulation."""
    traffic_file = tmp_path / "traffic.txt"
    _write_traffic(traffic_file, arrivals, day)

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
    assert [hour for hour, _ in rows] == list(range(1, len(rows) + 1))
    return [count for _, count in rows]


def test_flow_hours_after_gap(tmp_path):
    counts = _flow_hours(tmp_path, [(0, 30, 0), (5, 30, 0), (5, 40, 0), (9, 0, 0)])

    # Include the empty hours between vehicles and stop at hour 9.
    assert counts == [1, 0, 0, 0, 0, 2, 0, 0, 1]


def test_flow_hour_boundary(tmp_path):
    # A vehicle at exactly 3600.0 s is in hour 1, i.e. (0, 3600]
    counts = _flow_hours(tmp_path, [(0, 30, 0), (1, 0, 0), (1, 30, 0)])

    assert counts == [2, 1]


def test_flow_hours_on_later_day(tmp_path):
    counts = _flow_hours(tmp_path, [(1, 30, 0), (2, 30, 0)], day=10)

    assert counts == [0, 1, 1]
