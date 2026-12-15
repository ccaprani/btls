/**
 * @file Enforcement.h
 * @brief Operator adherence and detection of overloaded vehicles.
 */

#pragma once

class CDistribution;
class CVehicle;

/** @brief Operator response to a posted gross mass limit. */
class CAdherence
{
public:
	/**
	 * @param[in] probability Probability of applying a loading threshold on each draw.
	 * @param[in] cov Coefficient of variation of the lognormal threshold.
	 */
	CAdherence(double probability, double cov);

	/**
	 * @brief Return whether the operator will dispatch this vehicle.
	 *
	 * Each candidate either bypasses the check or receives a fresh lognormal
	 * threshold with mode at the posted limit. Both weights are in kN.
	 */
	bool accepts(double weight, double limit, CDistribution& rng) const;

private:
	double m_Probability;
	double m_LogVariance;
	double m_LogStdDev;
};

/** @brief Detection of residual overloads during enforcement uptime. */
class CDetection
{
public:
	/**
	 * @param[in] uptime Fraction of time enforcement is active.
	 * @param[in] tolerance Nominal excess weight at the centre of the detection curve (kN).
	 * @param[in] uncertainty Standard deviation of the normal enforcement error (kN).
	 */
	CDetection(double uptime, double tolerance, double uncertainty);

	/**
	 * @brief Probability of detection for an excess weight in kN.
	 *
	 * Only positive excesses face detection. Uptime scales the normal CDF.
	 * With zero uncertainty, detection requires excess strictly above tolerance.
	 */
	double getPOD(double excess) const;

private:
	double m_Uptime;
	double m_Tolerance;
	double m_Uncertainty;
};

/** @brief Apply operator adherence, then detection, to a generated vehicle. */
class CEnforcement
{
public:
	/// @brief Combine the operator and detection models for one posted limit in kN.
	CEnforcement(double limit, const CAdherence& adherence, const CDetection& detection);

	/// @brief Does the candidate proceed to the bridge?
	bool acceptVehicle(CVehicle& vehicle, CDistribution& rng) const;

private:
	double m_Limit;  ///< Posted GVM limit expressed as a weight in kN.
	CAdherence m_Adherence;
	CDetection m_Detection;
};
