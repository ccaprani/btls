#include "LaneFileTraffic.h"
#include "ConfigData.h"
#include <utility>


CLaneFileTraffic::CLaneFileTraffic(void)
{
	// Until a first arrival is set, the lane is as empty as an exhausted one.
	m_NextArrivalTime = CConfigDataCore::Time_Config::LONG_TIME;
}


CLaneFileTraffic::~CLaneFileTraffic(void)
{
}


CVehicle_sp CLaneFileTraffic::GetNextVehicle()
{
	if(GetNoVehicles() == 0)
		return nullptr;

	// Release this slot without shifting every remaining vehicle.
	CVehicle_sp pVeh = std::move(m_vVehicles[m_NextIndex++]);
	m_pNextVeh = GetNoVehicles() ? m_vVehicles[m_NextIndex] : nullptr;
	m_NextArrivalTime = m_pNextVeh ? m_pNextVeh->getTime() : CConfigDataCore::Time_Config::LONG_TIME;
	return pVeh;
}

void CLaneFileTraffic::setLaneData(int dirn, int laneNo)
{
	m_Direction = dirn;
	m_LaneIndex = laneNo;
}

void CLaneFileTraffic::addVehicle(CVehicle_sp pVeh)
{
	m_vVehicles.push_back(pVeh);
}

void CLaneFileTraffic::setFirstArrivalTime()
{
	if(GetNoVehicles() > 0)
		m_NextArrivalTime = m_vVehicles[m_NextIndex]->getTime();
}