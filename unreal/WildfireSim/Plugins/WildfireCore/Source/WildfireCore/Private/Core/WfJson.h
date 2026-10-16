// A small JSON value + parser + writer (no exceptions, no RTTI, no third-party library).
//
// Why our own: the same code must build inside Unreal (exceptions and RTTI off) and in the
// standalone g++ build, and Python sends the configs, the episode setup and every request as JSON.
// Objects keep insertion order (so written files read like the Python ones).
#pragma once

#include <cstdint>
#include <string>
#include <utility>
#include <vector>

namespace wf
{
class Json
{
public:
	enum class Type : uint8_t { Null, Bool, Number, String, Array, Object };

	Json() = default;
	static Json Bool(bool b);
	static Json Number(double d);
	static Json Str(std::string s);
	static Json Array();
	static Json Object();

	Type type() const { return type_; }
	bool IsNull() const { return type_ == Type::Null; }
	bool IsNumber() const { return type_ == Type::Number; }
	bool IsString() const { return type_ == Type::String; }
	bool IsArray() const { return type_ == Type::Array; }
	bool IsObject() const { return type_ == Type::Object; }

	// Readers return the fallback when the value has another type (configs are trusted: Python wrote them).
	double AsDouble(double fallback = 0.0) const;
	int AsInt(int fallback = 0) const { return static_cast<int>(AsDouble(fallback)); }
	bool AsBool(bool fallback = false) const;
	const std::string& AsString() const { return str_; }

	// Arrays
	size_t size() const { return type_ == Type::Object ? obj_.size() : arr_.size(); }
	const Json& operator[](size_t i) const;
	const Json& operator[](int i) const { return (*this)[static_cast<size_t>(i)]; }
	void push_back(Json v);
	const std::vector<Json>& items() const { return arr_; }

	// Objects
	bool Has(const std::string& key) const;
	const Json& operator[](const std::string& key) const;  // Null if missing
	const Json& operator[](const char* key) const { return (*this)[std::string(key)]; }
	Json& Set(const std::string& key, Json v);  // insert or replace; returns the stored value
	const std::vector<std::pair<std::string, Json>>& members() const { return obj_; }

	// Convenience: number arrays
	std::vector<double> AsDoubles() const;
	static Json FromDoubles(const std::vector<double>& values);

	std::string Dump() const;  // compact text
	void DumpTo(std::string& out) const;

	// Parse `text`; on error returns false and fills `error`.
	static bool Parse(const std::string& text, Json& out, std::string& error);

private:
	Type type_ = Type::Null;
	bool bool_ = false;
	double num_ = 0.0;
	std::string str_;
	std::vector<Json> arr_;
	std::vector<std::pair<std::string, Json>> obj_;
};

// Shortest round-trip text for a double ("1.5", "0.1", "nan" written as null).
void AppendNumber(std::string& out, double d);
void AppendQuoted(std::string& out, const std::string& s);
}  // namespace wf
