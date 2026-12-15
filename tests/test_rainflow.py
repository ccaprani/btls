"""
Tests for the CRainflow counter: ASTM E1049-85 counts and flush cadence.
"""

import random
from pybtls.lib import libbtls


ASTM_SERIES = [-2.0, 1.0, -3.0, 5.0, -1.0, 3.0, -4.0, 4.0, -2.0]


def _count(series_parts, decimal=1, cutoff=0.0, final=True):
    counter = libbtls._Rainflow(decimal, cutoff)
    for part in series_parts[:-1]:
        counter.processData(part)
        counter.calcCycles(False)
    counter.processData(series_parts[-1])
    counter.calcCycles(final)
    return counter.getRainflowOutput()


def test_astm_e1049_reference_counts():
    # ASTM E1049-85 X3.1 example series: half cycles at ranges 3, 4, 8, 9,
    # 8, 6 and one full cycle at range 4. The implementation terminates the
    # series at zero load, which adds a trailing -2 -> 0 half cycle.
    out = _count([ASTM_SERIES])
    assert out == {
        2.0: 0.5,  # -2 -> 0 termination
        3.0: 0.5,
        4.0: 1.5,  # half (1 -> -3) + full (-1 -> 3)
        6.0: 0.5,
        8.0: 1.0,  # -3 -> 5 and -4 -> 4 halves
        9.0: 0.5,
    }


def test_output_independent_of_buffer_cadence():
    # Intermediate calcCycles(False) flushes must not change the
    # result - unclosed cycles are carried, not chopped.
    rng = random.Random(42)
    series = [rng.uniform(-100.0, 100.0) for _ in range(5000)]

    one_shot = _count([series])
    for n_parts in (2, 7, 50):
        size = len(series) // n_parts
        parts = [series[i * size : (i + 1) * size] for i in range(n_parts - 1)]
        parts.append(series[(n_parts - 1) * size :])
        assert _count(parts) == one_shot, f"cadence {n_parts} changed the output"


def test_cutoff_and_decimal_respected():
    # 1.6 is rounded up to 2; 0.8 is rounded up to 1, which the cutoff of 2 removes
    out = _count([[0.0, 1.6, 0.0, 0.8, 0.0]], decimal=0, cutoff=2.0)
    assert out == {2.0: 1.0}


def test_empty_and_flat_residuals():
    for series in ([], [0.0], [0.0, 0.0, 0.0]):
        assert _count([series]) == {}
    assert _count([[0.0], [0.0]]) == {}
    assert _count([[10.0]]) == {10.0: 0.5}  # return to zero at the end
