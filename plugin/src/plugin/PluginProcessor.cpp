#include "PluginProcessor.h"
#include "PluginEditor.h"

namespace sdna
{
SonicDnaProcessor::SonicDnaProcessor()
    : juce::AudioProcessor (BusesProperties()
                                .withInput ("Input", juce::AudioChannelSet::stereo(), true)
                                .withOutput ("Output", juce::AudioChannelSet::stereo(), true))
{
    status.detail = "Arm, play your song from the top, then press Stamp when it ends.";
    recorder.prepare (currentRate, 2);
}

SonicDnaProcessor::~SonicDnaProcessor()
{
    cancelStamp = true;
    recorder.stop();
    pool.removeAllJobs (true, 20000);
}

bool SonicDnaProcessor::isBusesLayoutSupported (const BusesLayout& layouts) const
{
    const auto& in = layouts.getMainInputChannelSet();
    const auto& out = layouts.getMainOutputChannelSet();
    if (in != out)
        return false;
    return out == juce::AudioChannelSet::mono() || out == juce::AudioChannelSet::stereo();
}

void SonicDnaProcessor::prepareToPlay (double sampleRate, int)
{
    const int channels = juce::jmax (1, getMainBusNumInputChannels());
    if (recorder.isRecording())
    {
        if (sampleRate == recorder.getSampleRate() && channels == recorder.getNumChannels())
            return; // same format: keep recording across the host's re-prepare
        // The host changed format mid-recording: keep what we have and let the user stamp it.
        recorder.stop();
        juce::File f;
        {
            const juce::ScopedLock sl (lock);
            f = recordingFile;
        }
        setStatus (Phase::failed, "The sample rate or channel count changed while recording. The part recorded so far "
                                  "is saved; press Retry to stamp it, or Arm to start again.", f);
    }
    currentRate = sampleRate;
    recorder.prepare (sampleRate, channels);
}

void SonicDnaProcessor::processBlock (juce::AudioBuffer<float>& buffer, juce::MidiBuffer&)
{
    // Pass-through: the buffer is never written, so the output is bit-identical to the input.
    bool playing = true; // no transport info (e.g. standalone): treat audio as playing
    if (auto* ph = getPlayHead())
        if (auto pos = ph->getPosition())
            playing = pos->getIsPlaying();
    hostPlaying.store (playing);
    if (playing && recorder.isRecording())
        recorder.push (buffer, buffer.getNumSamples(), isNonRealtime());
}

// ------------------------------------------------------------------ state

void SonicDnaProcessor::getStateInformation (juce::MemoryBlock& destData)
{
    juce::ValueTree state ("SonicDNA");
    state.setProperty ("label", getLabel(), nullptr);
    state.setProperty ("version", SONICDNA_VERSION_STRING, nullptr);
    if (auto xml = state.createXml())
        copyXmlToBinary (*xml, destData);
}

void SonicDnaProcessor::setStateInformation (const void* data, int sizeInBytes)
{
    if (auto xml = getXmlFromBinary (data, sizeInBytes))
    {
        const auto state = juce::ValueTree::fromXml (*xml);
        if (state.hasType ("SonicDNA"))
            setLabel (state.getProperty ("label").toString());
    }
}

// ------------------------------------------------------------------ Sonic DNA actions

juce::File SonicDnaProcessor::bouncesFolder()
{
    const auto overrideDir = juce::SystemStats::getEnvironmentVariable ("SONICDNA_BOUNCES_DIR", {});
    if (overrideDir.isNotEmpty())
        return juce::File (overrideDir);
    return juce::File::getSpecialLocation (juce::File::userDocumentsDirectory)
        .getChildFile ("Sonic DNA")
        .getChildFile ("Bounces");
}

juce::String SonicDnaProcessor::bounceFileName (const juce::String& label, juce::Time when)
{
    juce::String safe;
    bool lastWasSep = false;
    for (auto c : label.trim())
    {
        const bool ok = juce::CharacterFunctions::isLetterOrDigit (c) || c == ' ' || c == '-' || c == '_' || c == '.';
        if (ok && ! (c == '.' && safe.isEmpty()))
        {
            safe << juce::String::charToString (c);
            lastWasSep = false;
        }
        else if (! lastWasSep)
        {
            safe << "_";
            lastWasSep = true;
        }
    }
    safe = safe.trimCharactersAtStart ("_ .").trimCharactersAtEnd ("_ .").substring (0, 80);
    if (safe.isEmpty())
        safe = "Bounce";
    return safe + "-" + when.formatted ("%Y%m%d-%H%M%S") + ".wav";
}

juce::String SonicDnaProcessor::getLabel() const
{
    const juce::ScopedLock sl (lock);
    return label;
}

void SonicDnaProcessor::setLabel (const juce::String& l)
{
    const juce::ScopedLock sl (lock);
    label = l.substring (0, 200);
}

SonicDnaProcessor::Status SonicDnaProcessor::getStatus() const
{
    const juce::ScopedLock sl (lock);
    return status;
}

void SonicDnaProcessor::setStatus (Phase p, const juce::String& detail, const juce::File& file, const juce::File& receipt,
                                   int calendars)
{
    const juce::ScopedLock sl (lock);
    status.phase = p;
    status.detail = detail;
    status.file = file;
    status.receipt = receipt;
    status.calendars = calendars;
}

double SonicDnaProcessor::recordedSeconds() const
{
    const auto rate = recorder.getSampleRate();
    return rate > 0 ? (double) recorder.framesQueued() / rate : 0.0;
}

bool SonicDnaProcessor::arm()
{
    if (stampRunning.load() || recorder.isRecording())
        return false;
    const auto file = bouncesFolder().getNonexistentChildFile (
        bounceFileName (getLabel(), juce::Time::getCurrentTime()).upToLastOccurrenceOf (".wav", false, false), ".wav",
        false);
    juce::String error;
    if (! recorder.start (file, error))
    {
        setStatus (Phase::failed, "Could not start recording: " + error);
        return false;
    }
    {
        const juce::ScopedLock sl (lock);
        recordingFile = file;
    }
    setStatus (Phase::armed, "Recording to " + file.getFileName(), file);
    return true;
}

void SonicDnaProcessor::stampRecording()
{
    if (! recorder.isRecording())
        return;
    const auto frames = recorder.stop();
    const auto dropped = recorder.framesDropped();
    juce::File file;
    {
        const juce::ScopedLock sl (lock);
        file = recordingFile;
    }
    if (frames == 0)
    {
        file.deleteFile();
        setStatus (Phase::idle, "Nothing was recorded: the host never played while armed.");
        return;
    }
    startStampJob (file, getLabel(), dropped);
}

void SonicDnaProcessor::stampExisting (const juce::File& file)
{
    if (stampRunning.load() || recorder.isRecording())
        return;
    startStampJob (file, getLabel(), 0);
}

void SonicDnaProcessor::retry()
{
    const auto s = getStatus();
    if (s.phase == Phase::failed && s.file.existsAsFile())
        startStampJob (s.file, getLabel(), 0);
}

void SonicDnaProcessor::startStampJob (const juce::File& file, const juce::String& jobLabel, juce::int64 dropped)
{
    if (stampRunning.exchange (true))
        return;
    setStatus (Phase::stamping, "Fingerprinting " + file.getFileName() + " ...", file);
    const double rate = recorder.getSampleRate();
    pool.addJob ([this, file, jobLabel, dropped, rate] {
        StampOptions o;
        o.label = jobLabel;
        o.tool = tool;
        o.client = testClient != nullptr ? testClient : static_cast<CalendarClient*> (&http);
        o.cancel = &cancelStamp;
        o.progress = [this, file] (const juce::String& m) { setStatus (Phase::stamping, m, file); };
        const auto r = stampFile (file, o);
        if (r.ok)
        {
            juce::String detail = "Stamped " + file.getFileName() + ". Accepted by " + juce::String (r.accepted.size())
                                + " calendar(s). Bitcoin confirms it in 1-6 hours: add the receipt to the Sonic DNA app to track it.";
            if (dropped > 0)
                detail = "Warning: " + juce::String (1000.0 * (double) dropped / juce::jmax (1.0, rate), 0)
                       + " ms of audio could not be recorded, so this file is not a perfect copy of the bounce. " + detail;
            setStatus (Phase::waiting, detail, file, r.receipt, r.accepted.size());
        }
        else
        {
            setStatus (Phase::failed, r.error, file);
        }
        stampRunning = false;
    });
}

void SonicDnaProcessor::waitForStampForTesting (int timeoutMs)
{
    const auto end = juce::Time::getMillisecondCounter() + (juce::uint32) timeoutMs;
    while (stampRunning.load() && juce::Time::getMillisecondCounter() < end)
        juce::Thread::sleep (5);
}

juce::AudioProcessorEditor* SonicDnaProcessor::createEditor()
{
    return new SonicDnaEditor (*this);
}
} // namespace sdna

juce::AudioProcessor* JUCE_CALLTYPE createPluginFilter()
{
    return new sdna::SonicDnaProcessor();
}
