// Sonic DNA core: the receipt (manifest) for one stamped file, byte-identical to what the Python
// engine's build_manifest() writes for the same inputs (json.dumps indent=2, sort_keys=True,
// ensure_ascii=False, trailing newline). Pure C++, UTF-8 strings throughout.
#pragma once

#include <cstdint>
#include <string>

namespace sdna
{
inline constexpr const char* manifestFormat = "sonicdna-manifest/1";
inline constexpr const char* receiptSuffix = ".sonicdna.json";
inline constexpr const char* proofSuffix = ".sonicdna.json.ots";
inline constexpr const char* manifestNote =
    "created_utc is self-reported. The Bitcoin timestamp in the .ots proof is the real evidence.";

struct FileEntry
{
    std::string name;   // file name (UTF-8), the receipt's "target" and "path"
    std::uint64_t size = 0;
    std::string sha256; // lowercase hex
};

/** created_utc as "YYYY-MM-DDTHH:MM:SSZ"; tool e.g. "sonicdna plugin 0.2.0-beta.1". */
std::string buildFileManifest (const FileEntry& file, const std::string& label,
                               const std::string& createdUtc, const std::string& tool);

/** Python json.dumps(s, ensure_ascii=False) for a UTF-8 string (quotes included). */
std::string jsonString (const std::string& utf8);

/** The engine's receipt stem: re.sub(r"[^A-Za-z0-9._-]+", "_", stem).strip("_") or "item".
    Operates on Unicode code points, so a run of non-ASCII characters becomes a single "_". */
std::string safeStem (const std::string& utf8Stem);

/** "<safe stem>__<YYYYMMDD-HHMMSS>.sonicdna.json" (compact = created time without separators). */
std::string receiptFileName (const std::string& utf8Stem, const std::string& compactUtc);
} // namespace sdna
