// Sonic DNA core: a small OpenTimestamps (.ots) reader/writer.
//
// Byte-compatible with python-opentimestamps 0.5 (the reference implementation the Python engine
// uses): same tree ordering (ops sorted by tag then argument, attestations sorted by tag then
// URI/height/payload), same varuint/varbytes encoding and the same validation limits, so a proof
// written here deserializes and re-serializes identically in Python. Only the operations public
// calendars use are supported (sha256, append, prepend); anything else is rejected, never guessed.
#pragma once

#include "Sha256.h"

#include <map>
#include <memory>
#include <set>
#include <stdexcept>
#include <string>

namespace sdna::ots
{
struct Error : std::runtime_error
{
    using std::runtime_error::runtime_error;
};

enum : std::uint8_t
{
    opSha256 = 0x08,
    opAppend = 0xf0,
    opPrepend = 0xf1,
};

constexpr std::size_t maxMsgLength = 4096;     // Op.MAX_MSG_LENGTH / MAX_RESULT_LENGTH
constexpr std::size_t maxPayloadLength = 8192; // TimeAttestation.MAX_PAYLOAD_SIZE
constexpr std::size_t maxUriLength = 1000;     // PendingAttestation.MAX_URI_LENGTH
constexpr std::size_t maxCalendarResponse = 10000; // calendar.MAX_RESPONSE_LENGTH
constexpr int recursionLimit = 256;

extern const Bytes headerMagic;
extern const Bytes pendingTag;
extern const Bytes bitcoinTag;

struct Op
{
    std::uint8_t tag = opSha256;
    Bytes arg; // empty for unary ops

    static Op sha256() { return { opSha256, {} }; }
    static Op append (Bytes a) { return { opAppend, std::move (a) }; }
    static Op prepend (Bytes a) { return { opPrepend, std::move (a) }; }

    bool operator< (const Op& o) const { return tag != o.tag ? tag < o.tag : arg < o.arg; }
    bool operator== (const Op& o) const { return tag == o.tag && arg == o.arg; }
    Bytes apply (const Bytes& msg) const;
};

struct Attestation
{
    Bytes tag;     // 8 bytes
    Bytes payload; // the bytes inside the attestation's varbytes

    static Attestation pending (const std::string& uri);
    static Attestation bitcoin (std::uint64_t height);

    bool isPending() const { return tag == pendingTag; }
    bool isBitcoin() const { return tag == bitcoinTag; }
    std::string uri() const;       // pending only
    std::uint64_t height() const;  // bitcoin only

    bool operator< (const Attestation& o) const;
};

class Writer
{
public:
    void bytes (const Bytes& b) { out.insert (out.end(), b.begin(), b.end()); }
    void byte (std::uint8_t b) { out.push_back (b); }
    void varuint (std::uint64_t v);
    void varbytes (const Bytes& b) { varuint (b.size()); bytes (b); }
    Bytes out;
};

class Reader
{
public:
    explicit Reader (const Bytes& b) : data (b) {}
    std::uint8_t byte();
    Bytes bytes (std::size_t n);
    std::uint64_t varuint();
    Bytes varbytes (std::size_t maxLen, std::size_t minLen = 0);
    bool atEnd() const { return pos == data.size(); }

private:
    const Bytes& data;
    std::size_t pos = 0;
};

class Timestamp
{
public:
    explicit Timestamp (Bytes m) : msg (std::move (m)) {}

    const Bytes& message() const { return msg; }
    /** Returns the child stamp for op, creating it (with the op's result as its message) if needed. */
    Timestamp& add (const Op& op);
    void addAttestation (const Attestation& a) { attestations.insert (a); }
    /** Python Timestamp.merge: union attestations, recursively merge ops. Messages must match. */
    void merge (const Timestamp& other);

    void serialize (Writer& w) const;
    static std::unique_ptr<Timestamp> deserialize (Reader& r, const Bytes& msg, int depth = recursionLimit);

    const std::set<Attestation>& getAttestations() const { return attestations; }
    const std::map<Op, std::unique_ptr<Timestamp>>& getOps() const { return ops; }
    /** Every (message, attestation) pair in the tree. */
    void allAttestations (std::vector<std::pair<Bytes, Attestation>>& out) const;

private:
    Bytes msg;
    std::set<Attestation> attestations;
    std::map<Op, std::unique_ptr<Timestamp>> ops;
};

/** A detached timestamp file (.ots): SHA-256 of the stamped file plus its timestamp tree. */
struct DetachedFile
{
    Digest fileDigest {};
    std::unique_ptr<Timestamp> timestamp;

    Bytes serialize() const;
    static DetachedFile deserialize (const Bytes& data);
};

/** The tree the Python engine builds before contacting calendars:
    digest -> append(nonce) -> sha256 = the "tip" message each calendar receives. */
struct NewStamp
{
    DetachedFile file;
    Timestamp* tip = nullptr;
};
NewStamp startStamp (const Digest& fileDigest, const Bytes& nonce16);

/** Parse a calendar's answer (a bare serialized timestamp for the tip message) and merge it in.
    Throws Error if the answer is malformed or uses an unsupported op; the tree is untouched then. */
void mergeCalendarResponse (Timestamp& tip, const Bytes& response);
} // namespace sdna::ots
