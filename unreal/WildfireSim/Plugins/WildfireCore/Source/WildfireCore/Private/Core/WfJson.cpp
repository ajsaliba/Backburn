#include "WfJson.h"

#include <charconv>
#include <cmath>
#include <cstdio>
#include <cstdlib>

namespace wf
{
namespace
{
const Json& NullJson()
{
	static const Json kNull;
	return kNull;
}

class JsonParser
{
public:
	JsonParser(const std::string& text, std::string& error) : text_(text), error_(error) {}

	bool ParseDocument(Json& out)
	{
		SkipSpace();
		if (!ParseValue(out, 0)) return false;
		SkipSpace();
		if (pos_ != text_.size()) return Fail("trailing characters");
		return true;
	}

private:
	const std::string& text_;
	std::string& error_;
	size_t pos_ = 0;

	bool Fail(const char* what)
	{
		error_ = std::string(what) + " at offset " + std::to_string(pos_);
		return false;
	}

	void SkipSpace()
	{
		while (pos_ < text_.size() && (text_[pos_] == ' ' || text_[pos_] == '\n' || text_[pos_] == '\r' || text_[pos_] == '\t'))
			++pos_;
	}

	bool Literal(const char* word)
	{
		size_t n = 0;
		while (word[n] != '\0') ++n;
		if (text_.compare(pos_, n, word) != 0) return false;
		pos_ += n;
		return true;
	}

	bool ParseValue(Json& out, int depth)
	{
		if (depth > 64) return Fail("nesting too deep");
		if (pos_ >= text_.size()) return Fail("unexpected end");
		const char ch = text_[pos_];
		if (ch == '{') return ParseObject(out, depth);
		if (ch == '[') return ParseArray(out, depth);
		if (ch == '"')
		{
			std::string s;
			if (!ParseString(s)) return false;
			out = Json::Str(std::move(s));
			return true;
		}
		if (Literal("true")) { out = Json::Bool(true); return true; }
		if (Literal("false")) { out = Json::Bool(false); return true; }
		if (Literal("null")) { out = Json(); return true; }
		if (Literal("NaN")) { out = Json::Number(std::nan("")); return true; }
		if (Literal("Infinity")) { out = Json::Number(HUGE_VAL); return true; }
		if (Literal("-Infinity")) { out = Json::Number(-HUGE_VAL); return true; }
		return ParseNumber(out);
	}

	bool ParseNumber(Json& out)
	{
		const char* begin = text_.data() + pos_;
		const char* end = text_.data() + text_.size();
		double value = 0.0;
		const std::from_chars_result res = std::from_chars(begin, end, value);
		if (res.ec != std::errc() || res.ptr == begin) return Fail("bad number");
		pos_ += static_cast<size_t>(res.ptr - begin);
		out = Json::Number(value);
		return true;
	}

	static void AppendUtf8(std::string& s, unsigned code)
	{
		if (code < 0x80) s += static_cast<char>(code);
		else if (code < 0x800)
		{
			s += static_cast<char>(0xC0 | (code >> 6));
			s += static_cast<char>(0x80 | (code & 0x3F));
		}
		else if (code < 0x10000)
		{
			s += static_cast<char>(0xE0 | (code >> 12));
			s += static_cast<char>(0x80 | ((code >> 6) & 0x3F));
			s += static_cast<char>(0x80 | (code & 0x3F));
		}
		else
		{
			s += static_cast<char>(0xF0 | (code >> 18));
			s += static_cast<char>(0x80 | ((code >> 12) & 0x3F));
			s += static_cast<char>(0x80 | ((code >> 6) & 0x3F));
			s += static_cast<char>(0x80 | (code & 0x3F));
		}
	}

	bool ParseHex4(unsigned& code)
	{
		if (pos_ + 4 > text_.size()) return Fail("bad \\u escape");
		code = 0;
		for (int i = 0; i < 4; ++i)
		{
			const char h = text_[pos_++];
			code <<= 4;
			if (h >= '0' && h <= '9') code |= static_cast<unsigned>(h - '0');
			else if (h >= 'a' && h <= 'f') code |= static_cast<unsigned>(h - 'a' + 10);
			else if (h >= 'A' && h <= 'F') code |= static_cast<unsigned>(h - 'A' + 10);
			else return Fail("bad hex digit");
		}
		return true;
	}

	bool ParseString(std::string& s)
	{
		++pos_;  // opening quote
		while (pos_ < text_.size())
		{
			const char ch = text_[pos_++];
			if (ch == '"') return true;
			if (ch != '\\')
			{
				s += ch;
				continue;
			}
			if (pos_ >= text_.size()) break;
			const char esc = text_[pos_++];
			switch (esc)
			{
			case '"': s += '"'; break;
			case '\\': s += '\\'; break;
			case '/': s += '/'; break;
			case 'b': s += '\b'; break;
			case 'f': s += '\f'; break;
			case 'n': s += '\n'; break;
			case 'r': s += '\r'; break;
			case 't': s += '\t'; break;
			case 'u':
			{
				unsigned code = 0;
				if (!ParseHex4(code)) return false;
				if (code >= 0xD800 && code < 0xDC00 && pos_ + 6 <= text_.size() && text_[pos_] == '\\' && text_[pos_ + 1] == 'u')
				{
					pos_ += 2;
					unsigned low = 0;
					if (!ParseHex4(low)) return false;
					code = 0x10000 + ((code - 0xD800) << 10) + (low - 0xDC00);
				}
				AppendUtf8(s, code);
				break;
			}
			default: return Fail("bad escape");
			}
		}
		return Fail("unterminated string");
	}

	bool ParseArray(Json& out, int depth)
	{
		++pos_;
		out = Json::Array();
		SkipSpace();
		if (pos_ < text_.size() && text_[pos_] == ']')
		{
			++pos_;
			return true;
		}
		while (true)
		{
			SkipSpace();
			Json item;
			if (!ParseValue(item, depth + 1)) return false;
			out.push_back(std::move(item));
			SkipSpace();
			if (pos_ >= text_.size()) return Fail("unterminated array");
			if (text_[pos_] == ',') { ++pos_; continue; }
			if (text_[pos_] == ']') { ++pos_; return true; }
			return Fail("expected , or ]");
		}
	}

	bool ParseObject(Json& out, int depth)
	{
		++pos_;
		out = Json::Object();
		SkipSpace();
		if (pos_ < text_.size() && text_[pos_] == '}')
		{
			++pos_;
			return true;
		}
		while (true)
		{
			SkipSpace();
			if (pos_ >= text_.size() || text_[pos_] != '"') return Fail("expected key");
			std::string key;
			if (!ParseString(key)) return false;
			SkipSpace();
			if (pos_ >= text_.size() || text_[pos_] != ':') return Fail("expected :");
			++pos_;
			SkipSpace();
			Json value;
			if (!ParseValue(value, depth + 1)) return false;
			out.Set(key, std::move(value));
			SkipSpace();
			if (pos_ >= text_.size()) return Fail("unterminated object");
			if (text_[pos_] == ',') { ++pos_; continue; }
			if (text_[pos_] == '}') { ++pos_; return true; }
			return Fail("expected , or }");
		}
	}
};
}  // namespace

Json Json::Bool(bool b)
{
	Json j;
	j.type_ = Type::Bool;
	j.bool_ = b;
	return j;
}

Json Json::Number(double d)
{
	Json j;
	j.type_ = Type::Number;
	j.num_ = d;
	return j;
}

Json Json::Str(std::string s)
{
	Json j;
	j.type_ = Type::String;
	j.str_ = std::move(s);
	return j;
}

Json Json::Array()
{
	Json j;
	j.type_ = Type::Array;
	return j;
}

Json Json::Object()
{
	Json j;
	j.type_ = Type::Object;
	return j;
}

double Json::AsDouble(double fallback) const
{
	if (type_ == Type::Number) return num_;
	if (type_ == Type::Bool) return bool_ ? 1.0 : 0.0;
	return fallback;
}

bool Json::AsBool(bool fallback) const
{
	if (type_ == Type::Bool) return bool_;
	if (type_ == Type::Number) return num_ != 0.0;
	return fallback;
}

const Json& Json::operator[](size_t i) const
{
	if (type_ != Type::Array || i >= arr_.size()) return NullJson();
	return arr_[i];
}

void Json::push_back(Json v)
{
	if (type_ != Type::Array)
	{
		*this = Array();
	}
	arr_.push_back(std::move(v));
}

bool Json::Has(const std::string& key) const
{
	if (type_ != Type::Object) return false;
	for (const auto& kv : obj_)
		if (kv.first == key) return true;
	return false;
}

const Json& Json::operator[](const std::string& key) const
{
	if (type_ != Type::Object) return NullJson();
	for (const auto& kv : obj_)
		if (kv.first == key) return kv.second;
	return NullJson();
}

Json& Json::Set(const std::string& key, Json v)
{
	if (type_ != Type::Object) *this = Object();
	for (auto& kv : obj_)
	{
		if (kv.first == key)
		{
			kv.second = std::move(v);
			return kv.second;
		}
	}
	obj_.emplace_back(key, std::move(v));
	return obj_.back().second;
}

std::vector<double> Json::AsDoubles() const
{
	std::vector<double> out;
	out.reserve(arr_.size());
	for (const Json& v : arr_) out.push_back(v.AsDouble());
	return out;
}

Json Json::FromDoubles(const std::vector<double>& values)
{
	Json j = Array();
	j.arr_.reserve(values.size());
	for (double v : values) j.arr_.push_back(Number(v));
	return j;
}

void AppendNumber(std::string& out, double d)
{
	if (!std::isfinite(d))
	{
		out += "null";
		return;
	}
	if (d == std::floor(d) && std::fabs(d) < 1e15)
	{
		char buf[32];
		const std::to_chars_result res = std::to_chars(buf, buf + sizeof(buf), static_cast<long long>(d));
		out.append(buf, res.ptr);
		return;
	}
	char buf[64];
	const std::to_chars_result res = std::to_chars(buf, buf + sizeof(buf), d);
	out.append(buf, res.ptr);
}

void AppendQuoted(std::string& out, const std::string& s)
{
	out += '"';
	for (const char ch : s)
	{
		switch (ch)
		{
		case '"': out += "\\\""; break;
		case '\\': out += "\\\\"; break;
		case '\n': out += "\\n"; break;
		case '\r': out += "\\r"; break;
		case '\t': out += "\\t"; break;
		default:
			if (static_cast<unsigned char>(ch) < 0x20)
			{
				char buf[8];
				std::snprintf(buf, sizeof(buf), "\\u%04x", static_cast<unsigned>(static_cast<unsigned char>(ch)));
				out += buf;
			}
			else
			{
				out += ch;
			}
		}
	}
	out += '"';
}

void Json::DumpTo(std::string& out) const
{
	switch (type_)
	{
	case Type::Null: out += "null"; break;
	case Type::Bool: out += bool_ ? "true" : "false"; break;
	case Type::Number: AppendNumber(out, num_); break;
	case Type::String: AppendQuoted(out, str_); break;
	case Type::Array:
		out += '[';
		for (size_t i = 0; i < arr_.size(); ++i)
		{
			if (i) out += ',';
			arr_[i].DumpTo(out);
		}
		out += ']';
		break;
	case Type::Object:
		out += '{';
		for (size_t i = 0; i < obj_.size(); ++i)
		{
			if (i) out += ',';
			AppendQuoted(out, obj_[i].first);
			out += ':';
			obj_[i].second.DumpTo(out);
		}
		out += '}';
		break;
	}
}

std::string Json::Dump() const
{
	std::string out;
	DumpTo(out);
	return out;
}

bool Json::Parse(const std::string& text, Json& out, std::string& error)
{
	JsonParser parser(text, error);
	return parser.ParseDocument(out);
}
}  // namespace wf
