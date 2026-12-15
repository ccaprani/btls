import pandas as pd
from pathlib import Path
from typing import Literal
from ...lib.BTLS import Vehicle

__all__ = ["read_event_file"]


def read_event_file(
    file_path: Path, file_format: Literal[1, 2, 3, 4] = 1
) -> pd.DataFrame:
    """
    A standard read-in function for BM_by_no_trucks, BM_by_mixed and POT_vehicle files.\n
    These files do not have headers.

    Parameters
    ----------
    file_path : Path\n
        The path to the BM or POT event file.\n
    file_format : Literal[1,2,3,4], optional\n
        Default is 1 (CASTOR format), which earlier versions always assumed.\n
        The format the vehicle lines were written in, i.e. the
        vehicle_file_format the simulation was run with.\n
        1: CASTOR format.\n
        2: BEDIT format.\n
        3: DITIS format.\n
        4: MON format.

    Returns
    -------
    pd.DataFrame\n
        One row per effect, with its vehicles in the Trucks column.

    Raises
    ------
    ValueError
        If an effect record is invalid or a vehicle record is truncated.
    """

    # CASTOR, BEDIT and DITIS pad to the maximum axle count. MON has
    # a 50-character header followed by ten characters per axle.
    record_width = {1: 77, 2: 152, 3: 214, 4: 50}[file_format]
    data_rows = []

    with open(file_path, "r") as file:
        index = None
        for line in file:
            fields = line.split()
            if len(fields) == 1:
                index = fields[0]
                continue

            if index is None or len(fields) != 5 or not fields[-1].isdigit():
                raise ValueError(f"Invalid effect record in {file_path}: {line!r}")

            # Fixed-width vehicle records can also split into five fields.
            # The last field of the effect gives the number of records to read.
            vehicles = []
            for _ in range(int(fields[-1])):
                record = next(file, "").rstrip("\n")
                width = record_width
                if file_format == 4 and len(record) >= width:
                    width += 10 * int(record[26:28])
                if len(record) < width:
                    raise ValueError(
                        f"Truncated vehicle record in {file_path}, event {index}"
                    )
                vehicle = Vehicle(0)
                vehicle._create(record, file_format)
                vehicles.append(vehicle)
            data_rows.append([index] + fields + [vehicles])

    # Set column ids
    column_ids = [
        "Index",
        "Effect",
        "Value",
        "Time",
        "Position on Bridge",
        "No. Vehicles",
        "Trucks",
    ]  # The "Position on Bridge" means the distance of the first axle of the first truck on the bridge relative to the bridge datum, at the time of the crossing event maximum effect being reached.

    if not data_rows:
        return pd.DataFrame(columns=column_ids)

    # Convert to DataFrame
    return_data = pd.DataFrame(data_rows)
    return_data.columns = column_ids

    # Convert data types
    return_data["Index"] = return_data["Index"].astype(int)
    return_data["Effect"] = return_data["Effect"].astype(int)
    return_data["Value"] = return_data["Value"].astype(float)
    return_data["Time"] = return_data["Time"].astype(float)
    return_data["Position on Bridge"] = return_data["Position on Bridge"].astype(float)
    return_data["No. Vehicles"] = return_data["No. Vehicles"].astype(int)
    # return_data["Trucks"] keeps unchanged

    return return_data
