// VehicleGenerator.cpp: implementation of the CVehicleGenerator class.
//
//////////////////////////////////////////////////////////////////////

#include "VehicleGenerator.h"
#include <algorithm>
#include <stdexcept>


//////////////////////////////////////////////////////////////////////
// Construction/Destruction
//////////////////////////////////////////////////////////////////////

CVehicleGenerator::CVehicleGenerator(EVehicleModel vm, CVehicleModelData_sp pVMD)
	: m_VehModel(vm), m_pVehModelData(pVMD), m_pVehClassification(nullptr)
{
	if (m_pVehModelData != nullptr) // not all models have data
		m_pVehClassification = m_pVehModelData->getVehClassification();
	
	SetKernelGenerator();
}

CVehicleGenerator::~CVehicleGenerator()
{

}

void CVehicleGenerator::SetKernelGenerator()
{
	switch (m_pVehModelData->getKernelType())
	{
	case eKT_Triangle:
		m_pKernelGenerator = &CDistribution::GenerateTriangular;
		break;	
	default:
		m_pKernelGenerator = &CDistribution::GenerateNormal;
		break;
	}
}

void CVehicleGenerator::update(CFlowModelData_sp pFMD, size_t direction)
{
	m_CurDirection = direction;
	m_bModelHasCars = pFMD->getModelHasCars();
	m_vCarPercent = pFMD->getCarPercent();
}

void CVehicleGenerator::setGVMLimit(double limit, double adherenceProbability, double adherenceCoV,
	double uptime, double tolerance, double uncertainty, size_t minAxles, size_t maxAxles)
{
	m_GVMLimits.erase(std::remove_if(m_GVMLimits.begin(), m_GVMLimits.end(),
		[=](const GVMLimit& l) { return l.minAxles <= maxAxles && minAxles <= l.maxAxles; }),
		m_GVMLimits.end());
	m_GVMLimits.push_back({minAxles, maxAxles, CEnforcement(limit,
		CAdherence(adherenceProbability, adherenceCoV), CDetection(uptime, tolerance, uncertainty))});
}

CVehicle_sp CVehicleGenerator::Generate(size_t iHour)
{
	// Must generate a new CVehicle because once off the bridge
	// the object is deleted
	CVehicle_sp pVeh = std::make_shared<CVehicle>(); //new CVehicle;
	m_CurHour = iHour;

	m_ResampleAxles.reset();
	m_RNG.setResampling(false);
	GenerateVehicle(pVeh);

	const size_t nAxles = pVeh->getNoAxles();
	const auto limit = std::find_if(m_GVMLimits.begin(), m_GVMLimits.end(),
		[nAxles](const GVMLimit& l) { return l.minAxles <= nAxles && nAxles <= l.maxAxles; });
	if (limit == m_GVMLimits.end())
		return pVeh;
	const CEnforcement& enforcement = limit->enforcement;

	m_RNG.setResampling(true);
	if (enforcement.acceptVehicle(*pVeh, m_RNG))
		return pVeh;

	// Keep this arrival's class. Garage entries can differ in both axle count and pattern.
	m_ResampleAxles = pVeh->getNoAxles();
	const Classification vehClass = pVeh->getClass();
	for (size_t i = 0; i < MAX_RESAMPLES; ++i)
	{
		pVeh = std::make_shared<CVehicle>();
		GenerateVehicle(pVeh);
		if (pVeh->getNoAxles() == *m_ResampleAxles && pVeh->getClass() == vehClass
			&& enforcement.acceptVehicle(*pVeh, m_RNG))
			return pVeh;
	}

	throw std::runtime_error("GVM limit: no acceptable " + std::to_string(*m_ResampleAxles)
		+ "-axle vehicle (" + vehClass.m_Desc + ") after " + std::to_string(MAX_RESAMPLES)
		+ " resamples. Check the limit and traffic composition.");
}

void CVehicleGenerator::GenerateVehicle(CVehicle_sp pVeh)
{
	// assign general properties, the same for all Vehicle Models
	double ecc = m_RNG.GenerateNormal(0.0, m_pVehModelData->getLaneEccStd());
	pVeh->setLaneEccentricity(ecc);
	pVeh->setTrans(0.0); // m 0 for generated vehicles
	pVeh->setHead(1001);
}

bool CVehicleGenerator::NextVehicleIsCar()
{
	if (!m_ResampleAxles)
		m_bCar = m_bModelHasCars && m_RNG.GenerateUniform() <= m_vCarPercent.at(m_CurHour);
	return m_bCar;
}

void CVehicleGenerator::GenerateCar(CVehicle_sp pVeh)
{
	pVeh->setNoAxles(2);
	pVeh->setGVW(20.0);
	pVeh->setAW(0,10.0);
	pVeh->setAW(1,10.0);
	pVeh->setLength(4.0);	// in m
	pVeh->setAS(0, 4.0);	// in m
	pVeh->setAS(1, 0.0);
}