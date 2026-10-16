// wf_core_server: the C++ wildfire simulator without Unreal.
//
//   wf_core_server                          bridge protocol on stdin/stdout (src/ue_bridge HeadlessTransport)
//   wf_core_server --play <setup.json> [nearest|do_nothing]
//                                           run one episode setup like Unreal's Demo mode and print a summary
//
// Python starts it as a subprocess and talks to it exactly like it talks to the Unreal TCP bridge — so every
// test of the protocol and of the physics runs here, and the Unreal build only adds rendering on top.
#include <cstdint>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <sstream>
#include <string>

#ifdef _WIN32
#include <fcntl.h>
#include <io.h>
#endif

#include "WfProtocol.h"

namespace
{
bool ReadExact(std::string& out, size_t size)
{
	out.resize(size);
	size_t done = 0;
	while (done < size)
	{
		const size_t got = std::fread(&out[done], 1, size - done, stdin);
		if (got == 0) return false;  // stdin closed: the Python side went away
		done += got;
	}
	return true;
}

uint32_t U32(const std::string& s, size_t at)
{
	uint32_t v = 0;
	for (size_t i = 0; i < 4; ++i) v |= static_cast<uint32_t>(static_cast<unsigned char>(s[at + i])) << (8 * i);
	return v;
}

// Same loop as AWildfireSimActor::DemoAdvance, without rendering.
int Play(const char* path, const char* policy)
{
	std::ifstream in(path, std::ios::binary);
	std::stringstream ss;
	ss << in.rdbuf();
	wf::Json setup;
	std::string error;
	wf::WildfireEnv env;
	if (!wf::Json::Parse(ss.str(), setup, error) || !env.Reset(setup, error))
	{
		std::printf("error: %s\n", error.c_str());
		return 1;
	}
	const bool nearest = std::strcmp(policy, "do_nothing") != 0;
	double ret = 0;
	for (int d = 0; d < wf::kEpisodeMaxDecisions; ++d)
	{
		std::vector<float> grid, vec;
		env.Observation(grid, vec);
		const std::vector<int> action = nearest ? wf::PolicyNearestFlames(env, grid, vec) : wf::PolicyDoNothing(env, grid, vec);
		const wf::StepOutput out = env.Step(action);
		ret += out.reward;
		if (d % 12 == 11 || out.terminated || out.truncated)
		{
			const wf::Json info = env.Info(out.rewardTerms);
			std::printf("t=%3d min  burned %7.2f ha  value lost %8.1f  water %7.0f L  flight %5.0f min  return %8.3f\n", env.t,
			            info["burned_ha"].AsDouble(), info["value_lost"].AsDouble(), info["water_used_L"].AsDouble(),
			            info["flight_min"].AsDouble(), ret);
		}
		if (out.terminated || out.truncated)
		{
			std::printf("%s after %d decisions (%s)\n", out.terminated ? "fire out" : "6 h limit", d + 1, nearest ? "nearest flames" : "do nothing");
			break;
		}
	}
	return 0;
}
}  // namespace

int main(int argc, char** argv)
{
	if (argc >= 3 && std::strcmp(argv[1], "--play") == 0) return Play(argv[2], argc >= 4 ? argv[3] : "nearest");
#ifdef _WIN32
	// Binary mode: no "\n" → "\r\n" translation of the binary payloads.
	_setmode(_fileno(stdin), _O_BINARY);
	_setmode(_fileno(stdout), _O_BINARY);
#endif
	wf::BridgeSession session("headless-core");
	std::string lengths, header, payload, replyHeader, replyPayload;
	while (!session.CloseRequested())
	{
		if (!ReadExact(lengths, 8)) return 0;
		if (!ReadExact(header, U32(lengths, 0)) || !ReadExact(payload, U32(lengths, 4))) return 0;
		session.Handle(header, payload, replyHeader, replyPayload);
		const std::string out = wf::EncodeMessage(replyHeader, replyPayload);
		std::fwrite(out.data(), 1, out.size(), stdout);
		std::fflush(stdout);
	}
	return 0;
}
