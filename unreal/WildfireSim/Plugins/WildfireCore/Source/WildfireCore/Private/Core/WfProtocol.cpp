#include "WfProtocol.h"

#include <algorithm>
#include <cstddef>
#include <cstring>

namespace wf
{
namespace
{
void PutU32(std::string& out, uint32_t v)
{
	for (int i = 0; i < 4; ++i) out += static_cast<char>((v >> (8 * i)) & 0xFF);
}

uint32_t GetU32(const std::string& s, size_t at)
{
	uint32_t v = 0;
	for (int i = 0; i < 4; ++i) v |= static_cast<uint32_t>(static_cast<unsigned char>(s[at + static_cast<size_t>(i)])) << (8 * i);
	return v;
}

template <typename T>
void AppendRaw(std::string& out, const std::vector<T>& values)
{
	if (!values.empty()) out.append(reinterpret_cast<const char*>(values.data()), values.size() * sizeof(T));
}

Json ErrorReply(const std::string& message)
{
	Json j = Json::Object();
	j.Set("ok", Json::Bool(false));
	j.Set("error", Json::Str(message));
	return j;
}

// Mode slice of the flat mask for one slot.
std::vector<uint8_t> SlotModes(const std::vector<uint8_t>& mask, const WildfireEnv& env, size_t slot)
{
	size_t start = 0;
	for (size_t s = 0; s < slot; ++s) start += static_cast<size_t>(kNumSectors + NumModes(env.fleet[s]));
	start += kNumSectors;
	return std::vector<uint8_t>(mask.begin() + static_cast<std::ptrdiff_t>(start), mask.begin() + static_cast<std::ptrdiff_t>(start) + NumModes(env.fleet[slot]));
}

int Pick(int mode, const std::vector<uint8_t>& allowed, int fallback)
{
	if (allowed[static_cast<size_t>(mode)]) return mode;
	if (allowed[static_cast<size_t>(fallback)]) return fallback;
	for (size_t i = 0; i < allowed.size(); ++i)
		if (allowed[i]) return static_cast<int>(i);
	return fallback;
}

int StandDown(UnitType t) { return t == UnitType::Heli ? int(HELI_HOLD) : (t == UnitType::Crew ? int(CREW_RETREAT) : int(DRONE_RETURN)); }
int Work(UnitType t) { return t == UnitType::Heli ? int(HELI_DROP) : (t == UnitType::Crew ? int(CREW_ATTACK) : int(DRONE_SCAN)); }
}  // namespace

std::string EncodeMessage(const std::string& header, const std::string& payload)
{
	std::string out;
	out.reserve(8 + header.size() + payload.size());
	PutU32(out, static_cast<uint32_t>(header.size()));
	PutU32(out, static_cast<uint32_t>(payload.size()));
	out += header;
	out += payload;
	return out;
}

bool MessageReader::Pop(std::string& header, std::string& payload)
{
	if (buffer_.size() < 8) return false;
	const size_t hLen = GetU32(buffer_, 0), pLen = GetU32(buffer_, 4);
	if (buffer_.size() < 8 + hLen + pLen) return false;
	header.assign(buffer_, 8, hLen);
	payload.assign(buffer_, 8 + hLen, pLen);
	buffer_.erase(0, 8 + hLen + pLen);
	return true;
}

void BridgeSession::ObservationReply(Json& reply, std::string& payload, const Json& rewardTerms)
{
	std::vector<float> grid, vec;
	env_.Observation(grid, vec);
	reply.Set("info", env_.Info(rewardTerms));
	Json mask = Json::Array();
	for (uint8_t m : env_.ActionMask()) mask.push_back(Json::Number(m));
	reply.Set("mask", mask);
	Json vecJson = Json::Array();
	for (float v : vec) vecJson.push_back(Json::Number(static_cast<double>(v)));
	reply.Set("vec", vecJson);
	Json shape = Json::Array();
	shape.push_back(Json::Number(kNumChannels));
	shape.push_back(Json::Number(env_.h));
	shape.push_back(Json::Number(env_.w));
	reply.Set("grid_shape", shape);
	payload.clear();
	AppendRaw(payload, grid);  // x86/x64 and ARM64 Windows are little-endian
}

std::string BridgeSession::Handle(const std::string& header, const std::string& /*payload*/, std::string& replyHeader,
                                  std::string& replyPayload)
{
	replyPayload.clear();
	Json req;
	std::string error;
	if (!Json::Parse(header, req, error))
	{
		replyHeader = ErrorReply("bad request JSON: " + error).Dump();
		return "";
	}
	const std::string cmd = req["cmd"].AsString();
	Json reply = Json::Object();
	reply.Set("ok", Json::Bool(true));

	if (cmd == "hello")
	{
		reply.Set("contract_version", Json::Number(kContractVersion));
		reply.Set("simulator", Json::Str(simulator_));
	}
	else if (cmd == "reset")
	{
		if (!env_.Reset(req["setup"], error))
		{
			replyHeader = ErrorReply("reset failed: " + error).Dump();
			return cmd;
		}
		done_ = false;
		lastReward_ = 0;
		ObservationReply(reply, replyPayload, Json::Object());
	}
	else if (cmd == "step")
	{
		if (!env_.Ready())
		{
			replyHeader = ErrorReply("step before reset").Dump();
			return cmd;
		}
		std::vector<int> action;
		for (const Json& a : req["action"].items()) action.push_back(a.AsInt());
		const StepOutput out = env_.Step(action);
		lastReward_ = out.reward;
		done_ = out.terminated || out.truncated;
		reply.Set("reward", Json::Number(out.reward));
		reply.Set("terminated", Json::Bool(out.terminated));
		reply.Set("truncated", Json::Bool(out.truncated));
		ObservationReply(reply, replyPayload, out.rewardTerms);
	}
	else if (cmd == "episode")
	{
		if (!env_.Ready())
		{
			replyHeader = ErrorReply("no episode").Dump();
			return cmd;
		}
		replyPayload = env_.EpisodeJson().Dump();
	}
	else if (cmd == "debug")
	{
		if (!env_.Ready())
		{
			replyHeader = ErrorReply("no episode").Dump();
			return cmd;
		}
		const FireGrid& f = *env_.fire_;
		Json arrays = Json::Array();
		for (const Json& name : req["what"].items())
		{
			const std::string& nm = name.AsString();
			const size_t offset = replyPayload.size();
			std::string dtype = "float32";
			if (nm == "state") { AppendRaw(replyPayload, f.state); dtype = "uint8"; }
			else if (nm == "crown") { AppendRaw(replyPayload, f.crown); dtype = "uint8"; }
			else if (nm == "ros") AppendRaw(replyPayload, f.ros);
			else if (nm == "tan_slope") AppendRaw(replyPayload, env_.tanSlope);
			else if (nm == "upslope") AppendRaw(replyPayload, env_.upslope);
			else if (nm == "threat") AppendRaw(replyPayload, env_.threat);
			else if (nm == "ros_factor") AppendRaw(replyPayload, f.rosFactor);
			else if (nm == "burn_age") AppendRaw(replyPayload, f.burnAge);
			else if (nm == "wet_left") AppendRaw(replyPayload, f.wetLeft);
			else if (nm == "edge_progress") AppendRaw(replyPayload, f.edgeProgress);
			else
			{
				replyHeader = ErrorReply("unknown debug array " + nm).Dump();
				replyPayload.clear();
				return cmd;
			}
			Json a = Json::Object();
			a.Set("name", Json::Str(nm));
			a.Set("dtype", Json::Str(dtype));
			a.Set("offset", Json::Number(static_cast<double>(offset)));
			a.Set("nbytes", Json::Number(static_cast<double>(replyPayload.size() - offset)));
			arrays.push_back(a);
		}
		reply.Set("arrays", arrays);
	}
	else if (cmd == "policy")
	{
		// The C++ baselines used by Unreal's demo mode, evaluated on the current observation (parity tests).
		if (!env_.Ready())
		{
			replyHeader = ErrorReply("no episode").Dump();
			return cmd;
		}
		std::vector<float> grid, vec;
		env_.Observation(grid, vec);
		const std::vector<int> action =
		    req["name"].AsString() == "do_nothing" ? PolicyDoNothing(env_, grid, vec) : PolicyNearestFlames(env_, grid, vec);
		Json a = Json::Array();
		for (int v : action) a.push_back(Json::Number(v));
		reply.Set("action", a);
	}
	else if (cmd == "close")
	{
		close_ = true;
	}
	else
	{
		replyHeader = ErrorReply("unknown command '" + cmd + "'").Dump();
		return cmd;
	}
	replyHeader = reply.Dump();
	return cmd;
}

// ================================================================ baselines
std::vector<int> PolicyDoNothing(const WildfireEnv& env, const std::vector<float>& /*grid*/, const std::vector<float>& /*vec*/)
{
	// Baseline 1: every unit stands down (the fire burns freely).
	const std::vector<uint8_t> mask = env.ActionMask();
	std::vector<int> action;
	for (size_t slot = 0; slot < env.fleet.size(); ++slot)
	{
		action.push_back(0);
		action.push_back(Pick(StandDown(env.fleet[slot]), SlotModes(mask, env, slot), StandDown(env.fleet[slot])));
	}
	return action;
}

std::vector<int> PolicyNearestFlames(const WildfireEnv& env, const std::vector<float>& grid, const std::vector<float>& vec)
{
	// Baseline 3: every unit works on the burning cell nearest to it; drones scan the busiest sector.
	const size_t n = static_cast<size_t>(kMapCells) * kMapCells;
	std::vector<int> rows, cols;
	std::vector<int> counts(kNumSectors, 0);
	for (size_t i = 0; i < n; ++i)
		if (grid[static_cast<size_t>(CH_BURNING) * n + i] > 0.5f)
		{
			rows.push_back(static_cast<int>(i) / kMapCells);
			cols.push_back(static_cast<int>(i) % kMapCells);
			++counts[static_cast<size_t>(SectorOfCell(rows.back(), cols.back()))];
		}
	if (rows.empty()) return PolicyDoNothing(env, grid, vec);
	const int busiest = static_cast<int>(std::max_element(counts.begin(), counts.end()) - counts.begin());
	const std::vector<uint8_t> mask = env.ActionMask();
	std::vector<int> action;
	for (size_t slot = 0; slot < env.fleet.size(); ++slot)
	{
		const size_t base = kVecGlobalFields + slot * kVecUnitFields;
		const float ux = std::min(std::max(vec[base + 1], 0.0f), 0.999f) * kMapCells;  // column
		const float uy = std::min(std::max(vec[base + 2], 0.0f), 0.999f) * kMapCells;  // row
		size_t pick = 0;
		float bestD = -1.0f;
		for (size_t i = 0; i < rows.size(); ++i)
		{
			const float d = (rows[i] - uy) * (rows[i] - uy) + (cols[i] - ux) * (cols[i] - ux);
			if (bestD < 0 || d < bestD)
			{
				bestD = d;
				pick = i;
			}
		}
		const UnitType type = env.fleet[slot];
		action.push_back(type == UnitType::Drone ? busiest : SectorOfCell(rows[pick], cols[pick]));
		action.push_back(Pick(Work(type), SlotModes(mask, env, slot), StandDown(type)));
	}
	return action;
}
}  // namespace wf
