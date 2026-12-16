"""
The methods and classes that are not defined in Python are defined in C++ py_main.cpp.
"""

from .vehicle_generator import VehicleGenNominal, VehicleGenGrave, VehicleGenGarage
from .headway_generator import (
    HeadwayGenHeDS,
    HeadwayGenConstant,
    HeadwayGenCongested,
    HeadwayGenFreeflow,
)
from .lfc import LaneFlowComposition
from ..lib.BTLS import _ConfigData, _TrafficGenerator
from math import isfinite
from numbers import Integral, Real
from sys import maxsize
from typing import Optional, Union

__all__ = ["TrafficGenerator"]


class Lane:
    def __init__(
        self,
        vehicle_gen: Union[VehicleGenNominal, VehicleGenGrave, VehicleGenGarage],
        headway_gen: Union[
            HeadwayGenHeDS, HeadwayGenConstant, HeadwayGenCongested, HeadwayGenFreeflow
        ],
        lfc: LaneFlowComposition,
    ):
        """
        The Lane instance sotres the information creating a traffic generator for a single lane.
        """

        self._index = lfc.lane_index  # 1-based global here
        self._dir = lfc.lane_dir
        self._vehicle_gen = vehicle_gen
        self._headway_gen = headway_gen
        self._lfc = lfc
        self._start_time = 0.0

        self._tag = (
            str(lfc.lane_index)
            + str(lfc.lane_dir)
            + vehicle_gen.tag
            + headway_gen.tag
            + lfc.tag
        )

    def __getstate__(self):
        attribute_dict = {}

        attribute_dict["tag"] = self._tag
        attribute_dict["index"] = self._index
        attribute_dict["dir"] = self._dir
        attribute_dict["vehicle_gen"] = self._vehicle_gen
        attribute_dict["headway_gen"] = self._headway_gen
        attribute_dict["lfc"] = self._lfc
        attribute_dict["start_time"] = self._start_time

        return attribute_dict

    def __setstate__(self, attribute_dict):
        self._tag = attribute_dict["tag"]
        self._index = attribute_dict["index"]
        self._dir = attribute_dict["dir"]
        self._vehicle_gen = attribute_dict["vehicle_gen"]
        self._headway_gen = attribute_dict["headway_gen"]
        self._lfc = attribute_dict["lfc"]
        self._start_time = attribute_dict["start_time"]

    @property
    def tag(self) -> str:
        return self._tag

    @property
    def index(self) -> int:
        return self._index

    @property
    def dir(self) -> int:
        return self._dir

    @property
    def vehicle_gen(
        self,
    ) -> Union[VehicleGenNominal, VehicleGenGrave, VehicleGenGarage]:
        return self._vehicle_gen

    @property
    def headway_gen(
        self,
    ) -> Union[
        HeadwayGenHeDS, HeadwayGenConstant, HeadwayGenCongested, HeadwayGenFreeflow
    ]:
        return self._headway_gen

    @property
    def lfc(self) -> LaneFlowComposition:
        return self._lfc

    @property
    def start_time(self) -> float:
        return self._start_time

    def set_start_time(self, start_time: float) -> None:
        self._start_time = start_time


# In fact, the data recorded in the lfc, aside from truck composition, is not accessed by the vehicle generator. The vehicle generator receives relevant data from the lfc through its `update()` method, which reads from the headway model data.
# Moreover, both the Vehicle Generator and the Headway Generator do not record any lane direction data from the lfc.
class TrafficGenerator:
    def __init__(self, no_lane: int):
        """
        The TrafficGenerator instance stores the information for creating CTrafficGenerator instances for each lane.

        Parameters
        ----------
        no_lane : int\n
            The number of lanes on the bridge.
        """

        self._tag = ""

        self._no_lane = no_lane
        self._lane_count = 0
        self._no_dir = None
        self._no_lane_dir_1 = None
        self._no_lane_dir_2 = None
        self._vehicle_classifier = 1
        self._gvm_limits = []

        self._lanes: list[Lane] = [None] * no_lane

    def __getstate__(self):
        attribute_dict = {}

        attribute_dict["tag"] = self._tag
        attribute_dict["no_lane"] = self._no_lane
        attribute_dict["no_dir"] = self._no_dir
        attribute_dict["no_lane_dir_1"] = self._no_lane_dir_1
        attribute_dict["no_lane_dir_2"] = self._no_lane_dir_2
        attribute_dict["vehicle_classifier"] = self._vehicle_classifier
        attribute_dict["lanes"] = self._lanes
        attribute_dict["gvm_limits"] = self._gvm_limits

        return attribute_dict

    def __setstate__(self, attribute_dict):
        self._tag = attribute_dict["tag"]
        self._no_lane = attribute_dict["no_lane"]
        self._no_dir = attribute_dict["no_dir"]
        self._no_lane_dir_1 = attribute_dict["no_lane_dir_1"]
        self._no_lane_dir_2 = attribute_dict["no_lane_dir_2"]
        self._vehicle_classifier = attribute_dict["vehicle_classifier"]
        self._lanes = attribute_dict["lanes"]
        self._gvm_limits = attribute_dict.get("gvm_limits", [])

    def add_lane(
        self,
        vehicle_gen: Union[VehicleGenNominal, VehicleGenGrave, VehicleGenGarage],
        headway_gen: Union[
            HeadwayGenHeDS, HeadwayGenConstant, HeadwayGenCongested, HeadwayGenFreeflow
        ],
        lfc: LaneFlowComposition,
    ) -> None:
        """
        Add information for a lane to set its traffic generator.

        Parameters
        ----------
        vehicle_gen : Union[VehicleGenNominal, VehicleGenGrave, VehicleGenGarage]\n
            The vehicle generator for the lane.

        headway_gen : Union[HeadwayGenHeDS, HeadwayGenConstant, HeadwayGenCongested, HeadwayGenFreeflow]\n
            The headway generator for the lane.

        lfc : LaneFlowComposition\n
            The lane flow composition for the lane.

        Returns
        -------
        None.
        """

        vehicle_gen._check_lfc(lfc)
        headway_gen._check_lfc(lfc)

        lane = Lane(vehicle_gen, headway_gen, lfc)
        self._tag += lane.tag

        self._lanes[self._lane_count] = lane
        self._lane_count += 1

        if self._lane_count == self._no_lane:
            self._set_lane_properties()

    def set_gvm_limit(
        self,
        limit_t: float,
        *,
        adherence_probability: float,
        adherence_cov: float,
        enforcement_uptime: float,
        enforcement_tolerance_t: float,
        enforcement_uncertainty_t: float,
        min_axles: int = 0,
        max_axles: Optional[int] = None,
    ) -> None:
        """
        Apply a gross vehicle mass (GVM) limit to every lane, for vehicles with
        min_axles to max_axles axles (by default every vehicle).

        Generated traffic is unrestricted by default. A limit replaces any set
        before whose axle range overlaps its own, so calls with disjoint ranges
        give each range its own limit, e.g. 46 t up to six axles
        (``max_axles=6``) and 68.5 t from seven (``min_axles=7``). Vehicles
        outside every range are not restricted.

        Parameters
        ----------
        limit_t : float
            Positive posted limit in tonnes, also the mode of the loading threshold.
        adherence_probability : float
            Probability (0 to 1) that an operator applies a loading threshold.
            Zero bypasses the operator check.
        adherence_cov : float
            Coefficient of variation of the lognormal loading threshold.
            Zero fixes the threshold at the posted limit.
        enforcement_uptime : float
            Fraction of time enforcement is active (0 to 1). Each candidate
            encounters enforcement independently.
        enforcement_tolerance_t : float
            Excess mass in tonnes at the centre of the normal detection curve.
        enforcement_uncertainty_t : float
            Standard deviation of the normal enforcement error in tonnes.
            Zero gives an exact cutoff above the limit plus tolerance.
        min_axles : int
            Fewest axles of the vehicles the limit applies to.
        max_axles : int, optional
            Most axles of the vehicles the limit applies to; None for no bound.

        Raises
        ------
        TypeError
            If a parameter is a boolean or is not a real number, or an axle
            count is not an integer.
        ValueError
            If a parameter is negative or nonfinite, the limit is zero,
            the adherence probability or enforcement uptime exceeds one,
            min_axles is negative or max_axles is below it.

        Notes
        -----
        Each draw gets a fresh operator response. A cautious operator may
        reject a legal load. Only dispatched vehicles above the posted limit
        face detection. With positive uncertainty, the probability of
        detection is uptime times the standard normal CDF evaluated at
        (excess mass minus tolerance) divided by uncertainty. At zero
        tolerance it approaches half the uptime just above the limit.

        BTLS resamples rejected vehicles within the same class and axle
        count, so under the same limit, before generating the headway. If
        10,000 retries fail, vehicle generation raises RuntimeError. Exclude
        prohibited classes from the traffic mix.
        """
        params = {
            "limit_t": limit_t,
            "adherence_probability": adherence_probability,
            "adherence_cov": adherence_cov,
            "enforcement_uptime": enforcement_uptime,
            "enforcement_tolerance_t": enforcement_tolerance_t,
            "enforcement_uncertainty_t": enforcement_uncertainty_t,
        }
        for name, value in params.items():
            if isinstance(value, bool) or not isinstance(value, Real):
                raise TypeError(f"{name} must be a real number.")
            if not isfinite(value) or value < 0:
                raise ValueError(f"{name} must be finite and nonnegative.")
        if limit_t == 0:
            raise ValueError("limit_t must be positive.")
        if adherence_probability > 1:
            raise ValueError("adherence_probability must be between 0 and 1.")
        if enforcement_uptime > 1:
            raise ValueError("enforcement_uptime must be between 0 and 1.")
        most = maxsize if max_axles is None else max_axles
        for name, value in (("min_axles", min_axles), ("max_axles", most)):
            if isinstance(value, bool) or not isinstance(value, Integral):
                raise TypeError(f"{name} must be an integer.")
        if not 0 <= min_axles <= most:
            raise ValueError("min_axles must be nonnegative and at most max_axles.")

        kn_per_tonne = 9.81
        self._gvm_limits.append((
            limit_t * kn_per_tonne,
            adherence_probability,
            adherence_cov,
            enforcement_uptime,
            enforcement_tolerance_t * kn_per_tonne,
            enforcement_uncertainty_t * kn_per_tonne,
            min_axles,
            most,
        ))

    def set_start_time(self, start_time: Union[float, list[float]]) -> None:
        """
        Set the start time for the traffic generators.

        Parameters
        ----------
        start_time : Union[float,list[float]]\n
            The start time for the traffic generators. \n
            If a float is provided, all traffic generators will have the same start time. \n
            If a list of float is provided, the length of the list should be equal to the number of lanes on the bridge, \n
            and each traffic generator will have the corresponding start time.

        Returns
        -------
        None.
        """

        if isinstance(start_time, float):
            for lane in self._lanes:
                lane.set_start_time(start_time)
        elif isinstance(start_time, list) and len(start_time) == self._no_lane:
            for index, time in enumerate(start_time):
                self._lanes[index].set_start_time(time)
        else:
            raise ValueError(
                "start_time should be either a float or a list of float with length equal to no_lane."
            )

    def _get_traffic_generator(self, bridge_length: float) -> list[_TrafficGenerator]:
        """
        Get a list of CTrafficGenerator instances for each lane.

        Parameters
        ----------
        bridge_length : float\n
            The length of the bridge in m. \n
            This bridge length is to prevent vehicle overlap.
        """

        self._check_vehicle_classifier()

        generator_list = [None] * self._no_lane

        config = _ConfigData()
        config._setRoad(
            self._no_lane, self._no_dir, self._no_lane_dir_1, self._no_lane_dir_2
        )

        for i in range(self._no_lane):
            traffic_generator = _TrafficGenerator(config)

            lfc = self._lanes[i].lfc._get_LFC()  # real CLaneFlowComposition instance

            vehicle_gen, _ = self._lanes[i].vehicle_gen._get_generator(
                lfc
            )  # real CVehGenXXX instance
            for gvm_limit in self._gvm_limits:
                vehicle_gen.setGVMLimit(*gvm_limit)

            headway_gen, headway_gen_data = self._lanes[i].headway_gen._get_generator(
                lfc
            )  # real CFowGenXXX instance

            headway_gen._setMaxBridgeLength(
                bridge_length
            )  # This is its right place, absolutely!

            traffic_generator.setLaneData(
                lfc, vehicle_gen, headway_gen, self._lanes[i].start_time
            )  # 0-based global index here
            traffic_generator.initLane(headway_gen_data)

            generator_list[i] = traffic_generator

        return generator_list

    @property
    def tag(self) -> str:
        return self._tag

    @property
    def no_lane(self) -> int:
        return self._no_lane

    @property
    def no_dir(self) -> int:
        return self._no_dir

    @property
    def no_lane_dir_1(self) -> int:
        return self._no_lane_dir_1

    @property
    def no_lane_dir_2(self) -> int:
        return self._no_lane_dir_2

    @property
    def vehicle_classifier(self) -> int:
        return self._vehicle_classifier

    def _check_vehicle_classifier(self):
        if not (
            all(lane.vehicle_gen._get_VC() == 0 for lane in self._lanes)
            or all(lane.vehicle_gen._get_VC() == 1 for lane in self._lanes)
        ):
            raise RuntimeError(
                "Vehicle classifier should be the same for all vehicle generators."
            )

        self._vehicle_classifier = self._lanes[0].vehicle_gen._get_VC()

    def _set_lane_properties(self):
        lanes_dirs = [lane.dir for lane in self._lanes]
        self._no_dir = max(lanes_dirs)
        self._no_lane_dir_1 = lanes_dirs.count(1)
        self._no_lane_dir_2 = lanes_dirs.count(2)
