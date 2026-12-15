"""
The methods and classes that are not defined in Python are defined in C++ py_main.cpp.
"""

import pandas as pd
from ..lib.BTLS import Vehicle

__all__ = ["vehicle_list_to_df", "df_to_vehicle_list"]


# Match CVehicle::getPropInTuple and setPropByTuple, including the date order.
_VEHICLE_COLUMNS = [
    "Head",  # vehicle id
    "Day",
    "Month",
    "Year",
    "Hour",
    "Min",
    "Sec",  # the only float value related to time
    "NoAxles",
    "NoAxleGroups",
    "GVW",  # in kN
    "Velocity",  # in m/s
    "Length",  # in m
    "Lane",  # 1-based local lane number
    "Dir",  # 1 or 2
    "Trns",  # in meters, transverse position on lane
    "AxleWeights",  # list, all in kN
    "AxleSpacings",  # list, all in m
    "AxleWidths",  # list, all in m, 1.98m by default
]


def vehicle_list_to_df(vehicle_list: list[Vehicle]) -> pd.DataFrame:
    """
    Convert a list of Vehicle objects to a pandas DataFrame.

    Parameters
    ----------
    vehicle_list : list[Vehicle]\n
        List of Vehicle objects.

    Returns
    -------
    pd.DataFrame\n
        A DataFrame with the BTLS year, month and day in separate columns.
    """

    if not all(isinstance(vehicle, Vehicle) for vehicle in vehicle_list):
        raise ValueError("All vehicles in the list must be of type Vehicle.")

    data_list = [vehicle._get_all_properties() for vehicle in vehicle_list]
    data = pd.DataFrame(data_list, columns=_VEHICLE_COLUMNS)
    # Keep the public DataFrame column order.
    return data[["Head", "Year", "Month", "Day", *_VEHICLE_COLUMNS[4:]]]


def df_to_vehicle_list(df: pd.DataFrame) -> list[Vehicle]:
    """
    Convert a pandas DataFrame to a list of Vehicle objects.

    Parameters
    ----------
    df : pd.DataFrame\n
        A DataFrame containing vehicle properties in any column order.

    Returns
    -------
    list[Vehicle]\n
        A list of Vehicle objects.
    """

    if not all(col in df.columns for col in _VEHICLE_COLUMNS):
        raise ValueError("DataFrame must contain all the required columns.")

    # Recalculate the GVW and Length just in case if AxleWeights and AxleSpacings are modified. The NoAxles should not be modified; instead, a new vehicle should be created if user wants to change the number of axles.
    df["GVW"] = df["AxleWeights"].apply(lambda x: sum(x))
    df["Length"] = df["AxleSpacings"].apply(lambda x: sum(x))

    vehicle_list = []
    for row in df[_VEHICLE_COLUMNS].itertuples(index=False, name=None):
        vehicle = Vehicle(0)  # 0 does not matter
        vehicle._set_all_properties(row)
        vehicle_list.append(vehicle)

    return vehicle_list
