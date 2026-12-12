// Sonic DNA core: SHA-256 (FIPS 180-4). Pure C++, no JUCE, so the stamping core and its tests
// stay independent of the plugin framework.
#pragma once

#include <array>
#include <cstddef>
#include <cstdint>
#include <string>
#include <vector>

namespace sdna
{
using Bytes = std::vector<std::uint8_t>;
using Digest = std::array<std::uint8_t, 32>;

class Sha256
{
public:
    Sha256() { reset(); }
    void reset();
    void update (const void* data, std::size_t size);
    void update (const Bytes& b) { update (b.data(), b.size()); }
    Digest finish();

    static Digest of (const void* data, std::size_t size);
    static Digest of (const Bytes& b) { return of (b.data(), b.size()); }

private:
    void block (const std::uint8_t* p);
    std::uint32_t h[8] {};
    std::uint8_t buf[64] {};
    std::size_t bufLen = 0;
    std::uint64_t totalLen = 0;
};

std::string toHex (const std::uint8_t* data, std::size_t size);
inline std::string toHex (const Bytes& b) { return toHex (b.data(), b.size()); }
inline std::string toHex (const Digest& d) { return toHex (d.data(), d.size()); }
/** Returns false on odd length or a non-hex character. */
bool fromHex (const std::string& hex, Bytes& out);
} // namespace sdna
