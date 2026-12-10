**********
IO Formats
**********

This section gives the commonly used input and output format information for *PyBTLS*. 
Note that the information is also included in the docstrings of relevant classes and functions or the BTLS manual. 

Reading earlier results
-----------------------

Use ``No. Vehicles`` in place of ``No. Trucks`` for time histories, all events,
fatigue events, block maximum vehicle files and POT vehicle and summary
files. This count includes cars. For block maximum and POT vehicle files,
use ``Vehicles`` in place of ``Trucks`` to access the list of vehicles.
The time history reader accepts both the old ``NO. TRUCKS`` header and the
new ``NO. VEHICLES`` header. Traffic and event statistics still report truck
counts separately.

The interval and cumulative event statistics readers now include ``Min`` and
``Max``. Re-read the original files if you used the earlier readers, which
assigned the wrong headings to the columns from the minimum onwards.
In traffic DataFrames, ``Day`` and ``Year`` now follow the BTLS calendar.
The MON year 2010 corresponds to BTLS year zero.

Built-in influence line map
---------------------------
.. figure:: images/BuiltInILs.png
   :alt: PyBTLS built-in influence lines
   :align: center
   :figwidth: 90%

Traffic file format
-------------------
.. figure:: images/WIMFormat.png
   :alt: WIM database format
   :align: center
   :figwidth: 90%

Coincident block maxima
-----------------------

Use ``OutputConfig.set_BM_output(write_coincident=True)`` to write
``BM_C_<span>.txt``. For each block and load effect, the row gives the same
block maximum and time as the mixed block-maximum file, followed by the values
of all load effects at that instant. BTLS selects the largest absolute value
and retains its sign. If two values have equal magnitude, BTLS keeps the later
observation. The event start time determines the block, so the time of the
maximum can fall after the block boundary.

The tab-separated header is ``Block Index``, ``Max Effect``, ``Time``,
``Max Value``, then ``Effect 1`` through ``Effect n`` in the order added to
the bridge. ``Max Effect`` is the number of the effect whose maximum is
reported. Time is in seconds. Time and load effects are printed to three
decimal places. Closely spaced observations can therefore have the same
printed time. A block with no event of its own has ``nan`` in the time and
all value columns because there is no instant to report.

Read the file with ``output_manager.read_data("BM_coincident")``.
See :doc:`notebooks/BM_coincident` for an example with two girders.
