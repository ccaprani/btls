import pickle

import pybtls as pb
import pytest


def _run(
    root,
    tag,
    reference_outputs=True,
    write_coincident=False,
    *,
    pot_coincident=False,
    threshold=0.0,
    buffer_size=1,
):
    # Replay begins at midnight on day 2. Two trucks overlap across the first
    # block boundary. A light vehicle below min_gvw advances the replay
    # past the third truck's crossing without adding another bridge load.
    vehicles = []
    for time, lane, weight in [
        (192796, 1, 80),
        (192798, 2, 64),
        (259100, 1, 160),
        (259140, 1, 20),
    ]:
        vehicle = pb.Vehicle(no_axles=2)
        vehicle.set_axle_weights([weight / 2] * 2)
        vehicle.set_axle_spacings([1.0, 0.0])
        vehicle.set_axle_widths([2.0, 2.0])
        vehicle.set_time(time)
        vehicle.set_velocity(1.0)
        vehicle.set_direction(1)
        vehicle.set_local_lane(lane)
        vehicles.append(vehicle)
    traffic = pb.TrafficLoader(no_lane=2)
    traffic.add_traffic(vehicles)

    bridge = pb.Bridge(length=20.0, no_lane=2)
    for ordinates, weights in [
        ([0.0, 5.0, 0.0], [1.0, 0.5]),  # moment
        ([0.5, -0.5, 0.0], [0.5, 1.0]),  # shear
        ([0.0, 0.0, 0.0], [1.0, 1.0]),  # occupied zero, tied at every step
    ]:
        il = pb.InfluenceLine("discrete")
        il.set_IL(position=[0.0, 10.0, 20.0], ordinate=ordinates)
        bridge.add_load_effect(il, inf_weight=weights, threshold=threshold)

    cfg = pb.OutputConfig()
    if reference_outputs:
        cfg.set_event_output(write_time_history=True)
    if reference_outputs or pot_coincident:
        cfg.set_POT_output(
            write_vehicle=reference_outputs,
            write_summary=reference_outputs,
            write_counter=reference_outputs,
            write_coincident=pot_coincident,
            buffer_size=buffer_size,
        )
    if reference_outputs or write_coincident:
        cfg.set_BM_output(
            write_mixed=reference_outputs,
            write_summary=reference_outputs,
            block_size_days=0,
            block_size_secs=20000,
            buffer_size=1,
            write_coincident=write_coincident,
        )
    sim = pb.Simulation(output_dir=root)
    sim.add_sim(
        bridge, traffic, no_day=1, time_step=1.0, min_gvw=35, tag=tag, output_config=cfg
    )
    sim.run(no_core=1)
    return sim.get_output()[tag]


def test_coincident_at_mixed_block_maximum(tmp_path):
    out = _run(tmp_path, "all", write_coincident=True)
    rows = out.read_data("BM_coincident")["BM_CLE_20"]
    assert rows.columns.tolist() == [
        "Index",
        "Max Effect",
        "Time",
        "Max Value",
        "Effect 1",
        "Effect 2",
        "Effect 3",
    ]
    rows = rows.set_index(["Index", "Max Effect"])
    mixed = out.read_data("BM_by_mixed")["BM_V_20_All"].set_index(["Index", "Effect"])
    history = out.read_data("time_history")["TH_20"].set_index("Time")
    assert history.index.is_unique  # integer-second step in this replay
    assert list(rows.index) == list(mixed.index)
    assert len(rows) == 5 * 3

    for key, row in rows.iterrows():
        block, effect_id = key
        if block in (3, 4):
            assert row.isna().all()
            continue
        assert row["Time"] == pytest.approx(mixed.loc[key, "Time"], abs=0.05)
        assert row["Max Value"] == pytest.approx(mixed.loc[key, "Value"], abs=0.05)
        assert row["Max Value"] == row[f"Effect {effect_id}"]
        for effect in ("Effect 1", "Effect 2", "Effect 3"):
            assert row[effect] == history.loc[row["Time"], effect]

    lines = (tmp_path / "all" / "BM_CLE_20.txt").read_text().splitlines()
    for line in lines:
        fields = line.split("\t")
        if fields[0] in ("3", "4"):
            assert fields[2:] == ["nan"] * 5

    # The two-truck event begins in block 1 and peaks seven seconds into block 2.
    assert rows.loc[(1, 1)].tolist() == [192807, 516, 516, -41.4, 0]
    assert rows.loc[(1, 2)].tolist() == [192808, -45.8, 492, -45.8, 0]
    # The third truck gives equal moments one second apart. The later
    # sample has shear -38, distinguishable from the earlier sample's -36.
    assert history.loc[259110, ["Effect 1", "Effect 2"]].tolist() == [760, -36]
    assert rows.loc[(5, 1)].tolist() == [259111, 760, 760, -38, 0]
    # An observed zero still has a time, a moment and a shear.
    assert rows.loc[(5, 3)].tolist() == [259120, 0, 40, -2, 0]


def test_coincident_and_other_outputs(tmp_path):
    _run(tmp_path, "off")
    _run(tmp_path, "on", write_coincident=True, pot_coincident=True)
    off = tmp_path / "off"
    enabled = tmp_path / "on"
    other_outputs = {p.name for p in off.iterdir()}
    added = {"BM_CLE_20.txt", "PT_CLE_20.txt"}
    assert other_outputs.isdisjoint(added)
    assert {p.name for p in enabled.iterdir()} == other_outputs | added
    for name in other_outputs:
        assert (enabled / name).read_bytes() == (off / name).read_bytes(), name


def test_coincident_only(tmp_path):
    out = _run(tmp_path, "only", reference_outputs=False, write_coincident=True)
    rows = out.read_data("BM_coincident")["BM_CLE_20"].set_index(
        ["Index", "Max Effect"]
    )
    assert rows.loc[(1, 2)].tolist() == [192808, -45.8, 492, -45.8, 0]
    assert {p.name for p in (tmp_path / "only").glob("BM_*")} == {"BM_CLE_20.txt"}


def test_coincident_config_pickle():
    config = pb.OutputConfig()
    config.set_BM_output(write_coincident=True)
    config.set_POT_output(write_coincident=True)
    restored = pickle.loads(pickle.dumps(config))
    assert restored._Output.BlockMax.WRITE_BM_COINCIDENT
    assert restored._Output.POT.WRITE_POT_COINCIDENT

    # A configuration saved before this option existed has no such key.
    state = config.__getstate__()
    del state["Output"]["BlockMax"]["WRITE_BM_COINCIDENT"]
    del state["Output"]["POT"]["WRITE_POT_COINCIDENT"]
    earlier = pb.OutputConfig.__new__(pb.OutputConfig)
    earlier.__setstate__(state)
    assert not earlier._Output.BlockMax.WRITE_BM_COINCIDENT
    assert not earlier._Output.POT.WRITE_POT_COINCIDENT


@pytest.mark.parametrize("buffer_size", [1, 3, 100])
def test_pot_coincident_at_event_peaks(tmp_path, buffer_size):
    out = _run(
        tmp_path,
        "both",
        write_coincident=True,
        pot_coincident=True,
        buffer_size=buffer_size,
    )
    assert set(out.read_data("POT_counter")) == {"PT_C_20"}
    peaks = out.read_data("POT_coincident")["PT_CLE_20"]
    history = out.read_data("time_history")["TH_20"].set_index("Time")
    assert list(peaks.columns) == [
        "Index",
        "Max Effect",
        "Time",
        "Max Value",
        "Effect 1",
        "Effect 2",
        "Effect 3",
    ]
    peaks = peaks.set_index(["Index", "Max Effect"])
    # Both effects qualify in the first event. The negative shear peak in the
    # second event and peaks equal to the zero threshold do not qualify.
    assert list(peaks.index) == [(1, 1), (1, 2), (2, 1), (3, 1), (4, 1)]
    assert peaks.loc[(2, 1)].tolist() == [192807, 516, 516, -41.4, 0]
    assert peaks.loc[(4, 1)].tolist() == [259111, 760, 760, -38, 0]
    for (_, k), peak in peaks.iterrows():
        assert peak["Max Value"] == peak[f"Effect {k}"]
        for effect in ("Effect 1", "Effect 2", "Effect 3"):
            assert peak[effect] == history.loc[peak["Time"], effect]


def test_pot_coincident_only(tmp_path):
    out = _run(
        tmp_path, "pot", reference_outputs=False, pot_coincident=True, threshold=-50
    )
    assert out.get_summary() == ["POT_coincident"]
    assert {p.name for p in (tmp_path / "pot").glob("*.txt")} == {"PT_CLE_20.txt"}
    peaks = out.read_data("POT_coincident")["PT_CLE_20"].set_index(
        ["Index", "Max Effect"]
    )
    # Each effect in this event peaks at a different instant.
    assert peaks.loc[(2, 1)].tolist() == [192807, 516, 516, -41.4, 0]
    assert peaks.loc[(2, 2)].tolist() == [192808, -45.8, 492, -45.8, 0]
    assert peaks.loc[(2, 3)].tolist() == [192816, 0, 60, -9, 0]


def test_pot_coincident_no_exceedance(tmp_path):
    out = _run(
        tmp_path, "empty", reference_outputs=False, pot_coincident=True, threshold=760
    )
    peaks = out.read_data("POT_coincident")["PT_CLE_20"]
    assert peaks.empty
    assert peaks.columns[-1] == "Effect 3"
