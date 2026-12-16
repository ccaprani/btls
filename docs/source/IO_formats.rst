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

SiWIM detailed CSV input
------------------------

Use ``loader.add_traffic(path, traffic_format=5)`` for replay or
``pybtls.garage.read_garage_file(path, garage_format=5)`` for vehicle
sampling. The standalone input file type is also 5. SiWIM is input only.

The reader uses the header names, so column order does not matter.

* ``wim.ts`` is a timestamp in ``YYYY-MM-DD-hh-mm-ss-fff`` format
  with three digits for milliseconds.
* ``wim.lane`` is a one-based local lane. All lanes are treated as
  direction 1. Split opposite directions before importing a file.
* ``wim.v`` is speed in m/s, ``wim.gvw`` is gross weight in kN and
  ``wim.whlbse`` is wheelbase in metres.
* For ``wim.naxles`` equal to N, provide N weights in kN starting at
  ``wim.acws.w.0`` and N - 1 spacings in metres starting at
  ``wim.ads.d.0``. Unused axle columns can be empty. The axle group
  pattern ``wim.axgrps`` is optional.

The nominal transverse position is 1.8 m and the axle track width is
1.98 m. These values are assumptions, not measurements from the file.

Replay requires chronological records from 2010 onwards with dates
representable in the BTLS calendar (by default 25 days per month and
10 months per year). The reader rejects out-of-range dates to prevent
overlapping times. Garage sampling and ``read_traffic`` accept valid civil
dates outside that range. Do not use the resulting BTLS times to calculate
elapsed civil time across those dates or across the 2010 origin.

Coincident block maxima
-----------------------

Use ``OutputConfig.set_BM_output(write_coincident=True)`` to write
``BM_CLE_<span>.txt``. For each block and load effect, the row gives the same
block maximum and time as the mixed block-maximum file, followed by the values
of all load effects at that instant. BTLS selects the largest absolute value
and retains its sign. If two values have equal magnitude, BTLS keeps the later
observation. The event start time determines the block, so the time of the
maximum can fall after the block boundary.

The tab-separated header is ``Index``, ``Max Effect``, ``Time``,
``Max Value``, then ``Effect 1`` through ``Effect n`` in the order added to
the bridge. ``Index`` is the block number. ``Max Effect`` is the number of
the effect whose maximum is reported. Time is in seconds. Time and load
effects are printed to three decimal places. Closely spaced observations
can therefore have the same printed time. A block with no event of its own
has ``nan`` in the time and all value columns because there is no instant
to report.

Read the file with ``output_manager.read_data("BM_coincident")``.
See :doc:`notebooks/BM_coincident` for an example with two girders.

Coincident peaks over threshold
-------------------------------

Use ``OutputConfig.set_POT_output(write_coincident=True)`` to write
``PT_CLE_<span>.txt``. Set the threshold for each load effect with
``Bridge.add_load_effect(..., threshold=...)``. This output works
independently of the block maxima, POT summary, vehicle and counter files.

BTLS selects the largest magnitude of each load effect in an event,
retaining its sign and the later observation on a tie. A peak qualifies
when its signed value is strictly greater than its own threshold.
For each qualifying peak, BTLS records all load effects at that instant,
including those below their thresholds.

The columns are ``Index``, ``Max Effect``, ``Time``, ``Max Value``,
then ``Effect 1`` through ``Effect n``. ``Index`` is the event number in the
original simulation, so it can repeat for different effects and skip
events with no exceedance. ``Max Effect`` counts from 1 in bridge order.
Time (seconds) and load effects are printed to three decimal places.
If no peak qualifies, the file contains only the header.

Read the file with ``output_manager.read_data("POT_coincident")``.
The separate ``PT_C_<span>.txt`` file contains exceedance counts.
See :doc:`notebooks/BM_coincident` for a moment and shear example.
