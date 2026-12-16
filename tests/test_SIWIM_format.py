from pathlib import Path

import pytest
import pybtls as pb


def test_read_siwim_garage_file():
    vehicles = pb.garage.read_garage_file(
        Path(__file__).parent / "test_data/siwim.csv", garage_format=5
    )

    assert len(vehicles) == 3

    v0 = vehicles[0]
    assert v0.get_no_axles() == 9
    assert v0.get_local_lane() == 1
    assert v0.get_direction() == 1
    assert v0.get_trans() == pytest.approx(1.8)
    assert v0.get_axle_width(0) == pytest.approx(1.98)
    assert v0.get_velocity() == pytest.approx(18.9046)
    assert v0.get_gvw() == pytest.approx(337.617)
    assert v0.get_length() == pytest.approx(23.52)
    assert v0.get_axle_weight(0) == pytest.approx(55.7115)
    assert v0.get_axle_weight(8) == pytest.approx(27.7560)
    assert v0.get_axle_spacing(0) == pytest.approx(3.58154)
    assert v0.get_axle_spacing(7) == pytest.approx(1.21846)
    assert v0.get_axle_spacing(8) == pytest.approx(0.0)

    v1 = vehicles[1]
    assert v1.get_no_axles() == 2
    assert v1.get_local_lane() == 2
    assert v1.get_velocity() == pytest.approx(29.9707)
    assert v1.get_gvw() == pytest.approx(16.4802)
    assert v1.get_axle_spacing(0) == pytest.approx(2.63415)
    assert v1.get_axle_spacing(1) == pytest.approx(0.0)


SOURCE = Path(__file__).parent / "test_data/siwim.csv"


def test_replay_siwim(tmp_path):
    # Named columns, quoted values, CRLF and no final newline.
    path = tmp_path / "traffic.csv"
    rows = [line.split(",") for line in SOURCE.read_text().splitlines()]
    path.write_bytes(
        "\r\n".join(",".join(f'"{v}"' for v in row[::-1]) for row in rows).encode()
    )
    loader = pb.TrafficLoader(no_lane=2)
    loader.add_traffic(path, traffic_format=5)
    first, second = loader._get_traffic_loader()
    start = (15 * 250 + 7 * 25 + 1) * 86400
    assert loader.start_time == start
    assert first.getNextVehicle().get_time() - start == pytest.approx(63.081)
    assert second.getNextVehicle().get_time() - start == pytest.approx(63.710)
    assert second.getNextVehicle().get_time() - start == pytest.approx(94.405)

    cfg = pb.OutputConfig()
    cfg.set_stats_output(write_flow_stats=True)
    sim = pb.Simulation(tmp_path)
    sim.add_sim(traffic=loader, output_config=cfg, tag="replay")
    sim.run(no_core=1)
    counts = sim.get_output()["replay"].read_data("traffic_statistics")
    assert sorted(frame["No. Vehicles"].sum() for frame in counts.values()) == [1, 2]


@pytest.mark.parametrize(
    "old, replacement, column",
    [
        ("18.9046", "nan", "wim.v"),
        ("18.9046", "0", "wim.v"),
        ("55.7115", "", "wim.acws.w.0"),
        ("3.58154", "", "wim.ads.d.0"),
        (",9,1233", ",-1,1233", "wim.naxles"),
        ("2025-08-02", "2025-02-30", "wim.ts"),
        ("wim.gvw", "other", "wim.gvw"),
    ],
)
def test_invalid_measurement(tmp_path, old, replacement, column):
    path = tmp_path / "invalid.csv"
    path.write_text(SOURCE.read_text().replace(old, replacement, 1))
    with pytest.raises(ValueError, match="SiWIM row 2.*" + column):
        pb.TrafficLoader(2).add_traffic(path, traffic_format=5)


def test_real_calendar_date_for_garage_only(tmp_path):
    path = tmp_path / "garage.csv"
    path.write_text(SOURCE.read_text().replace("2025-08-02", "2025-08-31"))
    assert len(pb.garage.read_garage_file(path, 5)) == 3
    with pytest.raises(ValueError, match="BTLS calendar"):
        pb.TrafficLoader(2).add_traffic(path, traffic_format=5)


def test_siwim_is_input_only(tmp_path):
    with pytest.raises(ValueError, match="input-only"):
        pb.garage.write_garage_file([], tmp_path / "output.csv", 5)
    with pytest.raises(ValueError, match="input-only"):
        pb.OutputConfig().set_vehicle_file_output(True, 5)
    assert not (tmp_path / "output.csv").exists()


@pytest.mark.parametrize("stamp", ["2009-08-02", "2025-08-01"])
def test_replay_rejects_unsupported_or_unordered_dates(tmp_path, stamp):
    path = tmp_path / "dates.csv"
    rows = SOURCE.read_text().splitlines()
    rows[2] = rows[2].replace("2025-08-02", stamp)
    path.write_text("\n".join(rows))
    with pytest.raises(ValueError, match="SiWIM row 3.*wim.ts"):
        pb.TrafficLoader(2).add_traffic(path, traffic_format=5)
