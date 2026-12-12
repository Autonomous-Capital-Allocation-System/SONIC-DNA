// Sonic DNA stamper: fingerprint one file, ask the OpenTimestamps calendars to timestamp it and
// write <stem>__<utc>.sonicdna.json + .ots next to it, in exactly the Python engine's format.
// Only a nonce-wrapped 32-byte digest leaves the machine. Never call from the audio thread.
#pragma once

#include "../core/Ots.h"
#include "../core/Receipt.h"

#include <juce_core/juce_core.h>

#include <atomic>
#include <functional>

namespace sdna
{
/** Same defaults as sonicdna.DEFAULT_CALENDARS (and the official ots client). */
juce::StringArray defaultCalendars();

class CalendarClient
{
public:
    virtual ~CalendarClient() = default;
    /** POST the 32-byte digest to <url>/digest. Returns true and the raw answer on HTTP 200. */
    virtual bool submit (const juce::String& url, const Bytes& digest, Bytes& response, juce::String& error) = 0;
};

/** The real calendars over HTTPS (JUCE's native HTTP stack: WinINet / NSURLSession). */
class HttpCalendarClient : public CalendarClient
{
public:
    explicit HttpCalendarClient (juce::String userAgent, int timeoutMs = 15000)
        : agent (std::move (userAgent)), timeout (timeoutMs) {}
    bool submit (const juce::String& url, const Bytes& digest, Bytes& response, juce::String& error) override;

private:
    juce::String agent;
    int timeout;
};

/** Offline stand-in, identical to tests/test_sonicdna.py FakeCalendar: answers every digest with
    one pending attestation for alice.btc.calendar.opentimestamps.org. */
class FakeCalendarClient : public CalendarClient
{
public:
    bool submit (const juce::String& url, const Bytes& digest, Bytes& response, juce::String& error) override;
    std::vector<Bytes> submitted;
};

struct StampOutcome
{
    bool ok = false;
    juce::String error;          // safe to show to a user
    juce::File target, receipt, proof;
    juce::StringArray accepted;  // calendars that answered
    juce::String createdUtc;
    juce::String sha256;
    juce::int64 bytes = 0;
};

struct StampOptions
{
    juce::String label;
    juce::String tool;                   // receipt "tool" field
    juce::StringArray calendars;         // empty = defaultCalendars()
    CalendarClient* client = nullptr;    // required
    std::function<void (const juce::String&)> progress;
    const std::atomic<bool>* cancel = nullptr;
    Bytes fixedNonce;                    // tests only; empty = 16 random bytes from the OS
};

/** Streams the file through SHA-256. Returns false if it can't be read. */
bool hashFile (const juce::File& f, juce::String& hexOut, juce::int64& sizeOut, const std::atomic<bool>* cancel = nullptr);

/** Python Path.stem: the name without its last suffix (".hidden" keeps its name). */
juce::String pythonStem (const juce::String& fileName);

/** 16 bytes from the OS CSPRNG. */
Bytes randomNonce();

StampOutcome stampFile (const juce::File& target, const StampOptions& options);
} // namespace sdna
