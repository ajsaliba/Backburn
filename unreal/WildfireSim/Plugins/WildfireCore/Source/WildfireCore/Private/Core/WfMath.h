// Small math helpers that reproduce NumPy/Python semantics exactly, plus the seeded random generator.
//
// Why they matter: the C++ simulator must give the same answers as the Python one (tests compare them
// cell by cell). Python's `%` on floats and `//` floor towards −∞, `np.rint` rounds half to even, and
// the grid convention is row 0 = north, x east, y south, bearings clockwise from north.
#pragma once

#include <cmath>
#include <cstdint>

namespace wf
{
constexpr double kPi = 3.14159265358979323846;
constexpr double kDegToRad = kPi / 180.0;
constexpr double kInf = HUGE_VAL;

// Python / NumPy float modulo: result has the sign of the divisor (e.g. -30 % 360 = 330).
inline double PyMod(double a, double b)
{
	double r = std::fmod(a, b);
	if (r != 0.0 && ((r < 0.0) != (b < 0.0))) r += b;
	return r;
}

// Python float floor division a // b.
inline double FloorDiv(double a, double b) { return std::floor(a / b); }

// np.rint: round half to even (default FP rounding mode).
inline double RoundHalfEven(double x) { return std::nearbyint(x); }

inline double Clamp(double v, double lo, double hi) { return v < lo ? lo : (v > hi ? hi : v); }

inline int Sign(int v) { return (v > 0) - (v < 0); }

// Unit vector (east, north) of a compass bearing (src/fire/terrain.py bearing_to_vector).
inline void BearingToVector(double bearingDeg, double& east, double& north)
{
	const double rad = bearingDeg * kDegToRad;
	east = std::sin(rad);
	north = std::cos(rad);
}

// Seeded random generator: xoshiro256** seeded by splitmix64.
// Own implementation (not <random> distributions) so MSVC (Unreal) and g++ draw identical numbers.
class Rng
{
public:
	explicit Rng(uint64_t seed = 0) { Seed(seed); }

	void Seed(uint64_t seed)
	{
		uint64_t x = seed;
		for (uint64_t& word : s_) word = SplitMix(x);
		hasSpare_ = false;
	}

	uint64_t NextU64()
	{
		const uint64_t result = Rotl(s_[1] * 5, 7) * 9;
		const uint64_t t = s_[1] << 17;
		s_[2] ^= s_[0];
		s_[3] ^= s_[1];
		s_[1] ^= s_[2];
		s_[0] ^= s_[3];
		s_[2] ^= t;
		s_[3] = Rotl(s_[3], 45);
		return result;
	}

	// Uniform in [0, 1) with 53 random bits (same construction as NumPy's random()).
	double Random() { return static_cast<double>(NextU64() >> 11) * (1.0 / 9007199254740992.0); }

	double Uniform(double lo, double hi) { return lo + (hi - lo) * Random(); }

	// Integer in [lo, hi) (hi exclusive, like rng.integers).
	int64_t Integers(int64_t lo, int64_t hi)
	{
		const uint64_t span = static_cast<uint64_t>(hi - lo);
		if (span == 0) return lo;
		// Rejection sampling: no modulo bias.
		const uint64_t limit = UINT64_MAX - (UINT64_MAX % span);
		uint64_t r = NextU64();
		while (r >= limit) r = NextU64();
		return lo + static_cast<int64_t>(r % span);
	}

	// Standard normal (Marsaglia polar method; deterministic, portable).
	double StandardNormal()
	{
		if (hasSpare_)
		{
			hasSpare_ = false;
			return spare_;
		}
		double u, v, s;
		do
		{
			u = 2.0 * Random() - 1.0;
			v = 2.0 * Random() - 1.0;
			s = u * u + v * v;
		} while (s >= 1.0 || s == 0.0);
		const double m = std::sqrt(-2.0 * std::log(s) / s);
		spare_ = v * m;
		hasSpare_ = true;
		return u * m;
	}

	double Normal(double mean, double sigma) { return mean + sigma * StandardNormal(); }

private:
	uint64_t s_[4] = {0, 0, 0, 0};
	bool hasSpare_ = false;
	double spare_ = 0.0;

	static uint64_t Rotl(uint64_t x, int k) { return (x << k) | (x >> (64 - k)); }
	static uint64_t SplitMix(uint64_t& x)
	{
		uint64_t z = (x += 0x9E3779B97F4A7C15ull);
		z = (z ^ (z >> 30)) * 0xBF58476D1CE4E5B9ull;
		z = (z ^ (z >> 27)) * 0x94D049BB133111EBull;
		return z ^ (z >> 31);
	}
};
}  // namespace wf
