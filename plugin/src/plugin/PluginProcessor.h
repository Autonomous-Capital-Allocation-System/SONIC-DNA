// Sonic DNA plugin: "Stamp this bounce". Audio passes through untouched (bit-exact, zero latency);
// when armed, the passing audio is recorded to a WAV and stamped on Bitcoin via OpenTimestamps.
#pragma once

#include "BounceRecorder.h"
#include "../stamp/Stamper.h"

#include <juce_audio_processors/juce_audio_processors.h>

#ifndef SONICDNA_VERSION_STRING
 #define SONICDNA_VERSION_STRING "0.0.0-dev"
#endif

namespace sdna
{
class SonicDnaProcessor : public juce::AudioProcessor
{
public:
    enum class Phase { idle, armed, stamping, waiting, failed };

    struct Status
    {
        Phase phase = Phase::idle;
        juce::String detail;
        juce::File file;    // the bounce / stamped file
        juce::File receipt; // set once stamped
        int calendars = 0;
    };

    SonicDnaProcessor();
    ~SonicDnaProcessor() override;

    // ---- AudioProcessor
    void prepareToPlay (double sampleRate, int samplesPerBlock) override;
    void releaseResources() override {}
    bool isBusesLayoutSupported (const BusesLayout& layouts) const override;
    void processBlock (juce::AudioBuffer<float>&, juce::MidiBuffer&) override;
    using juce::AudioProcessor::processBlock;

    juce::AudioProcessorEditor* createEditor() override;
    bool hasEditor() const override { return true; }
    const juce::String getName() const override { return "Sonic DNA"; }
    bool acceptsMidi() const override { return false; }
    bool producesMidi() const override { return false; }
    bool isMidiEffect() const override { return false; }
    double getTailLengthSeconds() const override { return 0.0; }
    int getNumPrograms() override { return 1; }
    int getCurrentProgram() override { return 0; }
    void setCurrentProgram (int) override {}
    const juce::String getProgramName (int) override { return {}; }
    void changeProgramName (int, const juce::String&) override {}
    void getStateInformation (juce::MemoryBlock& destData) override;
    void setStateInformation (const void* data, int sizeInBytes) override;

    // ---- Sonic DNA (message thread)
    /** Begin recording the passing audio to a new WAV. */
    bool arm();
    /** Finish the recording and stamp it (also what "disarm" does). */
    void stampRecording();
    /** Stamp an existing file (e.g. a bounce exported from the DAW). */
    void stampExisting (const juce::File& file);
    /** Stamp the last failed file again. */
    void retry();

    Status getStatus() const;
    juce::String getLabel() const;
    void setLabel (const juce::String& l);
    double recordedSeconds() const;
    bool isHostPlaying() const noexcept { return hostPlaying.load(); }
    juce::int64 droppedFrames() const noexcept { return recorder.framesDropped(); }

    /** <Documents>/Sonic DNA/Bounces (override: SONICDNA_BOUNCES_DIR, used by QA). */
    static juce::File bouncesFolder();
    /** "<label>-<YYYYMMDD-HHMMSS>.wav" with the label made file-system safe ("Bounce" if empty). */
    static juce::String bounceFileName (const juce::String& label, juce::Time when);

    /** Tests only: replace the HTTPS calendar client (must outlive the processor's stamps). */
    void setCalendarClientForTesting (CalendarClient* c) { testClient = c; }
    /** Blocks until no stamp is running (tests). */
    void waitForStampForTesting (int timeoutMs = 60000);

    static constexpr const char* tool = "sonicdna plugin " SONICDNA_VERSION_STRING;

private:
    void startStampJob (const juce::File& file, const juce::String& label, juce::int64 droppedFrames);
    void setStatus (Phase p, const juce::String& detail, const juce::File& file = {}, const juce::File& receipt = {},
                    int calendars = 0);

    BounceRecorder recorder;
    std::atomic<bool> hostPlaying { false };
    double currentRate = 44100.0;

    mutable juce::CriticalSection lock; // message thread + stamp worker; never taken on the audio thread
    Status status;
    juce::String label;
    juce::File recordingFile;

    std::atomic<bool> cancelStamp { false };
    std::atomic<bool> stampRunning { false };
    juce::ThreadPool pool { juce::ThreadPoolOptions{}.withNumberOfThreads (1).withThreadName ("Sonic DNA stamp") };
    HttpCalendarClient http { "sonicdna-plugin/" SONICDNA_VERSION_STRING };
    CalendarClient* testClient = nullptr;

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR (SonicDnaProcessor)
};
} // namespace sdna
