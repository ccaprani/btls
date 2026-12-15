"""
Tests for the traffic generators.
"""

import numpy as np
import pytest
import pybtls as pb
from pybtls.lib import libbtls


def _trucks_only_lfc():
    lfc = pb.LaneFlowComposition(lane_index=1, lane_dir=1)
    lfc.assign_lane_data(
        hourly_truck_flow=[500] * 24,
        hourly_car_flow=[0] * 24,
        hourly_speed_mean=[250.0] * 24,
        hourly_speed_std=[10.0] * 24,
        hourly_truck_composition=[[100.0, 0.0, 0.0, 0.0]] * 24,
    )
    return lfc


def _nominal_truck():
    vehicle = pb.Vehicle(no_axles=3)
    vehicle.set_axle_weights([60.0, 100.0, 100.0])
    vehicle.set_axle_spacings([4.0, 1.3, 0.0])
    vehicle.set_axle_widths([2.0, 2.0, 2.0])
    return vehicle


def _generate(vehicle_gen, headway_gen, n, seed):
    tg = pb.TrafficGenerator(no_lane=1)
    tg.add_lane(
        vehicle_gen=vehicle_gen, headway_gen=headway_gen, lfc=_trucks_only_lfc()
    )
    libbtls.seed(seed)
    lane = tg._get_traffic_generator(50.0)[0]
    return [lane.getNextVehicle() for _ in range(n)]


@pytest.mark.parametrize("headway", [pb.HeadwayGenFreeflow, pb.HeadwayGenHeDS])
def test_truck_composition_at_block_change(headway):
    lfc = pb.LaneFlowComposition(lane_index=1, lane_dir=1)
    lfc.assign_lane_data(
        hourly_truck_flow=[60] * 24,
        hourly_car_flow=[0] * 24,
        hourly_speed_mean=[250] * 24,
        hourly_speed_std=[10] * 24,
        hourly_truck_composition=[[100, 0, 0, 0]] + [[0, 0, 0, 100]] * 23
    )
    traffic = pb.TrafficGenerator(no_lane=1)
    traffic.add_lane(
        vehicle_gen=pb.VehicleGenGrave(traffic_site="Auxerre"),
        headway_gen=headway(),
        lfc=lfc,
    )
    traffic.set_start_time(3599.99)
    libbtls.seed(7)
    lane = traffic._get_traffic_generator(20.0)[0]

    # The headway crosses the hour. Only the next draw uses the new composition.
    first = lane.getNextVehicle()
    assert 3600 < first.get_time() < 7200
    assert first.get_no_axles() == 2
    assert lane.getNextVehicle().get_no_axles() == 5


@pytest.mark.parametrize("kernel, scale", [({"kernel_type": 0}, 1.0), ({}, 1 / np.sqrt(6))])
def test_nominal_cov_list_order_is_weight_then_spacing(kernel, scale):
    cov_aw, cov_as = 0.30, 0.01
    vehicles = _generate(
        pb.VehicleGenNominal(
            nominal_vehicle=_nominal_truck(), COV_list=[cov_aw, cov_as], **kernel
        ),
        pb.HeadwayGenFreeflow(),
        n=3000,
        seed=11,
    )
    weight = np.array([v.get_axle_weight(0) for v in vehicles])
    spacing = np.array([v.get_axle_spacing(0) for v in vehicles])

    assert weight.std() / weight.mean() == pytest.approx(cov_aw * scale, rel=0.15)
    assert spacing.std() / spacing.mean() == pytest.approx(cov_as * scale, rel=0.15)


# congested_gap_coef_var is a coefficient of variation of the mean gap, not an
# absolute standard deviation in seconds.
@pytest.mark.parametrize("spacing_m", [20.0, 40.0])
def test_congested_gap_std_scales_with_mean_gap(spacing_m):
    speed_kmh, cov = 36.0, 0.25
    mean_gap = spacing_m / (speed_kmh / 3.6)  # CONGESTED_GAP, in seconds
    vehicles = _generate(
        pb.VehicleGenNominal(nominal_vehicle=_nominal_truck(), COV_list=[0.0, 0.0]),
        pb.HeadwayGenCongested(
            congested_spacing=spacing_m,
            congested_speed=speed_kmh,
            congested_gap_coef_var=cov,
        ),
        n=4000,
        seed=5,
    )
    # headway = (constant vehicle passage time) + Normal(mean_gap, mean_gap * cov)
    headways = np.diff([v.get_time() for v in vehicles])

    assert headways.std() == pytest.approx(cov * mean_gap, rel=0.1)
