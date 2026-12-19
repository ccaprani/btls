// ConfigData.cpp: implementation of the CConfigDataCore class.
//
//////////////////////////////////////////////////////////////////////

#include <stdexcept>
#include "ConfigData.h"

// Unsigned settings in BTLSin must not be negative
static size_t toUnsigned(double val, const std::string& str)
{
	if (val < 0)
		throw std::runtime_error("BTLSin value must not be negative: " + str);
	return static_cast<size_t>(val);
}

//////////////////////////////////////////////////////////////////////
// Construction/Destruction
//////////////////////////////////////////////////////////////////////

CConfigDataCore::CConfigDataCore(): m_CommentString("//")
{

}

CConfigDataCore::CConfigDataCore(const CConfigDataCore& other) 
{
	this->Mode = other.Mode;
	this->Road = other.Road;
	this->Gen = other.Gen;
	this->Read = other.Read;
	this->Traffic = other.Traffic;
	this->Sim = other.Sim;
	this->Output = other.Output;
	this->m_CommentString = other.m_CommentString;
}


bool CConfigDataCore::ReadData(std::string inFile)
{
	if( m_CSV.OpenFile(inFile, ",") )
	{
		ExtractData();
		return true;
	}
	return false;
}

void CConfigDataCore::ExtractData()
{
	std::string str;
	str = GetNextDataLine();	Mode.PROGRAM_MODE				= toUnsigned(m_CSV.stringToInt(	str), str);

	str = GetNextDataLine();	Gen.NO_DAYS						= toUnsigned(m_CSV.stringToInt(	str), str);
	str = GetNextDataLine();	Gen.TRAFFIC_FOLDER				= str;
	str = GetNextDataLine();	Gen.TRUCK_TRACK_WIDTH			= m_CSV.stringToDouble( str);
	str = GetNextDataLine();	Gen.LANE_ECCENTRICITY_STD		= m_CSV.stringToDouble( str);
	str = GetNextDataLine();	Gen.KERNEL_TYPE					= m_CSV.stringToInt(str);
	str = GetNextDataLine();	Traffic.VEHICLE_MODEL			= m_CSV.stringToInt(	str);
	str = GetNextDataLine();	Traffic.HEADWAY_MODEL			= m_CSV.stringToInt(	str);
	str = GetNextDataLine();	Traffic.CLASSIFICATION			= m_CSV.stringToInt(str);
	
	str = GetNextDataLine();	Road.LANES_FILE					= str;
	str = GetNextDataLine();	Traffic.CONGESTED_SPACING		= m_CSV.stringToDouble( str);
	str = GetNextDataLine();	Traffic.CONGESTED_SPEED			= m_CSV.stringToDouble( str);
	str = GetNextDataLine();	Traffic.CONGESTED_GAP_COEF_VAR	= m_CSV.stringToDouble( str);
	str = GetNextDataLine();	Traffic.CONSTANT_SPEED 			= m_CSV.stringToDouble(str);
	str = GetNextDataLine();    Traffic.CONSTANT_GAP 			= m_CSV.stringToDouble(str);

	str = GetNextDataLine();	Read.GARAGE_FILE				= str;
	str = GetNextDataLine();	Read.KERNEL_FILE				= str;
	str = GetNextDataLine();	Read.NOMINAL_FILE				= str;
	str = GetNextDataLine();	Read.TRAFFIC_FILE				= str;	
	str = GetNextDataLine();	Read.FILE_FORMAT				= toUnsigned(m_CSV.stringToInt(	str), str);
	str = GetNextDataLine();	Read.USE_CONSTANT_SPEED			= m_CSV.stringToBool(	str);
	str = GetNextDataLine();	Read.USE_AVE_SPEED				= m_CSV.stringToBool(	str);
	str = GetNextDataLine();	Read.CONST_SPEED				= m_CSV.stringToDouble( str);

	str = GetNextDataLine();	Sim.BRIDGE_FILE					= str;
	str = GetNextDataLine();	Sim.INFLINE_FILE				= str;
	str = GetNextDataLine();	Sim.INFSURF_FILE				= str;
	str = GetNextDataLine();	Sim.CALC_TIME_STEP				= m_CSV.stringToDouble( str);
	str = GetNextDataLine();	Sim.MIN_GVW						= toUnsigned(m_CSV.stringToInt(	str), str);
	
	str = GetNextDataLine();	Output.WRITE_TIME_HISTORY		= m_CSV.stringToBool(	str);
	str = GetNextDataLine();	Output.WRITE_EACH_EVENT			= m_CSV.stringToBool(	str);	
	str = GetNextDataLine();	Output.WRITE_EVENT_BUFFER_SIZE	= toUnsigned(m_CSV.stringToInt(	str), str);
	str = GetNextDataLine();	Output.WRITE_FATIGUE_EVENT		= m_CSV.stringToBool(	str);
	
	str = GetNextDataLine();	Output.Fatigue.DO_FATIGUE_RAINFLOW			= m_CSV.stringToBool(	str);
	str = GetNextDataLine();	Output.Fatigue.RAINFLOW_DECIMAL				= m_CSV.stringToInt(	str);
	str = GetNextDataLine();	Output.Fatigue.RAINFLOW_CUTOFF				= m_CSV.stringToDouble(	str);
	str = GetNextDataLine();	Output.Fatigue.WRITE_FATIGUE_BUFFER_SIZE	= toUnsigned(m_CSV.stringToDouble(	str), str);
	
	str = GetNextDataLine();	Output.VehicleFile.WRITE_VEHICLE_FILE		= m_CSV.stringToBool(	str);
	str = GetNextDataLine();	Output.VehicleFile.FILE_FORMAT				= toUnsigned(m_CSV.stringToInt(	str), str);
	str = GetNextDataLine();	Output.VehicleFile.VEHICLE_FILENAME			= str;
	str = GetNextDataLine();	Output.VehicleFile.WRITE_VEHICLE_BUFFER_SIZE= toUnsigned(m_CSV.stringToInt(	str), str);
	str = GetNextDataLine();	Output.VehicleFile.WRITE_FLOW_STATS			= m_CSV.stringToBool(	str);

	str = GetNextDataLine();	Output.BlockMax.WRITE_BM			= m_CSV.stringToBool(	str);
	str = GetNextDataLine();	Output.BlockMax.BLOCK_SIZE_DAYS		= toUnsigned(m_CSV.stringToInt(	str), str);
	str = GetNextDataLine();	Output.BlockMax.BLOCK_SIZE_SECS		= toUnsigned(m_CSV.stringToInt(	str), str);	
	str = GetNextDataLine();	Output.BlockMax.WRITE_BM_VEHICLES	= m_CSV.stringToBool(	str);
	str = GetNextDataLine();	Output.BlockMax.WRITE_BM_SUMMARY	= m_CSV.stringToBool(	str);
	str = GetNextDataLine();	Output.BlockMax.WRITE_BM_MIXED		= m_CSV.stringToBool(	str);
	str = GetNextDataLine();	Output.BlockMax.WRITE_BM_BUFFER_SIZE= toUnsigned(m_CSV.stringToInt(	str), str);
	
	str = GetNextDataLine();	Output.POT.WRITE_POT				= m_CSV.stringToBool(	str);
	str = GetNextDataLine();	Output.POT.WRITE_POT_VEHICLES		= m_CSV.stringToBool(	str);
	str = GetNextDataLine();	Output.POT.WRITE_POT_SUMMARY		= m_CSV.stringToBool(	str);
	str = GetNextDataLine();	Output.POT.WRITE_POT_COUNTER		= m_CSV.stringToBool(	str);
	str = GetNextDataLine();	Output.POT.POT_COUNT_SIZE_DAYS		= toUnsigned(m_CSV.stringToInt(	str), str);
	str = GetNextDataLine();	Output.POT.POT_COUNT_SIZE_SECS		= toUnsigned(m_CSV.stringToInt(	str), str);
	str = GetNextDataLine();	Output.POT.WRITE_POT_BUFFER_SIZE	= toUnsigned(m_CSV.stringToInt(	str), str);

	str = GetNextDataLine();	Output.Stats.WRITE_STATS			= m_CSV.stringToBool(	str);
	str = GetNextDataLine();	Output.Stats.WRITE_SS_CUMULATIVE	= m_CSV.stringToBool(	str);
	str = GetNextDataLine();	Output.Stats.WRITE_SS_INTERVALS		= m_CSV.stringToBool(	str);
	str = GetNextDataLine();	Output.Stats.WRITE_SS_INTERVAL_SIZE	= toUnsigned(m_CSV.stringToInt(	str), str);
	str = GetNextDataLine();	Output.Stats.WRITE_SS_BUFFER_SIZE	= toUnsigned(m_CSV.stringToInt(	str), str);

	m_CSV.CloseFile();

	doDerivedConstants();
}

std::string CConfigDataCore::GetNextDataLine()
{
	std::string line;
	m_CSV.getline(line);
	while(line.substr(0,2) == m_CommentString)
		m_CSV.getline(line);

	return line;
}
/*
vector<double> CConfigDataCore::GetVectorFromNextLine()
{
	vector<double> vData;
	std::string line;
	m_CSV.getline(line);
	while(line.substr(0,2) == m_CommentString)
		m_CSV.getline(line);

	size_t nData = m_CSV.getnfield();	// minus 1 if comma to be at the end is counted
	for (size_t j = 0; j < nData; j++)
	{
		std::string str = m_CSV.getfield(j);
		double val = m_CSV.stringToDouble(str);
		vData.push_back(val);
	}

	return vData;
}
*/

void CConfigDataCore::doDerivedConstants()
{
	switch(Mode.PROGRAM_MODE)
	{
	case 1:
		Gen.GEN_TRAFFIC = true;
		Read.READ_FILE = false;
		Sim.CALC_LOAD_EFFECTS = true;
		break;
	case 2:
		Gen.GEN_TRAFFIC = true;
		Sim.CALC_LOAD_EFFECTS = false;
		Read.READ_FILE = false;
		break;
	case 3:
		Gen.GEN_TRAFFIC = false;
		Sim.CALC_LOAD_EFFECTS = true;
		Read.READ_FILE = true;
		break;
	}

	if(Mode.PROGRAM_MODE == 2)
		Output.VehicleFile.WRITE_VEHICLE_FILE = true;	// regardless of user input

	Traffic.CONGESTED_SPEED = Traffic.CONGESTED_SPEED/3.6;	// km/h to m/s
	Traffic.CONGESTED_GAP = Traffic.CONGESTED_SPACING/Traffic.CONGESTED_SPEED;
}
/*
std::string CConfigDataCore::returnInt(int i) 
{
	std::string a;
	switch(i)
	{
	case 1: { a = 'a'; break;};
	case 2: { a = 'b'; break;};
	case 3: { a = 'c'; break;};
	case 4: { a = 'd'; break;};
	case 5: { a = 'e'; break;};
	case 6: { a = 'f'; break;};
	case 7: { a = 'g'; break;};
	case 8: { a = 'h'; break;};
	case 9: { a = 'i'; break;};
	case 10: { a = 'j'; break;};
	case 11: { a = 'k'; break;};
	case 12: { a = 'l'; break;};
	case 13: { a = 'm'; break;};
	}
	return a;
}
*/

void CConfigDataCore::setRoad(size_t noLanes, size_t noDirs, size_t noLanesDir1, size_t noLanesDir2) 
{
	Road.NO_LANES = noLanes;
	Road.NO_DIRS = noDirs;
	Road.NO_LANES_DIR1 = noLanesDir1;
	Road.NO_LANES_DIR2 = noLanesDir2;
}

