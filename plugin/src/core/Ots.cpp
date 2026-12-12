#include "Ots.h"

#include <cstring>

namespace sdna::ots
{
const Bytes headerMagic = { 0x00, 'O', 'p', 'e', 'n', 'T', 'i', 'm', 'e', 's', 't', 'a', 'm', 'p', 's', 0x00, 0x00,
                            'P', 'r', 'o', 'o', 'f', 0x00, 0xbf, 0x89, 0xe2, 0xe8, 0x84, 0xe8, 0x92, 0x94 };
const Bytes pendingTag = { 0x83, 0xdf, 0xe3, 0x0d, 0x2e, 0xf9, 0x0c, 0x8e };
const Bytes bitcoinTag = { 0x05, 0x88, 0x96, 0x0d, 0x73, 0xd7, 0x19, 0x01 };

namespace
{
constexpr std::uint64_t maxHeight = 0xffffffffULL;

bool uriCharsOk (const std::string& uri)
{
    static const char* allowed = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-._/:";
    for (char c : uri)
        if (c == 0 || std::strchr (allowed, c) == nullptr)
            return false;
    return uri.size() <= maxUriLength;
}
} // namespace

// ------------------------------------------------------------------ Op

Bytes Op::apply (const Bytes& msg) const
{
    if (msg.size() > maxMsgLength)
        throw Error ("message too long for op");
    Bytes r;
    switch (tag)
    {
        case opSha256:
        {
            const auto d = Sha256::of (msg);
            r.assign (d.begin(), d.end());
            break;
        }
        case opAppend:
            r = msg;
            r.insert (r.end(), arg.begin(), arg.end());
            break;
        case opPrepend:
            r = arg;
            r.insert (r.end(), msg.begin(), msg.end());
            break;
        default:
            throw Error ("unsupported op");
    }
    if (r.size() > maxMsgLength)
        throw Error ("op result too long");
    return r;
}

// ------------------------------------------------------------------ Attestation

Attestation Attestation::pending (const std::string& uri)
{
    if (! uriCharsOk (uri))
        throw Error ("invalid calendar URI");
    Writer w;
    w.varbytes (Bytes (uri.begin(), uri.end()));
    return { pendingTag, w.out };
}

Attestation Attestation::bitcoin (std::uint64_t height)
{
    Writer w;
    w.varuint (height);
    return { bitcoinTag, w.out };
}

std::string Attestation::uri() const
{
    Reader r (payload);
    const auto b = r.varbytes (maxUriLength);
    return { b.begin(), b.end() };
}

std::uint64_t Attestation::height() const
{
    Reader r (payload);
    return r.varuint();
}

bool Attestation::operator< (const Attestation& o) const
{
    // Python: different classes compare by TAG; same class by uri / height; unknown by (TAG, payload).
    if (tag != o.tag)
        return tag < o.tag;
    if (isPending())
        return uri() < o.uri();
    if (isBitcoin())
        return height() < o.height();
    return payload < o.payload;
}

// ------------------------------------------------------------------ Writer / Reader

void Writer::varuint (std::uint64_t v)
{
    if (v == 0)
    {
        out.push_back (0);
        return;
    }
    while (v != 0)
    {
        std::uint8_t b = v & 0x7f;
        if (v > 0x7f)
            b |= 0x80;
        out.push_back (b);
        if (v <= 0x7f)
            break;
        v >>= 7;
    }
}

std::uint8_t Reader::byte()
{
    if (pos >= data.size())
        throw Error ("truncated");
    return data[pos++];
}

Bytes Reader::bytes (std::size_t n)
{
    if (data.size() - pos < n)
        throw Error ("truncated");
    Bytes b (data.begin() + std::ptrdiff_t (pos), data.begin() + std::ptrdiff_t (pos + n));
    pos += n;
    return b;
}

std::uint64_t Reader::varuint()
{
    std::uint64_t value = 0;
    int shift = 0;
    for (;;)
    {
        const auto b = byte();
        if (shift >= 63)
            throw Error ("varuint too large");
        value |= std::uint64_t (b & 0x7f) << shift;
        if (! (b & 0x80))
            return value;
        shift += 7;
    }
}

Bytes Reader::varbytes (std::size_t maxLen, std::size_t minLen)
{
    const auto n = varuint();
    if (n > maxLen || n < minLen)
        throw Error ("varbytes length out of range");
    return bytes (std::size_t (n));
}

// ------------------------------------------------------------------ Timestamp

Timestamp& Timestamp::add (const Op& op)
{
    auto it = ops.find (op);
    if (it != ops.end())
        return *it->second;
    auto child = std::make_unique<Timestamp> (op.apply (msg));
    auto& ref = *child;
    ops.emplace (op, std::move (child));
    return ref;
}

void Timestamp::merge (const Timestamp& other)
{
    if (other.msg != msg)
        throw Error ("can't merge timestamps for different messages");
    attestations.insert (other.attestations.begin(), other.attestations.end());
    for (const auto& [op, stamp] : other.ops)
        add (op).merge (*stamp);
}

static void serializeAttestation (Writer& w, const Attestation& a)
{
    w.bytes (a.tag);
    w.varbytes (a.payload);
}

static void serializeOp (Writer& w, const Op& op)
{
    w.byte (op.tag);
    if (op.tag == opAppend || op.tag == opPrepend)
        w.varbytes (op.arg);
}

void Timestamp::serialize (Writer& w) const
{
    if (attestations.empty() && ops.empty())
        throw Error ("an empty timestamp can't be serialized");
    // Mirrors python-opentimestamps Timestamp.serialize exactly.
    std::vector<const Attestation*> atts;
    for (const auto& a : attestations)
        atts.push_back (&a);
    for (std::size_t i = 0; i + 1 < atts.size(); ++i)
    {
        w.byte (0xff);
        w.byte (0x00);
        serializeAttestation (w, *atts[i]);
    }
    if (ops.empty())
    {
        w.byte (0x00);
        serializeAttestation (w, *atts.back());
        return;
    }
    if (! atts.empty())
    {
        w.byte (0xff);
        w.byte (0x00);
        serializeAttestation (w, *atts.back());
    }
    std::size_t i = 0;
    for (const auto& [op, stamp] : ops)
    {
        if (++i < ops.size())
            w.byte (0xff);
        serializeOp (w, op);
        stamp->serialize (w);
    }
}

std::unique_ptr<Timestamp> Timestamp::deserialize (Reader& r, const Bytes& msg, int depth)
{
    if (depth <= 0)
        throw Error ("timestamp recursion limit reached");
    auto self = std::make_unique<Timestamp> (msg);

    auto doTagOrAttestation = [&] (std::uint8_t tag) {
        if (tag == 0x00)
        {
            Attestation a { r.bytes (8), r.varbytes (maxPayloadLength) };
            if (a.isPending())
            {
                Reader p (a.payload);
                const auto uri = p.varbytes (maxUriLength);
                if (! p.atEnd() || ! uriCharsOk (std::string (uri.begin(), uri.end())))
                    throw Error ("invalid pending attestation");
            }
            else if (a.isBitcoin())
            {
                Reader p (a.payload);
                if (p.varuint() > maxHeight || ! p.atEnd())
                    throw Error ("invalid bitcoin attestation");
            }
            self->attestations.insert (std::move (a));
            return;
        }
        Op op;
        op.tag = tag;
        if (tag == opAppend || tag == opPrepend)
            op.arg = r.varbytes (maxMsgLength, 1);
        else if (tag != opSha256)
            throw Error ("unsupported op in timestamp");
        if (self->ops.count (op))
            throw Error ("op repeated");
        auto child = deserialize (r, op.apply (msg), depth - 1);
        self->ops.emplace (std::move (op), std::move (child));
    };

    auto tag = r.byte();
    while (tag == 0xff)
    {
        doTagOrAttestation (r.byte());
        tag = r.byte();
    }
    doTagOrAttestation (tag);
    return self;
}

void Timestamp::allAttestations (std::vector<std::pair<Bytes, Attestation>>& out) const
{
    for (const auto& a : attestations)
        out.emplace_back (msg, a);
    for (const auto& [op, stamp] : ops)
        stamp->allAttestations (out);
}

// ------------------------------------------------------------------ DetachedFile

Bytes DetachedFile::serialize() const
{
    Writer w;
    w.bytes (headerMagic);
    w.byte (1); // major version
    w.byte (opSha256);
    w.bytes (Bytes (fileDigest.begin(), fileDigest.end()));
    timestamp->serialize (w);
    return w.out;
}

DetachedFile DetachedFile::deserialize (const Bytes& data)
{
    Reader r (data);
    if (r.bytes (headerMagic.size()) != headerMagic)
        throw Error ("not an OpenTimestamps proof");
    if (r.byte() != 1)
        throw Error ("unsupported proof version");
    if (r.byte() != opSha256)
        throw Error ("proof does not use SHA-256");
    DetachedFile f;
    const auto d = r.bytes (32);
    std::copy (d.begin(), d.end(), f.fileDigest.begin());
    f.timestamp = Timestamp::deserialize (r, d);
    if (! r.atEnd())
        throw Error ("trailing bytes after proof");
    return f;
}

NewStamp startStamp (const Digest& fileDigest, const Bytes& nonce16)
{
    NewStamp s;
    s.file.fileDigest = fileDigest;
    s.file.timestamp = std::make_unique<Timestamp> (Bytes (fileDigest.begin(), fileDigest.end()));
    s.tip = &s.file.timestamp->add (Op::append (nonce16)).add (Op::sha256());
    return s;
}

void mergeCalendarResponse (Timestamp& tip, const Bytes& response)
{
    if (response.size() > maxCalendarResponse)
        throw Error ("calendar response too large");
    Reader r (response);
    auto parsed = Timestamp::deserialize (r, tip.message());
    tip.merge (*parsed);
}
} // namespace sdna::ots
