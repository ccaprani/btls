#include "OutputManagerBase.h"
#include <stdexcept>


COutputManagerBase::COutputManagerBase(std::string filestem) : m_FileStem(filestem)
{
}


COutputManagerBase::~COutputManagerBase(void)
{
}

void COutputManagerBase::Finish()
{
	CheckBuffer(true);
	if(m_OutFile.is_open())
	{
		m_OutFile.close();
		if(!m_OutFile)
			throw std::runtime_error("Could not write " + m_CoincidentFile);
	}
}

void COutputManagerBase::OpenCLEFile()
{
	m_CoincidentFile = m_FileStem + "_CLE_" + to_string(m_BridgeLength) + ".txt";
	m_OutFile.open(m_CoincidentFile.c_str(), std::ios::out);
	if(!m_OutFile)
		throw std::runtime_error("Could not open " + m_CoincidentFile);

	m_OutFile << "Index\tMax Effect\tTime\tMax Value";
	for(size_t k = 0; k < m_NoLoadEffects; k++)
		m_OutFile << "\tEffect " << k+1;
	m_OutFile << '\n' << std::fixed << std::setprecision(3);
}

void COutputManagerBase::WriteCLEs(CEvent& Ev, size_t i)
{
	const std::vector<double>& vCLEs = Ev.getCLEs(i);
	m_OutFile << Ev.getID() << '\t' << i+1;
	if(vCLEs.empty())
	{
		m_OutFile << "\tnan\tnan";
		for(size_t j = 0; j < m_NoLoadEffects; j++)
			m_OutFile << "\tnan";
	}
	else
	{
		CEffect& eff = Ev.getMaxEffect(i);
		m_OutFile << '\t' << eff.getTime() << '\t' << eff.getValue();
		for(double value : vCLEs)
			m_OutFile << '\t' << value;
	}
	m_OutFile << '\n';
}

void COutputManagerBase::OpenSummaryFiles()
{
	for (size_t i = 0; i < m_NoLoadEffects; i++)
	{
		std::string file;
		file = m_FileStem + "_S_" + to_string(m_BridgeLength) + "_Eff_" + to_string(i+1) + ".txt";
		std::ofstream outFile( file.c_str(), std::ios::out ); outFile.close();
		m_vSummaryFiles.push_back(file);
	}
}

void COutputManagerBase::OpenVehicleFile(size_t i)
{
	std::string thefile;
	thefile = m_FileStem + "_V_" + to_string(m_BridgeLength) + "_" + to_string(i) + ".txt";
	// this clears anything already in the file if it exists.
	std::ofstream outFile( thefile.c_str(), std::ios::out ); outFile.close();
	// save the filename for later use.
	m_vOutFiles.push_back(thefile);
}

void COutputManagerBase::WriteBuffer()
{
	if(WRITE_SUMMARY)
		WriteSummaryFiles();
	
	if(WRITE_VEHICLES)
		WriteVehicleFiles();
}