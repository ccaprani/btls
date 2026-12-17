"""Rainflow cycle closure across independent CPU chunks."""

from collections import Counter
import pickle

import pybtls as pb
from pybtls.lib import libbtls


def test_chunk_rainflow_configuration_round_trip():
    cfg = pb.OutputConfig()
    assert not cfg._Output.Fatigue.WRITE_RAINFLOW_RESIDUALS
    cfg._Output.Fatigue.WRITE_RAINFLOW_RESIDUALS = True
    assert pickle.loads(pickle.dumps(cfg))._Output.Fatigue.WRITE_RAINFLOW_RESIDUALS

    state = cfg.__getstate__()
    del state["Output"]["Fatigue"]["WRITE_RAINFLOW_RESIDUALS"]
    earlier = pb.OutputConfig.__new__(pb.OutputConfig)
    earlier.__setstate__(state)
    assert not earlier._Output.Fatigue.WRITE_RAINFLOW_RESIDUALS


def test_spliced_reversals_match_astm_series():
    # ASTM E1049-85 X3.1. The first chunk closes one full cycle, the
    # residuals span both chunks and return to zero only at the very end.
    chunks = [[-2, 1, -3, 5, -1, 3, -4], [4, -2]]
    counts = Counter()
    combined = libbtls._Rainflow(1, 0.0)
    for series in chunks:
        native = libbtls._Rainflow(1, 0.0)
        native.processData(series)
        native.calcCycles(False)
        counts.update(native.getRainflowOutput())
        combined.processData(native.getResiduals())
    assert counts == {4.0: 1.0}
    combined.calcCycles(True)
    counts.update(combined.getRainflowOutput())
    assert counts == {2: 0.5, 3: 0.5, 4: 1.5, 6: 0.5, 8: 1.0, 9: 0.5}


def test_native_rainflow_files(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    bridge = pb.Bridge(length=20.0, no_lane=1)
    line = pb.InfluenceLine("discrete")
    line.set_IL(position=[0, 10, 20], ordinate=[0, 5, 0])
    bridge.add_load_effect(line, threshold=1000)
    truck = pb.Vehicle(no_axles=2)
    truck.set_axle_weights([40.0, 40.0])
    truck.set_axle_spacings([1.0, 0.0])
    truck.set_axle_widths([2.0, 2.0])
    truck.set_time(0.0)
    truck.set_velocity(1.0)
    truck.set_direction(1)
    truck.set_local_lane(1)

    cfg = pb.OutputConfig()
    cfg._setRoad(1, 1, 1, 0)
    cfg.set_fatigue_output(
        write_rainflow_output=True,
        rainflow_decimal=2,
        rainflow_cut_off=0.123456789,
        buffer_size=1,
    )

    def run(occupied):
        native = bridge._get_bridge(cfg)
        native.initializeDataMgr(0.0)
        native.setCalcTimeStep(1.0)
        if occupied:
            native.addVehicle(truck)
            native.update(40.0, 0.0)
        native.finish()
        assert native.getEventCount() == int(occupied)
        return pb.read.read_FR(tmp_path / "FR_20_1.txt")

    residual = tmp_path / "FRR_20_1.txt"
    reference = run(True)
    assert not residual.exists()
    assert not reference.empty

    cfg._Output.Fatigue.WRITE_RAINFLOW_RESIDUALS = True
    assert run(True).empty  # A single crossing has no closed cycles yet.
    header, *points = residual.read_text().splitlines()
    assert list(map(float, header.split())) == [2, 0.123456789]
    counter = libbtls._Rainflow(2, 0.123456789)
    counter.processData(list(map(float, points)))
    counter.calcCycles(True)
    assert counter.getRainflowOutput() == dict(reference.values)

    assert run(False).empty
    assert residual.read_text().splitlines() == [header]
