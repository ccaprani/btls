#include "Enforcement.h"
#include "Distribution.h"
#include "Vehicle.h"
#include <cmath>
#include <limits>
#include <stdexcept>

CAdherence::CAdherence(double probability, double cov)
	: m_Probability(probability)
{
	if (!std::isfinite(probability) || probability < 0.0 || probability > 1.0)
		throw std::invalid_argument("The adherence probability must be between 0 and 1.");
	if (!std::isfinite(cov) || cov < 0.0)
		throw std::invalid_argument("The adherence CoV must be finite and nonnegative.");

	m_LogVariance = std::log1p(cov * cov);
	m_LogStdDev = std::sqrt(m_LogVariance);
}

bool CAdherence::accepts(double weight, double limit, CDistribution& rng) const
{
	if (m_Probability == 0.0 || (m_Probability < 1.0 && rng.GenerateUniform() >= m_Probability))
		return true;

	if (m_LogStdDev == 0.0)
		return weight <= limit;

	// The lognormal loading threshold has its mode at the posted limit.
	return weight <= limit * std::exp(rng.GenerateNormal(m_LogVariance, m_LogStdDev));
}

CDetection::CDetection(double uptime, double tolerance, double uncertainty)
	: m_Uptime(uptime), m_Tolerance(tolerance), m_Uncertainty(uncertainty)
{
	if (!std::isfinite(uptime) || uptime < 0.0 || uptime > 1.0)
		throw std::invalid_argument("Enforcement uptime must be between 0 and 1.");
	if (!std::isfinite(tolerance) || tolerance < 0.0)
		throw std::invalid_argument("Enforcement tolerance must be finite and nonnegative.");
	if (!std::isfinite(uncertainty) || uncertainty < 0.0)
		throw std::invalid_argument("Enforcement uncertainty must be finite and nonnegative.");
}

double CDetection::getPOD(double excess) const
{
	if (excess <= 0.0 || m_Uptime == 0.0)
		return 0.0;

	if (m_Uncertainty == 0.0)
		return excess > m_Tolerance ? m_Uptime : 0.0;

	const double z = (excess - m_Tolerance) / m_Uncertainty;
	return m_Uptime * 0.5 * std::erfc(-z / std::sqrt(2.0));
}

CEnforcement::CEnforcement(double limit, const CAdherence& adherence, const CDetection& detection)
	: m_Limit(limit), m_Adherence(adherence), m_Detection(detection)
{
	if (!std::isfinite(limit) || limit <= 0.0)
		throw std::invalid_argument("The GVM limit must be finite and positive.");
}

bool CEnforcement::acceptVehicle(CVehicle& vehicle, CDistribution& rng) const
{
	const double gvw = vehicle.getGVW();
	if (!std::isfinite(gvw) || gvw <= 0.0)
		throw std::runtime_error("A GVM check requires a finite, positive vehicle weight.");

	// Allow for rounding when the vehicle weight is the sum of its axle weights.
	const double roundoff = vehicle.getNoAxles() * std::numeric_limits<double>::epsilon() * gvw;
	const double weight = gvw - roundoff;
	if (!m_Adherence.accepts(weight, m_Limit, rng))
		return false;

	const double pod = m_Detection.getPOD(weight - m_Limit);
	return pod == 0.0 || rng.GenerateUniform() >= pod;
}
