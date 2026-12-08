import pycba as cba
import pybtls as pb
from pathlib import Path

__all__ = [
    "remove_folder",
    "get_cba_IL",
    "make_vehicle",
    "make_il7_bridge",
    "loader_from_rows",
]


def remove_folder(folder):
    path = Path(folder)
    if path.exists() and path.is_dir():
        for child in path.iterdir():
            if child.is_file():
                child.unlink()
            else:
                remove_folder(child)
        path.rmdir()


def get_cba_IL(
    beam_string: str, beam_position: float, beam_LE: str, resolution: float = 0.1
):

    (L, EI, R, eType) = cba.parse_beam_string(beam_string)
    ils = cba.InfluenceLines(L, EI, R, eType)
    ils.create_ils(step=resolution)
    x, eta = ils.get_il(beam_position, beam_LE)

    return x, eta


def make_vehicle(t, weight, speed=1.0):
    vehicle = pb.Vehicle(no_axles=2)
    vehicle.set_axle_weights([weight / 2] * 2)
    vehicle.set_axle_spacings([1.0, 0.0])
    vehicle.set_axle_widths([2.0, 2.0])
    vehicle.set_time(t)
    vehicle.set_velocity(speed)
    return vehicle


def make_il7_bridge():
    bridge = pb.Bridge(length=20.0, no_lane=1)
    il = pb.InfluenceLine(IL_type="built-in")
    il.set_IL(id=7, length=20.0)
    bridge.add_load_effect(inf_line_surf=il, threshold=1.0)
    return bridge


def loader_from_rows(rows):
    traffic = pb.TrafficLoader(no_lane=1)
    traffic.add_traffic(traffic=[make_vehicle(*row) for row in rows])
    return traffic
