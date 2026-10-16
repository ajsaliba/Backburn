// Bridge protocol between Python (Gymnasium side) and the C++ simulator (Unreal or headless).
//
// One message = [uint32 LE header length][uint32 LE payload length][header: UTF-8 JSON][payload: raw bytes].
// Requests (header "cmd"):
//   hello                      → {"ok", "contract_version", "simulator"}
//   reset   {"setup": {...}}   → observation reply (below)
//   step    {"action": [...]}  → observation reply + reward / terminated / truncated
//   episode                    → payload = episode file JSON (PROJECT.md §10.2)
//   debug   {"what": [names]}  → raw arrays (state, ros, tan_slope, upslope, threat, ros_factor, burn_age,
//                                wet_left, edge_progress, crown) for the parity tests
//   close                      → {"ok"}; the server stops
// Observation reply: header {"ok", "info", "mask", "vec", "grid_shape"[, "reward", "terminated", "truncated"]},
// payload = grid float32[14,128,128] little-endian (≈ 0.9 MB; JSON would be ~5× bigger and slower).
// Errors: {"ok": false, "error": "..."}.
//
// The same code serves the headless stdio server (unreal/core_build) and Unreal's TCP bridge.
#pragma once

#include <cstdint>
#include <string>
#include <vector>

#include "WfEnv.h"
#include "WfJson.h"

namespace wf
{
std::string EncodeMessage(const std::string& header, const std::string& payload);

// Accumulates bytes from a stream and pops complete messages (works with partial reads).
class MessageReader
{
public:
	void Append(const char* data, size_t size) { buffer_.append(data, size); }
	bool Pop(std::string& header, std::string& payload);
	size_t Buffered() const { return buffer_.size(); }

private:
	std::string buffer_;
};

class BridgeSession
{
public:
	explicit BridgeSession(std::string simulatorName) : simulator_(std::move(simulatorName)) {}

	// Handle one request; fills the reply. Returns the command name ("" if the header was not valid JSON).
	std::string Handle(const std::string& header, const std::string& payload, std::string& replyHeader, std::string& replyPayload);

	bool CloseRequested() const { return close_; }
	void ClearCloseRequest() { close_ = false; }  // a new client may connect after "close"
	WildfireEnv& Env() { return env_; }
	double LastReward() const { return lastReward_; }
	bool Done() const { return done_; }

private:
	void ObservationReply(Json& reply, std::string& payload, const Json& rewardTerms);
	std::string simulator_;
	WildfireEnv env_;
	bool close_ = false;
	bool done_ = false;
	double lastReward_ = 0;
};

// ---------------------------------------------------------------- baselines (src/baselines/simple.py)
// Same interface as the agent: they see only the observation and the mask.
std::vector<int> PolicyDoNothing(const WildfireEnv& env, const std::vector<float>& grid, const std::vector<float>& vec);
std::vector<int> PolicyNearestFlames(const WildfireEnv& env, const std::vector<float>& grid, const std::vector<float>& vec);
}  // namespace wf
