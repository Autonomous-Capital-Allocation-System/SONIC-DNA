#include "BounceRecorder.h"

namespace sdna
{
BounceRecorder::BounceRecorder() : juce::Thread ("Sonic DNA bounce writer")
{
}

BounceRecorder::~BounceRecorder()
{
    stop();
    stopThread (4000);
}

void BounceRecorder::prepare (double sampleRate, int numChannels, double fifoSeconds)
{
    if (recording.load())
        return;
    rate = sampleRate > 0 ? sampleRate : 44100.0;
    channels = juce::jmax (1, numChannels);
    const int capacity = juce::jmax (8192, (int) (rate * fifoSeconds));
    fifoBuffer.setSize (channels, capacity, false, true, false);
    fifo.setTotalSize (capacity);
    fifo.reset();
}

bool BounceRecorder::start (const juce::File& wavFile, juce::String& error)
{
    stop();
    if (! wavFile.getParentDirectory().createDirectory())
    {
        error = "Could not create " + wavFile.getParentDirectory().getFullPathName();
        return false;
    }
    auto stream = wavFile.createOutputStream();
    if (stream == nullptr)
    {
        error = "Could not create " + wavFile.getFullPathName();
        return false;
    }
    juce::WavAudioFormat wav;
    const auto options = juce::AudioFormatWriterOptions()
                             .withSampleRate (rate)
                             .withNumChannels (channels)
                             .withBitsPerSample (32)
                             .withSampleFormat (juce::AudioFormatWriterOptions::SampleFormat::floatingPoint);
    std::unique_ptr<juce::OutputStream> out (std::move (stream));
    auto w = wav.createWriterFor (out, options);
    if (w == nullptr)
    {
        error = "Could not open a WAV writer";
        return false;
    }
    {
        const juce::ScopedLock sl (writerLock);
        writer = std::move (w);
        fifo.reset();
    }
    written = 0;
    queuedTotal = 0;
    dropped = 0;
    recording = true;
    if (! isThreadRunning())
        startThread (juce::Thread::Priority::normal);
    return true;
}

void BounceRecorder::push (const juce::AudioBuffer<float>& buffer, int numSamples, bool waitForSpace) noexcept
{
    audioInside.store (true);
    if (recording.load() && numSamples > 0)
    {
        if (waitForSpace)
            for (int spins = 0; fifo.getFreeSpace() < numSamples && spins < 2000 && recording.load(); ++spins)
                juce::Thread::sleep (1); // offline render only: the host is not real time
        if (fifo.getFreeSpace() < numSamples)
        {
            dropped.fetch_add (numSamples);
        }
        else
        {
            const auto scope = fifo.write (numSamples);
            const int srcChannels = buffer.getNumChannels();
            for (int ch = 0; ch < channels; ++ch)
            {
                // Missing channels (a narrower bus than prepared) are recorded as silence.
                if (ch < srcChannels)
                {
                    if (scope.blockSize1 > 0)
                        fifoBuffer.copyFrom (ch, scope.startIndex1, buffer, ch, 0, scope.blockSize1);
                    if (scope.blockSize2 > 0)
                        fifoBuffer.copyFrom (ch, scope.startIndex2, buffer, ch, scope.blockSize1, scope.blockSize2);
                }
                else
                {
                    if (scope.blockSize1 > 0)
                        fifoBuffer.clear (ch, scope.startIndex1, scope.blockSize1);
                    if (scope.blockSize2 > 0)
                        fifoBuffer.clear (ch, scope.startIndex2, scope.blockSize2);
                }
            }
            queuedTotal.fetch_add (numSamples);
        }
    }
    audioInside.store (false);
}

void BounceRecorder::drain()
{
    const juce::ScopedLock sl (writerLock);
    for (;;)
    {
        const int ready = fifo.getNumReady();
        if (ready <= 0)
            return;
        const auto scope = fifo.read (ready);
        if (writer != nullptr)
        {
            if (scope.blockSize1 > 0)
                writer->writeFromAudioSampleBuffer (fifoBuffer, scope.startIndex1, scope.blockSize1);
            if (scope.blockSize2 > 0)
                writer->writeFromAudioSampleBuffer (fifoBuffer, scope.startIndex2, scope.blockSize2);
            written.fetch_add (ready);
        }
    }
}

void BounceRecorder::run()
{
    while (! threadShouldExit())
    {
        drain();
        wait (20);
    }
}

juce::int64 BounceRecorder::stop()
{
    recording.store (false);
    // A block that saw recording == true may still be copying: wait it out (seq_cst pairing with push()).
    for (int i = 0; audioInside.load() && i < 5000; ++i)
        juce::Thread::sleep (1);
    drain();
    const juce::ScopedLock sl (writerLock);
    if (writer != nullptr)
    {
        writer->flush();
        writer.reset(); // closes the file and finalises the WAV header
    }
    fifo.reset();
    return written.load();
}
} // namespace sdna
