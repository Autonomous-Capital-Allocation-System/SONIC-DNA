// Records the audio passing through the plugin to a 32-bit float WAV.
//
// Audio thread: push() only copies into a preallocated lock-free FIFO (no allocation, no locks,
// no I/O). A writer thread drains the FIFO into the WAV. start()/stop() run on the message thread.
#pragma once

#include <juce_audio_formats/juce_audio_formats.h>

#include <atomic>

namespace sdna
{
class BounceRecorder : private juce::Thread
{
public:
    BounceRecorder();
    ~BounceRecorder() override;

    /** Allocates the FIFO (seconds of headroom at this rate). Not while recording. */
    void prepare (double sampleRate, int numChannels, double fifoSeconds = 8.0);

    /** Creates the WAV and begins accepting audio. Message thread. */
    bool start (const juce::File& wavFile, juce::String& error);

    /** Audio thread, real-time safe. waitForSpace: offline renders may block briefly for the writer
        instead of dropping audio (never set in real time). */
    void push (const juce::AudioBuffer<float>& buffer, int numSamples, bool waitForSpace) noexcept;

    /** Stops accepting audio, writes everything still queued and closes the file. Message/worker thread.
        Returns the number of sample frames written. */
    juce::int64 stop();

    bool isRecording() const noexcept { return recording.load(); }
    juce::int64 framesWritten() const noexcept { return written.load(); }
    juce::int64 framesQueued() const noexcept { return queuedTotal.load(); }
    juce::int64 framesDropped() const noexcept { return dropped.load(); }
    double getSampleRate() const noexcept { return rate; }
    int getNumChannels() const noexcept { return channels; }

private:
    void run() override;
    void drain();

    juce::AbstractFifo fifo { 1 };
    juce::AudioBuffer<float> fifoBuffer;
    double rate = 44100.0;
    int channels = 2;

    std::atomic<bool> recording { false };
    std::atomic<bool> audioInside { false };
    std::atomic<juce::int64> written { 0 }, queuedTotal { 0 }, dropped { 0 };

    juce::CriticalSection writerLock; // writer thread vs start/stop only, never the audio thread
    std::unique_ptr<juce::AudioFormatWriter> writer;

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR (BounceRecorder)
};
} // namespace sdna
