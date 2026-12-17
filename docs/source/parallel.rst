Parallelisation Guide
=====================

``Simulation.run(no_core=4)`` can run up to four CPU tasks at once.
Each queued simulation is normally one task. To share one long generated
run among several workers, pass ``no_chunk`` to ``add_sim``. The number of
chunks determines the experiment. The worker count controls scheduling.

One simulation in four chunks
-----------------------------

Given a configured bridge and a traffic generator with all lanes starting
at time zero, this example runs four independent 25-day periods.

.. code-block:: python

   import pybtls as pb

   def run_study(bridge, traffic):
       config = pb.OutputConfig()
       config.set_BM_output(write_summary=True, write_coincident=True)
       sim = pb.Simulation("results")
       sim.add_sim(bridge=bridge, traffic=traffic, no_day=100, no_chunk=4,
                   output_config=config, tag="study", seed=42)
       sim.run(no_core=4)
       result = sim.get_output()["study"]
       maxima = result.read_data("BM_summary")
       local_maxima = result.read_chunk_data("BM_summary")
       return maxima, local_maxima

Call ``run_study`` under an ``if __name__ == "__main__":`` guard in a
Python script so spawned processes can import it safely. Use a fresh
output directory or a distinct tag for each run.

When to use independent chunks
-------------------------------

Use this option for generated traffic only. Choose a positive whole
number of days divisible by the chunk count. The length of each chunk
must also be a whole number of the requested block maximum periods,
peaks-over-threshold counter periods and statistics intervals.

Each chunk starts with an empty bridge and independent traffic. Arrivals
at the cutoff count in traffic totals. Bridge calculations stop at the
cutoff, so a vehicle arriving exactly then has no time to cross. A
vehicle already on the bridge can have its peak or event truncated.
There is no warm-up period or transfer of traffic, vehicles or events
to the next chunk. Use a continuous run (omit ``no_chunk`` or pass 1)
when a crossing, queue or event must continue across a boundary.

For a fixed configuration, master seed and chunk count, changing
``no_core`` leaves the random streams unchanged. A different chunk count
changes the streams and the boundaries. To reproduce an unseeded chunked
run, record ``result.master_seed``. Compare timings using the same chunk
count and include startup and output reading costs. Small jobs may run
faster on one core.

Reading results
---------------

Each chunk writes its own files under ``results/study/chunk_000``,
``chunk_001`` and so on. Keep these directories together.
``read_chunk_data(key)`` returns one dictionary per chunk with local
timestamps and indices. ``read_data(key)`` merges the tables on demand
in chronological order. It offsets times and indices, including those
for coincident effects, without filling missing observations. Cumulative
event statistics are reconstructed from rounded text summaries, so
allow for rounding error.

Rainflow cycle counting requires the remaining turning points from
each chunk. Keep the ``FRR_*.txt`` files with the corresponding histograms.
The reader closes the combined residual sequence once. This calculation
cannot restore a crossing that was truncated at a boundary.
