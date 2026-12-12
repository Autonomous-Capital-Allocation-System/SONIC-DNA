#include "Receipt.h"

#include <cstdio>

namespace sdna
{
std::string jsonString (const std::string& s)
{
    // json.dumps(ensure_ascii=False) escapes only '"', '\\' and control characters below 0x20.
    std::string out = "\"";
    for (unsigned char c : s)
    {
        switch (c)
        {
            case '"': out += "\\\""; break;
            case '\\': out += "\\\\"; break;
            case '\n': out += "\\n"; break;
            case '\r': out += "\\r"; break;
            case '\t': out += "\\t"; break;
            case '\b': out += "\\b"; break;
            case '\f': out += "\\f"; break;
            default:
                if (c < 0x20)
                {
                    char buf[8];
                    std::snprintf (buf, sizeof (buf), "\\u%04x", c);
                    out += buf;
                }
                else
                {
                    out += char (c);
                }
        }
    }
    return out + "\"";
}

std::string buildFileManifest (const FileEntry& f, const std::string& label, const std::string& createdUtc,
                               const std::string& tool)
{
    // Keys in sorted order, exactly as json.dumps(..., indent=2, sort_keys=True) lays them out.
    const auto size = std::to_string (f.size);
    std::string j;
    j += "{\n";
    j += "  \"created_utc\": " + jsonString (createdUtc) + ",\n";
    j += "  \"file_count\": 1,\n";
    j += "  \"files\": [\n";
    j += "    {\n";
    j += "      \"bytes\": " + size + ",\n";
    j += "      \"path\": " + jsonString (f.name) + ",\n";
    j += "      \"sha256\": " + jsonString (f.sha256) + "\n";
    j += "    }\n";
    j += "  ],\n";
    j += "  \"format\": " + jsonString (manifestFormat) + ",\n";
    j += "  \"kind\": \"file\",\n";
    j += "  \"label\": " + jsonString (label) + ",\n";
    j += "  \"note\": " + jsonString (manifestNote) + ",\n";
    j += "  \"target\": " + jsonString (f.name) + ",\n";
    j += "  \"tool\": " + jsonString (tool) + ",\n";
    j += "  \"total_bytes\": " + size + "\n";
    j += "}\n";
    return j;
}

std::string safeStem (const std::string& s)
{
    auto ok = [] (unsigned char c) {
        return (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || (c >= '0' && c <= '9') || c == '.' || c == '_'
            || c == '-';
    };
    std::string out;
    bool inRun = false;
    for (std::size_t i = 0; i < s.size(); ++i)
    {
        const auto c = (unsigned char) s[i];
        if (ok (c))
        {
            out += char (c);
            inRun = false;
        }
        else if (! inRun)
        {
            out += '_'; // one "_" per run of other code points (UTF-8 continuation bytes stay in the run)
            inRun = true;
        }
    }
    // Python's re.sub treats an existing "_" as allowed, so "a_ b" -> "a__b"; only the
    // replacement runs collapse. strip("_") then trims both ends.
    const auto first = out.find_first_not_of ('_');
    if (first == std::string::npos)
        return "item";
    const auto last = out.find_last_not_of ('_');
    return out.substr (first, last - first + 1);
}

std::string receiptFileName (const std::string& stem, const std::string& compactUtc)
{
    return safeStem (stem) + "__" + compactUtc + receiptSuffix;
}
} // namespace sdna
