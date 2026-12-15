/**
 * @file TimeUnits.h
 * @brief Time conversions and default BTLS calendar.
 */

#pragma once

namespace TimeUnits
{
	constexpr int SECS_PER_MIN = 60;
	constexpr int MINS_PER_HOUR = 60;
	constexpr int HOURS_PER_DAY = 24;
	constexpr int SECS_PER_HOUR = SECS_PER_MIN * MINS_PER_HOUR;
	constexpr int SECS_PER_DAY = SECS_PER_HOUR * HOURS_PER_DAY;

	constexpr double HUNDREDTHS_PER_SEC = 100.0;
	constexpr double MSECS_PER_SEC = 1000.0;
	constexpr double KPH_PER_MPS = 3.6;

	// Default simulation calendar
	constexpr int DAYS_PER_MT = 25;
	constexpr int MTS_PER_YR = 10;
}
