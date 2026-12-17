"""Read a generated simulation's independent chunks on one timeline."""

from itertools import accumulate
from pathlib import Path

import pandas as pd

from ._merge import merge_cumulative_stats, merge_rainflow, merge_rows
from .output_manager import _OutputManager


class _ChunkedOutputManager:
    """Read-time view of the output managers in simulation order."""

    def __init__(
        self,
        chunk_managers: list[_OutputManager],
        chunk_days: list[int],
        sim_tag: str,
        master_seed: int = None,
    ):
        if not chunk_managers or len(chunk_managers) != len(chunk_days):
            raise ValueError("Expected a duration for each simulation chunk.")
        self._chunks = chunk_managers
        self._chunk_days = list(chunk_days)
        self._day_offsets = list(accumulate(chunk_days, initial=0))[:-1]
        self._tag = sim_tag
        self._master_seed = master_seed

    @property
    def tag(self) -> str:
        return self._tag

    @property
    def master_seed(self) -> int | None:
        return self._master_seed

    @property
    def no_chunk(self) -> int:
        return len(self._chunks)

    @property
    def chunks(self) -> list[_OutputManager]:
        return self._chunks

    def relocate(self, output_root: Path) -> None:
        """Move all file references to a new output root."""
        for chunk in self._chunks:
            chunk.relocate(output_root)

    def get_summary(self, with_path: bool = False) -> list | dict:
        """List available outputs, optionally with all their file paths."""
        summary = {}
        for chunk in self._chunks:
            for key, paths in chunk.get_summary(with_path=True).items():
                if paths:
                    summary.setdefault(key, []).extend(paths)
        return summary if with_path else list(summary)

    def read_chunk_data(self, key: str) -> list[dict[str, pd.DataFrame]]:
        """Return unmodified local tables, or an empty dict for an absent output."""
        tables = [
            chunk.read_data(key) if key in chunk.get_summary() else {}
            for chunk in self._chunks
        ]
        if not any(tables):
            raise ValueError(f"Output {key} is invalid.")
        return tables

    def _index_offsets(self, key):
        # Use the configured duration even if a later block is empty or an
        # entire BM vehicle file is absent from one chunk.
        out = self._chunks[0]._output_config._Output
        if key.startswith("BM_"):
            unit = out.BlockMax.BLOCK_SIZE_DAYS * 86400 + out.BlockMax.BLOCK_SIZE_SECS
        elif key == "POT_counter":
            unit = out.POT.POT_COUNT_SIZE_DAYS * 86400 + out.POT.POT_COUNT_SIZE_SECS
        elif key == "E_interval_statistics":
            unit = out.Stats.WRITE_SS_INTERVAL_SIZE
        elif key == "POT_coincident":
            # Several effects may share an event, and some events have no
            # exceedance. Advance by all events, even for a header-only file.
            counts = [chunk._event_count for chunk in self._chunks]
            return list(accumulate(counts, initial=0))[:-1]
        else:
            return [0] * self.no_chunk
        return [days * 86400 // unit for days in self._day_offsets]

    def read_data(self, key: str) -> dict[str, pd.DataFrame]:
        """Read all files for this output and merge each file stem in order."""
        tables = self.read_chunk_data(key)
        offsets = self._index_offsets(key)
        merged = {}
        for stem in sorted(set().union(*tables)):
            if key == "E_cumulative_statistics":
                merged[stem] = merge_cumulative_stats([t[stem] for t in tables])
            elif key == "fatigue_rainflow":
                name = stem.replace("FR_", "FRR_", 1) + ".txt"
                paths = [c._output_root / c.tag / name for c in self._chunks]
                merged[stem] = merge_rainflow([t[stem] for t in tables], paths)
            else:
                frames = [t.get(stem) for t in tables]
                merged[stem] = merge_rows(key, frames, self._day_offsets, offsets)
        return merged
