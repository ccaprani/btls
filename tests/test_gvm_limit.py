"""GVM restrictions act on generated candidates before the flow model runs."""

import pickle
from collections import Counter
from math import log, log1p, sqrt
from pathlib import Path
from statistics import NormalDist

import pytest

import pybtls as pb
from pybtls.lib import libbtls


def _vehicle(tonnes, spacings=(4.0, 1.3)):
    n = len(spacings) + 1
    vehicle = pb.Vehicle(no_axles=n)
    vehicle.set_axle_weights([tonnes * 9.81 / n] * n)
    vehicle.set_axle_spacings([*spacings, 0.0])
    vehicle.set_axle_widths([2.0] * n)
    return vehicle


def _garage(vehicles):
    return pb.VehicleGenGarage(garage=vehicles, kernel=[[1.0, 0.0]] * 3)


def _traffic(generator, *, cars=0, headway=None, lanes=1):
    traffic = pb.TrafficGenerator(no_lane=lanes)
    for i in range(1, lanes + 1):
        lfc = pb.LaneFlowComposition(lane_index=i, lane_dir=i)
        lfc.assign_lane_data(
            hourly_truck_flow=[60] * 24,
            hourly_car_flow=[cars] * 24,
            hourly_speed_mean=[250.0] * 24,
            hourly_speed_std=[10.0] * 24,
            hourly_truck_composition=[[25.0] * 4] * 24,
        )
        traffic.add_lane(
            vehicle_gen=generator,
            headway_gen=headway or pb.HeadwayGenConstant(72, 60),
            lfc=lfc,
        )
    return traffic


def _sample(traffic, n, seed=71):
    libbtls.seed(seed)
    lane = traffic._get_traffic_generator(20.0)[0]
    return [lane.getNextVehicle() for _ in range(n)]


def _limit(ap=1.0, cov=0.0, uptime=0.0, tolerance=0.0, uncertainty=0.0):
    return dict(
        adherence_probability=ap,
        adherence_cov=cov,
        enforcement_uptime=uptime,
        enforcement_tolerance_t=tolerance,
        enforcement_uncertainty_t=uncertainty,
    )


@pytest.mark.parametrize(
    "ap, cov, uptime, tolerance, uncertainty",
    [
        (1, 0.10, 0, 0, 0),       # Adherence only
        (0, 0.10, 1, 0, 1),       # Zero tolerance with normal error
        (0, 0, 1, 0, 0.25),
        (0, 0, 0.8, 1, 0.5),      # Detection only
        (0, 0, 0.3, 0, 0),        # Constant detection
        (0, 0, 1, 1, 0),          # Exact cutoff at 41 t
        (0.5, 0, 0.8, 1, 0.5),    # Fixed threshold for half the candidates
        (0.75, 0.1, 0.8, 1, 0.5),
        (1, 0.35, 0.95, 2, 1.5),
    ],
)
def test_adherence_then_detection(ap, cov, uptime, tolerance, uncertainty):
    # Equally likely masses in one class. Normalise after both checks to
    # account for drawing a new operator and vehicle on every retry.
    masses = (30, 38, 40, 40.25, 40.5, 41, 42, 45)
    traffic = _traffic(_garage([_vehicle(m) for m in masses]))
    traffic.set_gvm_limit(40, **_limit(ap, cov, uptime, tolerance, uncertainty))
    sample = _sample(traffic, 30000)
    counts = Counter(round(v.get_gvw() / 9.81, 2) for v in sample)

    sigma = sqrt(log1p(cov**2))
    survival = {}
    for m in masses:
        willing = NormalDist().cdf(sigma + log(40 / m) / sigma) if cov else m <= 40
        dispatch = 1 - ap + ap * willing
        detection = 0
        if m > 40:
            excess = m - 40
            if uncertainty:
                detection = uptime * NormalDist(tolerance, uncertainty).cdf(excess)
            elif excess > tolerance:
                detection = uptime
        survival[m] = dispatch * (1 - detection)
    for m in masses:
        expected = survival[m] / sum(survival.values())
        assert counts[m] / len(sample) == pytest.approx(expected, abs=0.012)
        if expected == 0:
            assert counts[m] == 0


def test_inactive_checks_preserve_seeded_traffic():
    traffic = _traffic(pb.VehicleGenGrave(traffic_site="Auxerre"))
    original = _sample(traffic, 300)
    traffic.set_gvm_limit(30, **_limit(ap=0, cov=0.1, uncertainty=1))
    for v, w in zip(original, _sample(traffic, 300)):
        assert v.get_axle_weights() == w.get_axle_weights()
        assert v.get_time() == w.get_time()


def test_same_class_time_and_direction_on_both_lanes():
    # The two three-axle classes have different axle group patterns.
    vehicles = [
        _vehicle(m, s)
        for s in ((4.0,), (4.0, 1.3), (4.0, 3.0), (3.0, 1.3, 1.3, 1.3))
        for m in (30, 60)
    ]
    traffic = _traffic(_garage(vehicles), cars=20, lanes=2)

    def sample():
        libbtls.seed(12)
        lanes = traffic._get_traffic_generator(20.0)
        return [lane.getNextVehicle() for _ in range(200) for lane in lanes]

    before = sample()
    traffic.set_gvm_limit(40, **_limit())
    after = sample()
    assert any(v.get_gvw() > 40 * 9.81 for v in before)
    for original, accepted in zip(before, after):
        assert accepted.get_time() == original.get_time()
        assert accepted.get_direction() == original.get_direction()
        assert accepted.get_local_lane() == original.get_local_lane()
        assert accepted.get_axle_spacings() == original.get_axle_spacings()
        assert accepted.get_gvw() <= 40 * 9.81
        if original.get_gvw() <= 40 * 9.81:
            assert accepted.get_axle_weights() == original.get_axle_weights()


def test_nominal_retries_do_not_consume_traffic_draws():
    nominal = pb.VehicleGenNominal(_vehicle(40), [0.2, 0.0], kernel_type=0)
    traffic = _traffic(nominal, cars=15, headway=pb.HeadwayGenFreeflow())
    original = _sample(traffic, 300)
    traffic.set_gvm_limit(40, **_limit())
    limited = _sample(traffic, 300)
    replay = _sample(pickle.loads(pickle.dumps(traffic)), 300)
    assert any(v.get_gvw() > 40 * 9.81 for v in original)
    for v, w, r in zip(original, limited, replay):
        assert w.get_no_axles() == v.get_no_axles()
        assert w.get_time() == v.get_time()
        assert w.get_velocity() == v.get_velocity()
        assert w.get_gvw() <= 40 * 9.81
        assert w.get_axle_weights() == r.get_axle_weights()
        if v.get_gvw() <= 40 * 9.81:
            assert w.get_axle_weights() == v.get_axle_weights()


def test_grave_preserves_truck_composition():
    traffic = _traffic(pb.VehicleGenGrave(traffic_site="Auxerre"))
    original = _sample(traffic, 300)
    traffic.set_gvm_limit(35, **_limit())
    limited = _sample(traffic, 300)
    assert any(v.get_gvw() > 35 * 9.81 for v in original)
    assert max(v.get_gvw() for v in limited) <= 35 * 9.81
    assert [v.get_no_axles() for v in original] == [v.get_no_axles() for v in limited]


def test_impossible_class_does_not_fall_back_to_another_class(tmp_path):
    traffic = _traffic(_garage([_vehicle(60), _vehicle(25, (4.0,))]))
    traffic.set_gvm_limit(40, **_limit(ap=0, uptime=1))
    sim = pb.Simulation(output_dir=tmp_path)
    sim.add_sim(traffic=traffic, no_day=1, seed=7, output_config=pb.OutputConfig())
    cwd = Path.cwd()
    with pytest.raises(RuntimeError, match="GVM limit.*3-axle"):
        sim.run(no_core=1)
    assert Path.cwd() == cwd


@pytest.mark.parametrize(
    "name, value",
    [
        ("limit_t", 0),
        ("limit_t", float("nan")),
        ("adherence_probability", -0.1),
        ("adherence_probability", 1.1),
        ("adherence_cov", -0.1),
        ("adherence_cov", float("inf")),
        ("enforcement_uptime", -0.1),
        ("enforcement_uptime", 1.1),
        ("enforcement_tolerance_t", -1),
        ("enforcement_tolerance_t", float("inf")),
        ("enforcement_uncertainty_t", -1),
        ("enforcement_uncertainty_t", float("nan")),
    ],
)
def test_invalid_gvm_limit(name, value):
    args = dict(limit_t=40, **_limit())
    args[name] = value
    with pytest.raises(ValueError, match=name):
        pb.TrafficGenerator(no_lane=1).set_gvm_limit(**args)


@pytest.mark.parametrize("value", [True, "0.8", None])
def test_gvm_limit_requires_real_numbers(value):
    with pytest.raises(TypeError, match="enforcement_uptime"):
        pb.TrafficGenerator(no_lane=1).set_gvm_limit(40, **_limit(uptime=value))


def test_resampling_keeps_the_vehicle_class_when_cars_are_present():
    # Both kinds have two axles and the nominal model labels both "Constant".
    traffic = _traffic(pb.VehicleGenNominal(_vehicle(60, (4.0,)), [0, 0]), cars=60)
    traffic.set_gvm_limit(40, **_limit())
    with pytest.raises(RuntimeError, match="GVM limit.*2-axle"):
        _sample(traffic, 100)


def test_gvm_limit_across_workers(tmp_path):
    traffic = _traffic(_garage([_vehicle(t) for t in (30, 45)]))
    traffic.set_gvm_limit(40, **_limit(0.75, 0.1, 0.8, 1, 0.5))
    config = pb.OutputConfig()
    config.set_vehicle_file_output(write_vehicle_file=True)
    for cores in (1, 2):
        sim = pb.Simulation(output_dir=tmp_path / str(cores))
        for tag in ("one", "two"):
            sim.add_sim(
                traffic=traffic, no_day=1, output_config=config, tag=tag, seed=42
            )
        sim.run(no_core=cores)
    files = list(tmp_path.glob("*/*/output_traffic.txt"))
    assert len(files) == 4
    assert len({f.read_bytes() for f in files}) == 1
    vehicles = pb.garage.read_garage_file(files[0], 4)
    assert {round(v.get_gvw() / 9.81) for v in vehicles} == {30, 45}


@pytest.mark.parametrize("params", [_limit(), _limit(ap=0, uptime=1)])
def test_weight_sum_roundoff_at_limit(params):
    # Summing three equal axle weights can land just above the limit.
    traffic = _traffic(pb.VehicleGenNominal(_vehicle(44), [0, 0]))
    traffic.set_gvm_limit(44, **params)
    assert _sample(traffic, 1)[0].get_gvw() == pytest.approx(44 * 9.81)


def test_limit_on_an_axle_range_leaves_other_vehicles_alone():
    vehicles = [_vehicle(m, s) for s in ((4.0,), (4.0, 1.3)) for m in (30, 60)]
    traffic = _traffic(_garage(vehicles), cars=20)
    before = _sample(traffic, 300)
    traffic.set_gvm_limit(40, **_limit(), max_axles=2)
    after = _sample(traffic, 300)
    assert any(v.get_no_axles() == 3 and v.get_gvw() > 40 * 9.81 for v in before)
    for original, accepted in zip(before, after):
        assert accepted.get_time() == original.get_time()
        assert accepted.get_no_axles() == original.get_no_axles()
        if original.get_no_axles() == 3 or original.get_gvw() <= 40 * 9.81:
            assert accepted.get_axle_weights() == original.get_axle_weights()
        else:
            assert accepted.get_gvw() <= 40 * 9.81


def test_each_axle_range_has_its_own_limit():
    vehicles = [_vehicle(m, s) for s in ((4.0,), (4.0, 1.3)) for m in (30, 45, 60)]
    traffic = _traffic(_garage(vehicles))

    def masses(traffic):
        sample = _sample(traffic, 3000)
        return {n: {round(v.get_gvw() / 9.81) for v in sample if v.get_no_axles() == n} for n in (2, 3)}

    traffic.set_gvm_limit(40, **_limit(), max_axles=2)
    traffic.set_gvm_limit(50, **_limit(), min_axles=3)
    assert masses(traffic) == {2: {30}, 3: {30, 45}}
    assert masses(pickle.loads(pickle.dumps(traffic))) == {2: {30}, 3: {30, 45}}
    traffic.set_gvm_limit(35, **_limit(), min_axles=3)  # replaces the limit from three axles
    assert masses(traffic) == {2: {30}, 3: {30}}
    traffic.set_gvm_limit(50, **_limit())  # replaces both
    assert masses(traffic) == {2: {30, 45}, 3: {30, 45}}


@pytest.mark.parametrize(
    "axles, error",
    [
        (dict(min_axles=-1), ValueError),
        (dict(min_axles=3, max_axles=2), ValueError),
        (dict(min_axles=2.0), TypeError),
        (dict(max_axles=True), TypeError),
        (dict(min_axles=None), TypeError),
    ],
)
def test_invalid_axle_range(axles, error):
    with pytest.raises(error, match="axles"):
        pb.TrafficGenerator(no_lane=1).set_gvm_limit(40, **_limit(), **axles)
