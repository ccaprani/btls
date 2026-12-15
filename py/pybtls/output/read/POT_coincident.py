import pandas as pd
from pathlib import Path

__all__ = ["read_POT_CLE"]


def read_POT_CLE(
    file_path: Path, no_lines: int = None, start_line: int = 1
) -> pd.DataFrame:
    """
    Read the coincident load effects at peaks over threshold.

    Parameters
    ----------
    file_path : Path
        Path to the tab-separated POT coincident file.
    no_lines : int, optional
        Number of observations to read. The default is all observations.
    start_line : int, optional
        First data line to read, counting from 1 after the header.

    Returns
    -------
    pd.DataFrame
        One row per qualifying event and effect. Index identifies the
        original event. Max Effect is the one-based load effect number.
        The Effect columns give all values at the peak time in seconds.
    """
    return pd.read_csv(
        file_path,
        sep="\t",
        skiprows=range(1, start_line),
        nrows=no_lines,
    )
