"""
The module that assembles everything together for the simulation. \n
The methods and classes that are not defined in Python are defined in C++ py_main.cpp.
"""

from .lib.BTLS import Vehicle, _VehClassPattern, _VehClassAxle, _VehicleBuffer
from .bridge import Bridge
from .traffic import TrafficGenerator, TrafficLoader
from .output import OutputConfig, _OutputManager
from .output.chunked_manager import _ChunkedOutputManager
from concurrent.futures import ProcessPoolExecutor
from copy import deepcopy
from dataclasses import dataclass, replace
from typing import Union
from pathlib import Path
import importlib.metadata as package_metadata
import multiprocessing
import numbers
import numpy as np
import secrets
import os
import sys
import platform

__all__ = ["Simulation"]


class Simulation:
    def __init__(self, output_dir: Path = Path("./")):
        """
        This is the class for setting and running simulations.

        Parameters
        ----------
        output_dir : Path, optional\n
            The output directory for the simulation results. The default is "./".
        """

        self._sim_count = 0
        self._sim_argument = []
        self._sim_output = {}
        self._output_root = (
            Path(output_dir).resolve()
            if not isinstance(output_dir, Path)
            else output_dir.resolve()
        )
        self._write_version_info()

    def add_sim(
        self,
        bridge: Bridge = None,
        traffic: Union[TrafficGenerator, TrafficLoader] = None,
        no_day: int = None,
        output_config: OutputConfig = None,
        time_step: float = 0.1,
        min_gvw: int = 0,
        vehicle: Vehicle = None,
        active_lane: list[int] = None,
        tag: str = None,
        seed: int = None,
        no_chunk: int = None,
        **kwargs,
    ) -> None:
        """
        Add a simulation to the simulation queue.

        Parameters
        ----------
        bridge : Bridge, optional\n
            The bridge to be calculated load effect. If not provided, there will not be load effect calculation.

        traffic : Union[TrafficGenerator,TrafficLoader], optional\n
            The traffic can be either generated or recorded.

        no_day : int, optional\n
            The number of days to be simulated (in day). If not provided, the number of days will be the same as the recorded traffic (if given). A single-vehicle simulation will ignore this argument.

        output_config : OutputConfig, optional\n
            The output configuration. This argument is essential for traffic simulation. A single-vehicle simulation will ignore this argument.

        time_step : float, optional\n
            The calculation time step (in s) for the simulation (about precision). This argument is only used in load effect calculation for traffic simulation. A single-vehicle simulation will ignore this argument.

        min_gvw : int, optional\n
            The minimum gross vehicle weight (in kN) to be considered in the load effect calculation for traffic simulation. A single-vehicle simulation will ignore this argument.

        vehicle : Vehicle, optional\n
            The vehicle for a single-vehicle simulation.

        active_lane : list[int], optional\n
            One-based global lane indices. The default is all lanes. For
            recorded traffic, the selection is copied when queued and
            must include at least one lane with vehicles.

        tag : str, optional\n
            The tag for the simulation. The default tag will be "Sim_{Simulation Order}".

        seed : int, optional\n
            Seed for the C++ random number generator. If provided,
            ``libbtls.seed(seed)`` is called at the start of this
            simulation, making the traffic generation deterministic.
            For chunked runs this is the master seed. Repeating the
            same seed and chunk count reproduces the same streams on
            any number of cores.

        no_chunk : int, optional\n
            The number of equal whole-day chunks to split generated traffic into. The default None (or 1) gives a continuous simulation. \n
            Each chunk starts with an empty bridge and independent traffic. It counts arrivals up to and including the cutoff and stops crossing calculations at its end. \n
            Vehicles and events do not carry across chunk boundaries. This can change results relative to a continuous run, especially under congestion. See get_output().

        Keyword Arguments
        -----------------
        overlap_avoid_distance : float, optional\n
            The minimum chase distance (in m) between two vehicles to avoid overlap (should equal to bridge length). If the bridge argument has an input then no need to specify this argument. The default is 100.0.

        track_progress : bool, optional\n
            Whether to track the simulation progress. A single-vehicle simulation will ignore this argument. The default is False.
        """

        if isinstance(traffic, TrafficLoader):
            lanes = traffic._lanes_vehicles
            if active_lane is not None:
                no_lane = traffic.no_lane
                if not isinstance(active_lane, list):
                    raise TypeError("Argument active_lane needs to be a list.")
                if not active_lane or not all(
                    isinstance(lane, numbers.Integral) and 1 <= lane <= no_lane
                    for lane in active_lane
                ):
                    raise ValueError(
                        "active_lane must be a non-empty list of lane indices from 1 "
                        f"to {no_lane} (1-based), got {active_lane}."
                    )
                active_lane = [int(lane) for lane in active_lane]
                lanes = [lanes[lane - 1] for lane in active_lane]
            if not any(lanes):
                raise ValueError("No vehicles in any simulated lane.")

        if no_chunk is None:
            no_chunk = 1
        if isinstance(no_chunk, bool) or not isinstance(no_chunk, int) or no_chunk < 1:
            raise ValueError("no_chunk must be a positive integer.")
        if no_chunk > 1:
            _validate_chunks(traffic, vehicle, no_day, no_chunk, output_config)

        sim_tag = tag if tag is not None else f"Sim_{self._sim_count + 1}"
        if no_chunk > 1:
            directory = (self._output_root / str(sim_tag)).resolve()
            if (
                self._output_root not in directory.parents
                or Path(str(sim_tag)).is_absolute()
            ):
                raise ValueError("Chunked simulation tag must be inside the output root.")
            if seed is None:
                seed = secrets.randbits(32)
            # The internal sidecar flag must not affect a later continuous run.
            output_config = deepcopy(output_config)
            if output_config._Output.Fatigue.DO_FATIGUE_RAINFLOW:
                output_config._Output.Fatigue.WRITE_RAINFLOW_RESIDUALS = True

        for queued in self._sim_argument:
            if no_chunk > 1 or queued.no_chunk > 1:
                path = (self._output_root / str(sim_tag)).resolve()
                other = (self._output_root / str(queued.sim_tag)).resolve()
                if path.is_relative_to(other) or other.is_relative_to(path):
                    raise ValueError("Chunked simulations need separate output directories.")

        self._sim_argument.append(
            _SimTask(
                bridge=bridge,
                traffic=traffic,
                no_day=no_day,
                output_config=output_config,
                time_step=time_step,
                min_gvw=min_gvw,
                vehicle=vehicle,
                active_lane=active_lane,
                sim_tag=sim_tag,
                overlap_avoid_distance=kwargs.get("min_chase_distance", 100.0),
                track_progress=kwargs.get("track_progress", False),
                output_root=self._output_root,
                seed=seed,
                no_chunk=no_chunk,
            )
        )
        self._sim_count += 1

    def run(self, no_core: int = None) -> None:
        """
        Run the simulations. \n

        Parameters
        ----------
        no_core : int, optional\n
            The number of cores to be used for multi-core running. \n
            If no_core is one or there is only one task (a simulation or a chunk), the running will be single-core. \n
            Otherwise, the running will be multi-core and all simulations and chunks share one process pool. Guard the script entry point with ``if __name__ == "__main__":`` in this case. \n
            By default, (no_cpu_logic_core - 2) processes will be used for multi-core running.

        Returns
        -------
        None
        """
        if no_core is None:
            no_core = max(1, multiprocessing.cpu_count() - 2)
        if no_core < 1:
            raise ValueError("no_core must be positive.")

        tasks = [part for sim in self._sim_argument for part in sim.parts()]
        if no_core == 1 or len(tasks) <= 1:
            self._collect(map(_run_task, tasks))
        else:
            with ProcessPoolExecutor(
                max_workers=min(no_core, len(tasks)),
                mp_context=multiprocessing.get_context("spawn"),
            ) as pool:
                self._collect(pool.map(_run_task, tasks))

    def _collect(self, results):
        # Both map implementations yield results in submission order.
        for sim in self._sim_argument:
            if sim.no_chunk == 1:
                self._sim_output[sim.sim_tag] = next(results)
            else:
                managers = [next(results) for _ in range(sim.no_chunk)]
                self._sim_output[sim.sim_tag] = _ChunkedOutputManager(
                    managers,
                    [sim.no_day // sim.no_chunk] * sim.no_chunk,
                    sim.sim_tag,
                    master_seed=sim.seed,
                )

    def get_output(self) -> dict[str, Union[_OutputManager, _ChunkedOutputManager]]:
        """
        Get the output manager for each simulation.

        Returns
        -------
        dict[str, Union[_OutputManager, _ChunkedOutputManager]]
            A dict storing output manager for each simulation.\n
            The keys are the sim_tags.\n
            For chunked simulations, read_data() returns merged tables and read_chunk_data() exposes individual outputs under <tag>/chunk_000, <tag>/chunk_001, ...
        """

        return self._sim_output

    def get_no_sim(self) -> int:
        """
        Get the number of simulations.

        Returns
        -------
        int
            The number of simulations.
        """

        return self._sim_count

    def _write_version_info(self):
        """
        This method writes the Python and pybtls version information to the output directory.
        """

        os.makedirs(self._output_root, exist_ok=True)
        version_file_path = self._output_root / "sim_version_info.txt"

        pybtls_version = package_metadata.version("pybtls")
        python_version = sys.version
        cpu_architecture = platform.machine()

        with open(version_file_path, "w") as version_file:
            version_file.write(f"PyBTLS Version: {pybtls_version}\n")
            version_file.write(f"Python Version: {python_version}\n")
            version_file.write(f"CPU Architecture: {cpu_architecture}\n")


def _validate_chunks(traffic, vehicle, days, count, config):
    if vehicle is not None or not isinstance(traffic, TrafficGenerator):
        raise ValueError("no_chunk requires a TrafficGenerator.")
    if any(lane is None or lane.start_time != 0 for lane in traffic._lanes):
        raise ValueError("no_chunk requires all lanes configured with zero start time.")
    if not isinstance(days, numbers.Integral) or days <= 0 or days % count:
        raise ValueError("no_day must be a positive integer divisible by no_chunk.")
    if not isinstance(config, OutputConfig):
        raise TypeError("no_chunk requires an OutputConfig.")

    duration = (days // count) * 86400
    out = config._Output
    bm, pot, stats = out.BlockMax, out.POT, out.Stats
    if bm.WRITE_BM:
        block = bm.BLOCK_SIZE_DAYS * 86400 + bm.BLOCK_SIZE_SECS
        if not block or duration % block:
            raise ValueError("Chunk length must be a multiple of the BM block size.")
    if pot.WRITE_POT_COUNTER:
        block = pot.POT_COUNT_SIZE_DAYS * 86400 + pot.POT_COUNT_SIZE_SECS
        if not block or duration % block:
            raise ValueError("Chunk length must be a multiple of the POT block size.")
    if stats.WRITE_SS_INTERVALS:
        interval = stats.WRITE_SS_INTERVAL_SIZE
        if not interval or duration % interval:
            raise ValueError("Chunk length must be a multiple of the statistics interval.")


def _run_task(task):
    # Sending a bound Simulation method would pickle the entire queue.
    cwd = Path.cwd()
    try:
        if task.traffic is not None:
            return task._single_traffic_sim()
        if task.vehicle is not None:
            return task._single_vehicle_sim()
        raise ValueError("Either traffic or vehicle should be provided.")
    finally:
        os.chdir(cwd)


@dataclass(frozen=True)
class _SimTask:
    bridge: Bridge | None
    traffic: TrafficGenerator | TrafficLoader | None
    no_day: int | None
    output_config: OutputConfig | None
    time_step: float
    min_gvw: int
    vehicle: Vehicle | None
    active_lane: list[int] | None
    sim_tag: str
    overlap_avoid_distance: float
    track_progress: bool
    output_root: Path
    seed: int | None
    no_chunk: int

    def parts(self):
        if self.no_chunk == 1:
            yield self
            return
        for index in range(self.no_chunk):
            stream = np.random.SeedSequence([self.seed, index])
            yield replace(
                self,
                no_day=self.no_day // self.no_chunk,
                sim_tag=f"{self.sim_tag}/chunk_{index:03d}",
                seed=int(stream.generate_state(1)[0]),
            )

    def _single_vehicle_sim(self) -> _OutputManager:
        bridge, vehicle = self.bridge, self.vehicle
        active_lane = self.active_lane
        sim_tag, output_root = self.sim_tag, self.output_root
        os.makedirs(output_root / str(sim_tag), exist_ok=False)
        os.chdir(output_root / str(sim_tag))

        if not isinstance(bridge, Bridge):
            raise TypeError("Argument bridge needs to be Bridge type.")

        if not isinstance(vehicle, Vehicle):
            raise TypeError("Argument vehicle needs to be Vehicle type.")

        if active_lane is None:
            lane_for_calc = list(range(1, bridge.no_lane + 1))  # 1-based global index
        else:
            if not isinstance(active_lane, list):
                raise TypeError("Argument active_lane needs to be a list.")
            if max(active_lane) > bridge.no_lane:
                raise ValueError(
                    "The maximum lane index in active_lane is larger than the number of lanes on the bridge."
                )
            lane_for_calc = active_lane  # 1-based global index

        no_dir = 2
        bridge_length = bridge.length
        vehicle_time_gap = 2 * (bridge_length + vehicle.get_length()) / 1.0  # in s

        vehicle.set_velocity(1.0)  # 1 m/s

        no_lane_dir_1 = [bridge.no_lane, 0]
        no_lane_dir_2 = [0, bridge.no_lane]

        output_config = OutputConfig()
        output_config.set_event_output(
            write_time_history=True, write_each_event=True
        )  # set output

        for i in range(no_dir):
            current_time = 0.0
            vehicle.set_time(current_time)

            os.mkdir("dir" + str(i + 1))
            os.chdir("dir" + str(i + 1))
            output_config._setRoad(
                bridge.no_lane, 1, no_lane_dir_1[i], no_lane_dir_2[i]
            )
            load_calc = bridge._get_bridge(
                output_config
            )  # vehicle drive from one dirn then another

            load_calc.initializeDataMgr(current_time)
            load_calc.setCalcTimeStep(0.01)

            for j, lane_index in enumerate(lane_for_calc):
                next_arrival_time = (j + 1) * vehicle_time_gap
                vehicle.set_time(current_time)

                vehicle.set_direction(i + 1)
                vehicle.set_local_from_global_lane(lane_index, bridge.no_lane)
                load_calc.addVehicle(vehicle)
                load_calc.update(next_arrival_time, current_time)

                current_time = next_arrival_time

            load_calc.finish()
            os.chdir("..")

        return _OutputManager(output_root, sim_tag, None)

    def _single_traffic_sim(self) -> _OutputManager:
        bridge, traffic, no_day = self.bridge, self.traffic, self.no_day
        output_config, active_lane = self.output_config, self.active_lane
        output_root, sim_tag = self.output_root, self.sim_tag
        if self.seed is not None:
            from .lib import libbtls

            libbtls.seed(self.seed)

        os.makedirs(output_root / str(sim_tag), exist_ok=False)
        os.chdir(output_root / str(sim_tag))

        if isinstance(traffic, TrafficGenerator) and no_day is None:
            raise ValueError("Argument no_day is not given.")
        elif isinstance(traffic, TrafficLoader) and no_day is None:
            no_day = traffic.sim_day
        else:
            no_day = int(no_day)

        if not isinstance(output_config, OutputConfig):
            raise TypeError("Argument output needs to be OutputConfig type.")

        output_config._setRoad(
            traffic.no_lane,
            traffic.no_dir,
            traffic.no_lane_dir_1,
            traffic.no_lane_dir_2,
        )  # this info is used by VehBuffer and EventManager(in CBridge)

        if traffic.vehicle_classifier == 0:
            vehicle_classifier = _VehClassAxle()
        else:
            vehicle_classifier = _VehClassPattern()

        current_time = traffic.start_time if isinstance(traffic, TrafficLoader) else 0.0
        end_time = current_time + no_day * 86400.0  # 24*3600

        vehicle_buffer = _VehicleBuffer(output_config, vehicle_classifier, current_time)
        bridge_length = self.overlap_avoid_distance  # magic number, to avoid vehicle overlap

        if self.track_progress:
            current_day = int(current_time // 86400)
            sim_progress_print = ""
            print("Starting simulation...")
            print("Day complete...")

        if isinstance(bridge, Bridge):
            load_calc = bridge._get_bridge(output_config)
            if bridge.no_lane != traffic.no_lane:
                raise RuntimeError(
                    "The number of lanes in the bridge and traffic generator are not equal."
                )
            load_calc.initializeDataMgr(current_time)
            load_calc.setCalcTimeStep(self.time_step)
            bridge_length = bridge.length

        if isinstance(traffic, TrafficGenerator):
            lane_list = traffic._get_traffic_generator(bridge_length)
        elif isinstance(traffic, TrafficLoader):
            lane_list = traffic._get_traffic_loader()
        else:
            raise TypeError(
                "traffic should be either TrafficGenerator or TrafficLoader."
            )

        if active_lane is None:
            lane_for_calc = lane_list
        else:
            if not isinstance(active_lane, list):
                raise TypeError("Argument active_lane needs to be a list.")
            if max(active_lane) > traffic.no_lane:
                raise ValueError(
                    "The maximum lane index in active_lane is larger than the number of lanes on the bridge."
                )
            lane_for_calc = [lane_list[i - 1] for i in active_lane]

        if isinstance(traffic, TrafficLoader):
            lane_for_calc = [lane for lane in lane_for_calc if lane.getNoVehicles() > 0]
            if not lane_for_calc:
                raise ValueError("No vehicles in any simulated lane.")

        while current_time <= end_time:
            lane_for_calc = sorted(lane_for_calc, key=lambda t: t.getNextArrivalTime())

            next_arrival_time = lane_for_calc[0].getNextArrivalTime()
            if self.no_chunk > 1 and next_arrival_time > end_time:
                break
            vehicle = lane_for_calc[0].getNextVehicle()

            if (
                vehicle is None
            ):  # This is to skip the empty (NoneType) vehicle at the end of Read&Sim
                break

            vehicle_buffer.addVehicle(vehicle)
            if isinstance(bridge, Bridge):
                load_calc.update(next_arrival_time, current_time)
                if vehicle.get_gvw() > int(self.min_gvw):  # BTLS requires in size_t kN
                    load_calc.addVehicle(vehicle)

            current_time = vehicle.get_time()

            if self.track_progress:
                if current_time > 86400 * (current_day + 1):
                    current_day += 1
                    sim_progress_print += "\t" + str(current_day)
                    if current_day % 10 == 0:
                        print(sim_progress_print)
                        sim_progress_print = ""

        if isinstance(bridge, Bridge):
            if self.no_chunk > 1:
                load_calc.update(end_time, current_time)
            load_calc.finish()

        vehicle_buffer.flushBuffer()

        output = _OutputManager(output_root, sim_tag, output_config)
        if self.no_chunk > 1:
            output._event_count = (
                load_calc.getEventCount() if isinstance(bridge, Bridge) else 0
            )
        return output
