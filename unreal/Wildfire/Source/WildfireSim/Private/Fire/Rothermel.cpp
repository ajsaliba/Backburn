#include "Fire/Rothermel.h"

namespace Wildfire::Rothermel
{
	namespace
	{
		/** Moisture damping coefficient, eta_M (Rothermel 1972, eq. 29). */
		double MoistureDamping(double Moisture, double Extinction)
		{
			if (Extinction <= 0.0)
			{
				return 0.0;
			}
			const double Rm = FMath::Min(1.0, Moisture / Extinction);
			return FMath::Max(0.0, 1.0 - 2.59 * Rm + 5.11 * Rm * Rm - 3.52 * Rm * Rm * Rm);
		}

		/** One fuel particle class: surface-area-to-volume ratio (1/ft), oven-dry load (lb/ft^2), moisture (fraction). */
		struct FParticle
		{
			double Sav = 0.0;
			double Load = 0.0;
			double Moisture = 0.0;
		};
	}

	FCoefficients ComputeCoefficients(
		const FFuelModelParams& Fuel, const FMoistureClass& Moisture, float LoadMultiplier, const FFireConfig& Config)
	{
		FCoefficients Out;
		const double Scale = LbFt2PerTonAcre * LoadMultiplier;
		const FParticle Dead[3] = {
			{Fuel.Sav1h, Fuel.Load1h * Scale, Moisture.Dead1hPct / 100.0},
			{Config.Sav10h, Fuel.Load10h * Scale, Moisture.Dead10hPct / 100.0},
			{Config.Sav100h, Fuel.Load100h * Scale, Moisture.Dead100hPct / 100.0},
		};
		const FParticle Live = {Fuel.SavLive, Fuel.LoadLive * Scale, Moisture.LivePct / 100.0};
		const double Rho = Config.ParticleDensityLbFt3;

		// Surface area of each class per unit ground area, then the weights f_ij (by surface area).
		double AreaDeadJ[3];
		double AreaDead = 0.0;
		for (int32 J = 0; J < 3; ++J)
		{
			AreaDeadJ[J] = Dead[J].Sav * Dead[J].Load / Rho;
			AreaDead += AreaDeadJ[J];
		}
		const double AreaLive = Live.Sav * Live.Load / Rho;
		const double AreaTotal = AreaDead + AreaLive;
		if (AreaDead <= 0.0 || Fuel.DepthFt <= 0.f)
		{
			return Out;
		}
		const double FDead = AreaDead / AreaTotal;
		const double FLive = AreaLive / AreaTotal;

		// Characteristic surface-area-to-volume ratio of the bed, sigma.
		double SavDead = 0.0;
		double WnDead = 0.0;      // net (mineral-free) dead load, weighted by f_ij
		double MoistDead = 0.0;   // dead fuel moisture, weighted by f_ij
		double HeatSinkDead = 0.0;
		for (int32 J = 0; J < 3; ++J)
		{
			const double Fj = AreaDeadJ[J] / AreaDead;
			SavDead += Fj * Dead[J].Sav;
			WnDead += Fj * Dead[J].Load * (1.0 - Config.TotalMineral);
			MoistDead += Fj * Dead[J].Moisture;
			if (Dead[J].Sav > 0.0)
			{
				HeatSinkDead += Fj * FMath::Exp(-138.0 / Dead[J].Sav) * (250.0 + 1116.0 * Dead[J].Moisture);
			}
		}
		const double Sigma = FDead * SavDead + FLive * Live.Sav;

		// Packing ratio and its optimum.
		const double TotalLoad = Dead[0].Load + Dead[1].Load + Dead[2].Load + Live.Load;
		const double BulkDensity = TotalLoad / Fuel.DepthFt;
		const double Beta = BulkDensity / Rho;
		const double BetaOp = 3.348 * FMath::Pow(Sigma, -0.8189);
		const double Ratio = Beta / BetaOp;

		// Optimum reaction velocity Gamma' (Albini 1976 form of A).
		const double Sigma15 = FMath::Pow(Sigma, 1.5);
		const double GammaMax = Sigma15 / (495.0 + 0.0594 * Sigma15);
		const double A = 133.0 * FMath::Pow(Sigma, -0.7913);
		const double GammaPrime = GammaMax * FMath::Pow(Ratio, A) * FMath::Exp(A * (1.0 - Ratio));

		// Live fuel moisture of extinction (Albini 1976): drier dead fuel lets wetter live fuel burn.
		const double MxDead = Fuel.MxDeadPct / 100.0;
		double MxLive = MxDead;
		double EtaLive = 0.0;
		const double WnLive = Live.Load * (1.0 - Config.TotalMineral);
		if (Live.Load > 0.0)
		{
			double DeadFine = 0.0;
			double DeadFineMoist = 0.0;
			for (int32 J = 0; J < 3; ++J)
			{
				if (Dead[J].Sav > 0.0)
				{
					const double W = Dead[J].Load * FMath::Exp(-138.0 / Dead[J].Sav);
					DeadFine += W;
					DeadFineMoist += W * Dead[J].Moisture;
				}
			}
			const double LiveFine = Live.Load * FMath::Exp(-500.0 / Live.Sav);
			const double WPrime = LiveFine > 0.0 ? DeadFine / LiveFine : 0.0;
			const double MfDeadFine = DeadFine > 0.0 ? DeadFineMoist / DeadFine : 0.0;
			MxLive = FMath::Max(MxDead, 2.9 * WPrime * (1.0 - MfDeadFine / MxDead) - 0.226);
			EtaLive = MoistureDamping(Live.Moisture, MxLive);
		}

		const double EtaDead = MoistureDamping(MoistDead, MxDead);
		const double EtaMineral = FMath::Min(1.0, 0.174 * FMath::Pow((double)Config.EffectiveMineral, -0.19));

		// Reaction intensity I_R (BTU/ft^2/min) and propagating flux ratio xi.
		const double ReactionIntensity =
			GammaPrime * Config.HeatContentBtuLb * EtaMineral * (WnDead * EtaDead + WnLive * EtaLive);
		const double Xi = FMath::Exp((0.792 + 0.681 * FMath::Sqrt(Sigma)) * (Beta + 0.1)) / (192.0 + 0.2595 * Sigma);

		// Heat sink: energy needed to bring the fuel ahead of the fire to ignition.
		double HeatSink = FDead * HeatSinkDead;
		if (Live.Sav > 0.0 && Live.Load > 0.0)
		{
			HeatSink += FLive * FMath::Exp(-138.0 / Live.Sav) * (250.0 + 1116.0 * Live.Moisture);
		}
		HeatSink *= BulkDensity;

		Out.ReactionIntensity = ReactionIntensity;
		Out.R0FtMin = HeatSink > 0.0 ? ReactionIntensity * Xi / HeatSink : 0.0;
		Out.bBurns = Out.R0FtMin > 1e-9;
		Out.WindC = 7.47 * FMath::Exp(-0.133 * FMath::Pow(Sigma, 0.55));
		Out.WindB = 0.02526 * FMath::Pow(Sigma, 0.54);
		const double E = 0.715 * FMath::Exp(-3.59e-4 * Sigma);
		Out.WindRatioE = FMath::Pow(Ratio, -E);
		Out.SlopeK = 5.275 * FMath::Pow(Beta, -0.3);
		return Out;
	}

	double LengthToBreadth(double EffectiveWindMph, double MaxRatio)
	{
		const double U = FMath::Max(0.0, EffectiveWindMph);
		const double Ratio = 0.936 * FMath::Exp(0.2566 * U) + 0.461 * FMath::Exp(-0.1548 * U) - 0.397;
		return FMath::Clamp(Ratio, 1.0, MaxRatio);
	}

	FHeadSpread HeadSpread(const FCoefficients& C, double MidflameWindMps, double WindToBearingDeg, double TanSlope,
		double UpslopeBearingDeg, double MaxLengthToBreadth)
	{
		FHeadSpread Out;
		if (!C.bBurns)
		{
			return Out;
		}

		// Wind factor, with Rothermel's wind limit (no gain above 0.9 I_R ft/min).
		double U = FMath::Max(0.0, MidflameWindMps) * FtMinPerMps;
		U = FMath::Min(U, 0.9 * C.ReactionIntensity);
		const double PhiWind = U > 0.0 ? C.WindC * FMath::Pow(U, C.WindB) * C.WindRatioE : 0.0;
		const double PhiSlope = C.SlopeK * TanSlope * TanSlope;

		// Add wind and slope as vectors (x east, y north).
		const double Wr = FMath::DegreesToRadians(WindToBearingDeg);
		const double Sr = FMath::DegreesToRadians(UpslopeBearingDeg);
		const double Dx = PhiWind * FMath::Sin(Wr) + PhiSlope * FMath::Sin(Sr);
		const double Dy = PhiWind * FMath::Cos(Wr) + PhiSlope * FMath::Cos(Sr);
		const double PhiEffective = FMath::Sqrt(Dx * Dx + Dy * Dy);

		Out.HeadRosMPerMin = (float)(C.R0FtMin * (1.0 + PhiEffective) * MPerFt);
		Out.HeadBearingDeg = PhiEffective > 1e-9 ? (float)FMath::RadiansToDegrees(FMath::Atan2(Dx, Dy)) : 0.f;

		// Effective wind speed: the wind that alone would give PhiEffective; it sets the ellipse shape.
		double EffectiveFtMin = 0.0;
		if (PhiEffective > 1e-9 && C.WindC > 0.0 && C.WindRatioE > 0.0)
		{
			EffectiveFtMin = FMath::Pow(PhiEffective / (C.WindC * C.WindRatioE), 1.0 / C.WindB);
		}
		Out.EffectiveWindMph = (float)(EffectiveFtMin / FtMinPerMph);
		const double Lb = LengthToBreadth(Out.EffectiveWindMph, MaxLengthToBreadth);
		Out.Eccentricity = (float)(FMath::Sqrt(Lb * Lb - 1.0) / Lb);
		return Out;
	}
}

FFireCoefficientTable::FFireCoefficientTable(const FFireConfig& Config)
{
	NumFuels = Config.FuelModels.Num();
	NumMoisture = Config.MoistureClasses.Num();
	NumLoads = FMath::Max(1, Config.LoadMultipliers.Num());
	Table.SetNum(NumFuels * NumMoisture * NumLoads);

	float BestDistance = TNumericLimits<float>::Max();
	for (int32 L = 0; L < Config.LoadMultipliers.Num(); ++L)
	{
		const float Distance = FMath::Abs(Config.LoadMultipliers[L] - 1.f);
		if (Distance < BestDistance)
		{
			BestDistance = Distance;
			UnitLoadIndex = L;
		}
	}

	for (int32 F = 0; F < NumFuels; ++F)
	{
		for (int32 M = 0; M < NumMoisture; ++M)
		{
			for (int32 L = 0; L < NumLoads; ++L)
			{
				const float Multiplier = Config.LoadMultipliers.IsValidIndex(L) ? Config.LoadMultipliers[L] : 1.f;
				Table[(F * NumMoisture + M) * NumLoads + L] = Wildfire::Rothermel::ComputeCoefficients(
					Config.FuelModels[F], Config.MoistureClasses[M], Multiplier, Config);
			}
		}
	}
}
