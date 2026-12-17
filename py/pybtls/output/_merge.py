"""Rebase chunk-local output records and combine whole-run statistics."""

from copy import deepcopy
from pathlib import Path

import numpy as np
import pandas as pd

from ..lib import libbtls


def _shift_vehicles(vehicles, seconds):
    # DataFrame.copy() does not copy the Vehicle objects inside each list.
    shifted = deepcopy(vehicles)
    for vehicle in shifted:
        vehicle.set_time(vehicle.get_time() + seconds)
    return shifted


def _shift_dates(frame, days):
    # The BTLS calendar uses 25 days per month and 10 months per year.
    absolute = frame["Year"] * 250 + (frame["Month"] - 1) * 25 + frame["Day"] - 1
    absolute += days
    frame["Year"] = absolute // 250
    frame["Month"] = absolute % 250 // 25 + 1
    frame["Day"] = absolute % 25 + 1


def merge_rows(key, frames, day_offsets, index_offsets):
    """Join sparse records without compressing time across missing files."""
    shifted = []
    for frame, days, index_offset in zip(frames, day_offsets, index_offsets):
        if frame is None or frame.empty:
            continue
        df = frame.copy()
        if days:
            if key == "traffic":
                _shift_dates(df, days)
            elif key == "traffic_statistics":
                df["Hour"] += days * 24
            else:
                seconds = days * 86400
                for column in df.columns:
                    if column == "Time" or column.endswith(" Time"):
                        df[column] += seconds
                if "Vehicles" in df:
                    df["Vehicles"] = [
                        _shift_vehicles(v, seconds) for v in df["Vehicles"]
                    ]
        if index_offset:
            index = {"BM_summary": "Block Index", "POT_counter": "Block"}.get(
                key, "Index"
            )
            df[index] += index_offset
        shifted.append(df)

    if not shifted:
        return next(frame for frame in frames if frame is not None).copy()

    if key == "BM_summary":
        # Match read_BM_S for truck-count categories absent from an observed
        # block. Do not add blocks after the last event or fill measured NaNs.
        columns = max(shifted, key=lambda frame: len(frame.columns)).columns
        shifted = [df.reindex(columns=columns, fill_value=0.0) for df in shifted]

    merged = pd.concat(shifted, ignore_index=True)
    if key == "POT_summary":
        merged["Peak Index"] = range(1, len(merged) + 1)
    elif key == "POT_vehicle":
        # These per-effect files restart numbering at each buffer flush.
        # Each peak contributes one row per load effect, starting at effect 1.
        merged["Index"] = (merged["Effect"] == 1).cumsum()
    return merged


def merge_cumulative_stats(frames):
    """Pool per-effect central moments from rounded SS_C text summaries."""
    stats = pd.concat(frames, ignore_index=True)
    rows = []
    for effect, group in stats.groupby("Effect", sort=False):
        observed = group[group["No. Events"] > 0]
        if observed.empty:
            # Preserve the engine's values for an empty population.
            rows.append(group.iloc[:1].to_dict("records")[0])
            continue

        counts = observed["No. Events"].to_numpy()
        total = counts.sum()
        means = observed["Mean"].to_numpy()
        mean = np.average(means, weights=counts)
        delta = means - mean

        # Invert CEventStatistics::finalize(), then shift the central sums
        # of each chunk to the pooled mean by the binomial expansion.
        m2 = (counts - 1) * observed["Variance"].fillna(0).to_numpy()
        m3 = observed["Skewness"].fillna(0).to_numpy() * m2**1.5 / np.sqrt(counts)
        m4 = (observed["Kurtosis"] + 3).fillna(0).to_numpy() * m2**2 / counts
        s2 = (m2 + counts * delta**2).sum()
        s3 = (m3 + 3 * delta * m2 + counts * delta**3).sum()
        s4 = (m4 + 4 * delta * m3 + 6 * delta**2 * m2 + counts * delta**4).sum()
        variance = s2 / (total - 1) if total > 1 else np.nan
        rows.append(
            {
                "Effect": effect,
                "No. Events": total,
                "No. Vehicles": observed["No. Vehicles"].sum(),
                "No. Trucks": observed["No. Trucks"].sum(),
                "Min": observed["Min"].min(),
                "Max": observed["Max"].max(),
                "Mean": mean,
                "Std Dev": np.sqrt(variance),
                "Variance": variance,
                "Skewness": np.sqrt(total) * s3 / s2**1.5 if s2 else np.nan,
                "Kurtosis": total * s4 / s2**2 - 3 if s2 else np.nan,
            }
        )
    return pd.DataFrame(rows, columns=stats.columns)


def merge_rainflow(frames, residual_paths: list[Path]):
    """Sum closed cycles and close the concatenated residuals exactly once."""
    settings = None
    residuals = []
    for path in residual_paths:
        with path.open() as file:
            decimal, cutoff = file.readline().split()
            header = (int(decimal), float(cutoff))
            if settings is not None and header != settings:
                raise ValueError(f"Inconsistent rainflow settings in {path}.")
            settings = header
            residuals.extend(float(line) for line in file if line.strip())

    bins = [df for df in frames if not df.empty]
    if residuals:
        counter = libbtls._Rainflow(*settings)
        counter.processData(residuals)
        counter.calcCycles(True)
        closure = counter.getRainflowOutput()
        if closure:
            bins.append(
                pd.DataFrame(closure.items(), columns=["Amplitude", "No. Cycles"])
            )
    if not bins:
        return frames[0].copy()
    merged = pd.concat(bins, ignore_index=True)
    # Collapse tiny differences between parsed and computed bin boundaries.
    decimal = settings[0]
    if decimal >= 0:
        merged["Amplitude"] = merged["Amplitude"].round(decimal)
    return merged.groupby("Amplitude", as_index=False)["No. Cycles"].sum()
