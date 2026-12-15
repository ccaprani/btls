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
