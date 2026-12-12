#include "Stamper.h"

#include <ctime>

#if JUCE_WINDOWS
 #include <windows.h>
 #include <bcrypt.h>
 #pragma comment(lib, "bcrypt.lib")
#elif JUCE_MAC || JUCE_IOS
 #include <stdlib.h>
#else
 #include <random>
#endif

namespace sdna
{
juce::StringArray defaultCalendars()
{
    return { "https://a.pool.opentimestamps.org", "https://b.pool.opentimestamps.org",
             "https://a.pool.eternitywall.com", "https://ots.btc.catallaxy.com" };
}

// ------------------------------------------------------------------ calendars

bool HttpCalendarClient::submit (const juce::String& url, const Bytes& digest, Bytes& response, juce::String& error)
{
    // urljoin(url, "digest") for the bare-host calendar URLs the engine uses.
    const auto endpoint = url.trimCharactersAtEnd ("/") + "/digest";
    if (! endpoint.startsWithIgnoreCase ("https://"))
    {
        error = "not https";
        return false;
    }
    int status = 0;
    const auto options = juce::URL::InputStreamOptions (juce::URL::ParameterHandling::inPostData)
                             .withExtraHeaders ("Accept: application/vnd.opentimestamps.v1\r\nUser-Agent: " + agent)
                             .withConnectionTimeoutMs (timeout)
                             .withStatusCode (&status)
                             .withNumRedirectsToFollow (0)
                             .withHttpRequestCmd ("POST");
    auto stream = juce::URL (endpoint).withPOSTData (juce::MemoryBlock (digest.data(), digest.size()))
                      .createInputStream (options);
    if (stream == nullptr)
    {
        error = "no connection";
        return false;
    }
    if (status != 200)
    {
        error = "HTTP " + juce::String (status);
        return false;
    }
    juce::MemoryBlock body;
    stream->readIntoMemoryBlock (body, static_cast<juce::int64> (ots::maxCalendarResponse) + 1);
    if (body.getSize() > ots::maxCalendarResponse)
    {
        error = "answer too large";
        return false;
    }
    auto* p = static_cast<const std::uint8_t*> (body.getData());
    response.assign (p, p + body.getSize());
    return true;
}

bool FakeCalendarClient::submit (const juce::String&, const Bytes& digest, Bytes& response, juce::String&)
{
    submitted.push_back (digest);
    ots::Timestamp t (digest);
    t.addAttestation (ots::Attestation::pending ("https://alice.btc.calendar.opentimestamps.org"));
    ots::Writer w;
    t.serialize (w);
    response = w.out;
    return true;
}

// ------------------------------------------------------------------ helpers

bool hashFile (const juce::File& f, juce::String& hexOut, juce::int64& sizeOut, const std::atomic<bool>* cancel)
{
    juce::FileInputStream in (f);
    if (! in.openedOk())
        return false;
    Sha256 sha;
    juce::HeapBlock<char> buf (1 << 20);
    juce::int64 total = 0;
    for (;;)
    {
        if (cancel != nullptr && cancel->load())
            return false;
        const auto n = in.read (buf.get(), 1 << 20);
        if (n < 0)
            return false;
        if (n == 0)
            break;
        sha.update (buf.get(), (std::size_t) n);
        total += n;
    }
    hexOut = toHex (sha.finish());
    sizeOut = total;
    return true;
}

juce::String pythonStem (const juce::String& name)
{
    const auto dot = name.lastIndexOfChar ('.');
    return dot > 0 && dot < name.length() - 1 ? name.substring (0, dot) : name;
}

Bytes randomNonce()
{
    Bytes n (16);
#if JUCE_WINDOWS
    if (BCryptGenRandom (nullptr, n.data(), (ULONG) n.size(), BCRYPT_USE_SYSTEM_PREFERRED_RNG) != 0)
        throw std::runtime_error ("no system randomness");
#elif JUCE_MAC || JUCE_IOS
    arc4random_buf (n.data(), n.size());
#else
    std::random_device rd;
    for (auto& b : n)
        b = (std::uint8_t) rd();
#endif
    return n;
}

static bool writeAtomically (const juce::File& dest, const void* data, size_t size)
{
    const auto tmp = dest.getSiblingFile (dest.getFileName() + ".tmp");
    tmp.deleteFile();
    {
        juce::FileOutputStream out (tmp);
        if (! out.openedOk() || ! out.write (data, size))
            return false;
        out.flush();
        if (out.getStatus().failed())
            return false;
    }
    return tmp.moveFileTo (dest);
}

static void utcNow (juce::String& iso, juce::String& compact)
{
    const std::time_t t = std::time (nullptr);
    std::tm tm {};
#if JUCE_WINDOWS
    gmtime_s (&tm, &t);
#else
    gmtime_r (&t, &tm);
#endif
    char a[32], b[32];
    std::strftime (a, sizeof (a), "%Y-%m-%dT%H:%M:%SZ", &tm);
    std::strftime (b, sizeof (b), "%Y%m%d-%H%M%S", &tm);
    iso = a;
    compact = b;
}

// ------------------------------------------------------------------ stamp

StampOutcome stampFile (const juce::File& target, const StampOptions& o)
{
    StampOutcome r;
    r.target = target;
    auto progress = [&] (const juce::String& m) { if (o.progress) o.progress (m); };
    auto cancelled = [&] { return o.cancel != nullptr && o.cancel->load(); };

    if (! target.existsAsFile())
    {
        r.error = "Not found: " + target.getFullPathName();
        return r;
    }
    juce::String isoUtc, compactUtc;
    utcNow (isoUtc, compactUtc);
    r.createdUtc = isoUtc;

    progress ("Fingerprinting " + target.getFileName() + " ...");
    if (! hashFile (target, r.sha256, r.bytes, o.cancel))
    {
        r.error = cancelled() ? "Cancelled." : "Could not read " + target.getFileName() + ".";
        return r;
    }

    FileEntry entry { target.getFileName().toStdString(), (std::uint64_t) r.bytes, r.sha256.toStdString() };
    const auto manifest = buildFileManifest (entry, o.label.toStdString(), isoUtc.toStdString(), o.tool.toStdString());
    const auto receiptDigest = Sha256::of (manifest.data(), manifest.size());

    auto stamp = ots::startStamp (receiptDigest, o.fixedNonce.empty() ? randomNonce() : o.fixedNonce);
    const auto& tipMsg = stamp.tip->message();

    const auto calendars = o.calendars.isEmpty() ? defaultCalendars() : o.calendars;
    progress ("Sending a 32-byte fingerprint to " + juce::String (calendars.size())
              + " timestamp calendars (no audio is uploaded) ...");
    for (const auto& url : calendars)
    {
        if (cancelled())
        {
            r.error = "Cancelled.";
            return r;
        }
        Bytes answer;
        juce::String err;
        if (o.client->submit (url, tipMsg, answer, err))
        {
            try
            {
                ots::mergeCalendarResponse (*stamp.tip, answer);
                r.accepted.add (url);
                continue;
            }
            catch (const std::exception& e)
            {
                err = e.what();
            }
        }
        DBG ("calendar " << url << " did not answer (" << err << ")");
    }
    if (r.accepted.isEmpty())
    {
        r.error = "No timestamp calendar answered. Check the internet connection and try again.";
        return r;
    }

    const auto dir = target.getParentDirectory();
    r.receipt = dir.getChildFile (juce::String::fromUTF8 (
        receiptFileName (pythonStem (target.getFileName()).toStdString(), compactUtc.toStdString()).c_str()));
    r.proof = r.receipt.getSiblingFile (r.receipt.getFileName() + ".ots");
    const auto proofBytes = stamp.file.serialize();
    if (! writeAtomically (r.receipt, manifest.data(), manifest.size())
        || ! writeAtomically (r.proof, proofBytes.data(), proofBytes.size()))
    {
        r.error = "Could not write the receipt next to " + target.getFileName() + ".";
        return r;
    }
    r.ok = true;
    return r;
}
} // namespace sdna
