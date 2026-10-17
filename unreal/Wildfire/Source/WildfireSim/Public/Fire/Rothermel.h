// Rothermel (1972) surface fire spread model, with Albini (1976) coefficients, written from the paper.
//
// Why coefficients instead of a full lookup table: the expensive part of Rothermel (reaction intensity,
// heat sink, packing ratio...) depends only on the fuel model, the moisture class and the fuel load.
// We compute it once per (fuel, moisture, load) and keep the few numbers needed to add wind and slope:
//
//     R = R0 * (1 + phi_wind + phi_slope)                      [ft/min]
//     phi_wind  = C * U^B * (beta/beta_op)^-E                  U = midflame wind, ft/min
//     phi_slope = 5.275 * beta^-0.3 * tan(slope)^2
//
// Wind and slope are added as vectors (as BEHAVE does), which gives the head direction and an
// "effective wind speed". That sets the Anderson (1983) length-to-breadth ratio of the spread ellipse,
// and the ellipse gives the spread rate in any direction.

#pragma once

#include "CoreMinimal.h"
#include "WildfireConfig.h"

namespace Wildfire::Rothermel
{
	inline constexpr double FtPerM = 3.28084;
	inline constexpr double MPerFt = 0.3048;
	inline constexpr double FtMinPerMps = 196.850394; // 1 m/s in ft/min
	inline constexpr double FtMinPerMph = 88.0;       // 1 mi/h in ft/min
	inline constexpr double LbFt2PerTonAcre = 2000.0 / 43560.0;
	inline constexpr double ChainM = 20.1168;

	/** The numbers Rothermel needs to add wind and slope to one (fuel, moisture, load) combination. */
	struct FCoefficients
	{
		double R0FtMin = 0.0;          // no-wind, no-slope spread rate
		double WindC = 0.0;            // phi_wind = WindC * U^WindB * WindRatioE
		double WindB = 0.0;
		double WindRatioE = 0.0;       // (beta / beta_op)^-E
		double SlopeK = 0.0;           // phi_slope = SlopeK * tan^2
		double ReactionIntensity = 0.0; // I_R, BTU/ft^2/min (wind limit 0.9 I_R)
		bool bBurns = false;           // false when dead moisture is at or above extinction
	};

	/** Head of the fire in one cell: how fast, which way, and how elongated. */
	struct FHeadSpread
	{
		float HeadRosMPerMin = 0.f;
		float HeadBearingDeg = 0.f;   // compass bearing the head moves toward (0 = north, 90 = east)
		float Eccentricity = 0.f;     // of the spread ellipse, 0 = circle
		float EffectiveWindMph = 0.f;
	};

	/** Rothermel's fuel-bed computation for one fuel model under one moisture class and load multiplier. */
	WILDFIRESIM_API FCoefficients ComputeCoefficients(
		const FFuelModelParams& Fuel, const FMoistureClass& Moisture, float LoadMultiplier, const FFireConfig& Config);

	/**
	 * Head spread with wind and slope.
	 * @param MidflameWindMps   wind at midflame height, m/s
	 * @param WindToBearingDeg  bearing the wind blows TOWARD
	 * @param TanSlope          tangent of the terrain slope (clamped by Config.MaxTanSlope by the caller)
	 * @param UpslopeBearingDeg bearing of steepest ascent
	 */
	WILDFIRESIM_API FHeadSpread HeadSpread(const FCoefficients& C, double MidflameWindMps, double WindToBearingDeg,
		double TanSlope, double UpslopeBearingDeg, double MaxLengthToBreadth);

	/** Spread rate of an elliptical fire in a direction, from its head rate and eccentricity. */
	inline float RosInDirection(const FHeadSpread& Head, float BearingDeg)
	{
		const float Angle = FMath::DegreesToRadians(BearingDeg - Head.HeadBearingDeg);
		const float E = Head.Eccentricity;
		return Head.HeadRosMPerMin * (1.f - E) / (1.f - E * FMath::Cos(Angle));
	}

	/** Anderson (1983) length-to-breadth ratio from the effective midflame wind speed (mi/h). */
	WILDFIRESIM_API double LengthToBreadth(double EffectiveWindMph, double MaxRatio);
}

/**
 * All Rothermel coefficients of an episode's configuration: [fuel model][moisture class][load multiplier].
 * Immutable once built, so many simulations (e.g. RL workers) can share one copy.
 */
class WILDFIRESIM_API FFireCoefficientTable
{
public:
	explicit FFireCoefficientTable(const FFireConfig& Config);

	const Wildfire::Rothermel::FCoefficients& Get(int32 Fuel, int32 Moisture, int32 Load) const
	{
		return Table[(Fuel * NumMoisture + Moisture) * NumLoads + Load];
	}

	int32 NumFuels = 0;
	int32 NumMoisture = 0;
	int32 NumLoads = 0;
	int32 UnitLoadIndex = 0; // index of the multiplier closest to 1.0

private:
	TArray<Wildfire::Rothermel::FCoefficients> Table;
};
