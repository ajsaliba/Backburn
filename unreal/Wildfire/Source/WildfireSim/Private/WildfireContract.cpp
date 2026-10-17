#include "WildfireContract.h"

namespace Wildfire
{
	const TArray<EUnitType>& V1Fleet()
	{
		static const TArray<EUnitType> Fleet = {
			EUnitType::Heli, EUnitType::Heli, EUnitType::Crew, EUnitType::Crew, EUnitType::Drone, EUnitType::Drone};
		return Fleet;
	}

	TArray<int32> ActionNvec(const TArray<EUnitType>& Fleet)
	{
		TArray<int32> Nvec;
		for (EUnitType Type : Fleet)
		{
			Nvec.Add(NumSectors);
			Nvec.Add(NumModes(Type));
		}
		return Nvec;
	}

	void SectorBounds(int32 Sector, int32& R0, int32& R1, int32& C0, int32& C1)
	{
		const int32 SectorRow = Sector / SectorsPerSide;
		const int32 SectorCol = Sector % SectorsPerSide;
		R0 = SectorRow * SectorCells;
		R1 = R0 + SectorCells;
		C0 = SectorCol * SectorCells;
		C1 = C0 + SectorCells;
	}

	FVector2D SectorCenterM(int32 Sector)
	{
		int32 R0, R1, C0, C1;
		SectorBounds(Sector, R0, R1, C0, C1);
		return FVector2D((C0 + C1) * 0.5f * CellSizeM, (R0 + R1) * 0.5f * CellSizeM);
	}

	const TCHAR* CellStateName(ECellState State)
	{
		switch (State)
		{
		case ECellState::Unburned: return TEXT("UNBURNED");
		case ECellState::Burning: return TEXT("BURNING");
		case ECellState::Burned: return TEXT("BURNED");
		case ECellState::Wet: return TEXT("WET");
		case ECellState::Firebreak: return TEXT("FIREBREAK");
		case ECellState::NonFuel: return TEXT("NONFUEL");
		}
		return TEXT("UNKNOWN");
	}

	const TCHAR* UnitTypeName(EUnitType Type)
	{
		switch (Type)
		{
		case EUnitType::Heli: return TEXT("heli");
		case EUnitType::Crew: return TEXT("crew");
		case EUnitType::Drone: return TEXT("drone");
		}
		return TEXT("unknown");
	}

	const TCHAR* UnitStatusName(EUnitStatus Status)
	{
		switch (Status)
		{
		case EUnitStatus::Idle: return TEXT("idle");
		case EUnitStatus::Traveling: return TEXT("traveling");
		case EUnitStatus::Working: return TEXT("working");
		case EUnitStatus::Refilling: return TEXT("refilling");
		case EUnitStatus::Grounded: return TEXT("grounded");
		}
		return TEXT("unknown");
	}

	const TCHAR* ModeName(EUnitType Type, int32 Mode)
	{
		static const TCHAR* HeliModes[] = {TEXT("DROP"), TEXT("REFILL"), TEXT("HOLD")};
		static const TCHAR* CrewModes[] = {TEXT("LINE"), TEXT("ATTACK"), TEXT("REFILL"), TEXT("RETREAT")};
		static const TCHAR* DroneModes[] = {TEXT("SCAN"), TEXT("HOLD"), TEXT("RETURN")};
		if (Mode < 0 || Mode >= NumModes(Type))
		{
			return TEXT("?");
		}
		switch (Type)
		{
		case EUnitType::Heli: return HeliModes[Mode];
		case EUnitType::Crew: return CrewModes[Mode];
		case EUnitType::Drone: return DroneModes[Mode];
		}
		return TEXT("?");
	}
}
