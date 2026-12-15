import pandas as pd
from pathlib import Path

__all__ = ["read_BM_CLE"]


def read_BM_CLE(
    file_path: Path, no_lines: int = None, start_line: int = 1
) -> pd.DataFrame:
    """
    Read the coincident block maxima from pybtls results.\n
    This output file has a header.

    Parameters
    ----------
    file_path : Path\n
        The path to the coincident block-maximum file.\n
    no_lines : int, optional\n
        The number of data lines to read. The default is all lines.\n
    start_line : int, optional\n
        The first data line to read. The default is 1.

    Returns
    -------
    pd.DataFrame\n
        One row per block and load effect. Index is the block number.
        The block maximum is the value with the largest magnitude,
        reported with its sign. Time is in seconds, and the Effect columns
        give all load effects at that instant. A block with no event of its
        own has missing time and values because there is no instant to report.
    """
    try:
        return pd.read_csv(
            file_path,
            sep="\t",
            skiprows=range(1, start_line),
            nrows=no_lines,
        )
    except pd.errors.EmptyDataError:
        return pd.DataFrame(
            columns=["Index", "Max Effect", "Time", "Max Value"]
        )
