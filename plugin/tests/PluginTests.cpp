// Sonic DNA plugin tests (offline).
//   sonicdna_plugin_tests                      run everything
//   sonicdna_plugin_tests --screenshot DIR     also save editor PNGs into DIR
//
// 1. Core vs the Python engine: SHA-256, .ots bytes for fixed nonces + calendar answers, .ots round
//    trips (including a real Bitcoin-confirmed proof), receipt JSON bytes and receipt names
//    (tests/vectors/ots_vectors.json, written by tests/make_vectors.py from the Python engine).
// 2. The stamper end to end with the fake calendar.
// 3. The processor: bit-exact pass-through, the recorded WAV equals the audio that played, transport
//    stops are not recorded, the stamp lands next to the WAV.

#include "core/Ots.h"
#include "core/Receipt.h"
#include "plugin/PluginEditor.h"
#include "plugin/PluginProcessor.h"
#include "stamp/Stamper.h"

#include <juce_audio_utils/juce_audio_utils.h>

#include <cstdlib>
#include <cstring>
#include <iostream>

using namespace sdna;

static int passed = 0, failed = 0;
#define CHECK(cond)                                                                                  \
    do {                                                                                             \
        if (cond) ++passed;                                                                          \
        else { ++failed; std::cerr << "FAIL " << __FILE__ << ":" << __LINE__ << "  " #cond "\n"; } \
    } while (0)

static Bytes hexBytes (const juce::var& v)
{
    Bytes b;
    fromHex (v.toString().toStdString(), b);
    return b;
}
static std::string hexString (const juce::var& v)
{
    const auto b = hexBytes (v);
    return { b.begin(), b.end() };
}

static void setEnv (const char* k, const juce::String& v)
{
#if JUCE_WINDOWS
    _putenv_s (k, v.toRawUTF8());
#else
    setenv (k, v.toRawUTF8(), 1);
#endif
}

// ------------------------------------------------------------------ 1. vectors from the Python engine

static void testVectors()
{
    const juce::File file (SONICDNA_VECTORS_FILE);
    const auto v = juce::JSON::parse (file);
    CHECK (v.isObject());

    for (const auto& c : *v["sha256"].getArray())
        CHECK (toHex (Sha256::of (hexBytes (c["hex"]))) == c["sha256"].toString().toStdString());

    // Incremental hashing across odd chunk sizes == one shot.
    {
        Bytes data (10007);
        for (size_t i = 0; i < data.size(); ++i)
            data[i] = (std::uint8_t) (i * 31 + 7);
        Sha256 s;
        for (size_t i = 0; i < data.size();)
        {
            const auto n = std::min<size_t> (1 + (i % 97), data.size() - i);
            s.update (data.data() + i, n);
            i += n;
        }
        CHECK (s.finish() == Sha256::of (data));
    }

    int stamps = 0;
    for (const auto& c : *v["stamps"].getArray())
    {
        const auto digestBytes = hexBytes (c["digest"]);
        Digest d {};
        std::copy (digestBytes.begin(), digestBytes.end(), d.begin());
        auto s = ots::startStamp (d, hexBytes (c["nonce"]));
        int accepted = 0;
        for (const auto& r : *c["responses"].getArray())
        {
            if (r.isVoid() || r.isUndefined())
                continue;
            ots::mergeCalendarResponse (*s.tip, hexBytes (r));
            ++accepted;
        }
        CHECK (accepted == (int) c["accepted"]);
        const auto mine = s.file.serialize();
        const bool same = mine == hexBytes (c["ots"]);
        if (! same)
            std::cerr << "  stamp vector " << c["name"].toString() << "\n   got " << toHex (mine) << "\n  want "
                      << c["ots"].toString() << "\n";
        CHECK (same);
        ++stamps;
    }
    CHECK (stamps == 3);

    int roundtrips = 0;
    for (const auto& r : *v["roundtrip"].getArray())
    {
        const auto bytes = hexBytes (r);
        const auto f = ots::DetachedFile::deserialize (bytes);
        CHECK (f.serialize() == bytes);
        ++roundtrips;
    }
    CHECK (roundtrips >= 3);

    // The real demo proof carries a Bitcoin attestation.
    if (roundtrips == 4)
    {
        const auto f = ots::DetachedFile::deserialize (hexBytes (v["roundtrip"][3]));
        std::vector<std::pair<Bytes, ots::Attestation>> all;
        f.timestamp->allAttestations (all);
        bool btc = false;
        for (auto& [msg, a] : all)
            btc = btc || (a.isBitcoin() && a.height() == 979517 && msg.size() == 32);
        CHECK (btc);
    }

    int manifests = 0;
    for (const auto& m : *v["manifests"].getArray())
    {
        FileEntry e { hexString (m["name_hex"]), (std::uint64_t) (juce::int64) m["size"], m["sha256"].toString().toStdString() };
        const auto json = buildFileManifest (e, hexString (m["label_hex"]), m["created_utc"].toString().toStdString(),
                                             m["tool"].toString().toStdString());
        const bool same = json == hexString (m["json_hex"]);
        if (! same)
            std::cerr << "  manifest differs:\n" << json << "\n---\n" << hexString (m["json_hex"]) << "\n";
        CHECK (same);
        CHECK (toHex (Sha256::of (json.data(), json.size())) == m["receipt_sha256"].toString().toStdString());
        CHECK (safeStem (hexString (m["stem_hex"])) == hexString (m["safe_stem_hex"]));
        const auto name = juce::String::fromUTF8 (hexString (m["name_hex"]).c_str());
        CHECK (pythonStem (name).toStdString() == hexString (m["stem_hex"]));
        ++manifests;
    }
    CHECK (manifests == 4);

    // Malformed / hostile calendar answers are rejected and leave the tree untouched.
    {
        Digest d {};
        auto s = ots::startStamp (d, Bytes (16, 1));
        bool threw = false;
        try { ots::mergeCalendarResponse (*s.tip, { 0x00, 0x83 }); } catch (const ots::Error&) { threw = true; }
        CHECK (threw);
        threw = false;
        try { ots::mergeCalendarResponse (*s.tip, { 0x67, 0x00 }); } catch (const ots::Error&) { threw = true; } // keccak
        CHECK (threw);
        threw = false;
        try
        {
            auto bad = ots::Attestation::pending ("https://evil.example.com/?x=1");
            (void) bad;
        }
        catch (const ots::Error&) { threw = true; }
        CHECK (threw);
        CHECK (s.tip->getAttestations().empty());
    }
}

// ------------------------------------------------------------------ 2. stamper with the fake calendar

static void testStamper (const juce::File& tmp)
{
    const auto f = tmp.getChildFile ("Night Drive (master).wav");
    f.replaceWithText ("RIFF not really audio");
    FakeCalendarClient fake;
    StampOptions o;
    o.label = "first master";
    o.tool = "sonicdna plugin test";
    o.client = &fake;
    const auto r = stampFile (f, o);
    CHECK (r.ok);
    CHECK (r.accepted.size() == 4);
    CHECK (r.receipt.existsAsFile() && r.proof.existsAsFile());
    CHECK (r.receipt.getFileName().startsWith ("Night_Drive_master__"));
    CHECK (r.receipt.getFileName().endsWith (".sonicdna.json"));
    CHECK (r.proof.getFileName() == r.receipt.getFileName() + ".ots");
    CHECK (r.receipt.getParentDirectory() == f.getParentDirectory());

    juce::MemoryBlock receipt, proof;
    r.receipt.loadFileAsData (receipt);
    r.proof.loadFileAsData (proof);
    const auto receiptDigest = Sha256::of (receipt.getData(), receipt.getSize());
    const auto* pb = static_cast<const std::uint8_t*> (proof.getData());
    const auto dtf = ots::DetachedFile::deserialize (Bytes (pb, pb + proof.getSize()));
    CHECK (dtf.fileDigest == receiptDigest);
    // Only nonce-wrapped 32-byte digests went out, never the receipt digest or file content.
    CHECK (fake.submitted.size() == 4);
    for (const auto& s : fake.submitted)
        CHECK (s.size() == 32 && ! std::equal (s.begin(), s.end(), receiptDigest.begin()));

    const auto json = juce::JSON::parse (receipt.toString());
    CHECK (json["label"].toString() == "first master");
    CHECK (json["target"].toString() == f.getFileName());
    CHECK (json["files"][0]["sha256"].toString().toStdString() == toHex (Sha256::of ("RIFF not really audio", 21)));

    // No calendar answers -> no receipt written, a user-facing error.
    struct Down : CalendarClient
    {
        bool submit (const juce::String&, const Bytes&, Bytes&, juce::String& e) override { e = "down"; return false; }
    } down;
    const auto g = tmp.getChildFile ("other.wav");
    g.replaceWithText ("x");
    o.client = &down;
    const auto r2 = stampFile (g, o);
    CHECK (! r2.ok && r2.error.contains ("No timestamp calendar"));
    CHECK (tmp.findChildFiles (juce::File::findFiles, false, "other__*").isEmpty());
}

// ------------------------------------------------------------------ 3. processor

struct TestPlayHead : juce::AudioPlayHead
{
    bool playing = true;
    juce::Optional<PositionInfo> getPosition() const override
    {
        PositionInfo p;
        p.setIsPlaying (playing);
        return p;
    }
};

static void fillNoise (juce::AudioBuffer<float>& b, juce::Random& rng)
{
    for (int ch = 0; ch < b.getNumChannels(); ++ch)
        for (int i = 0; i < b.getNumSamples(); ++i)
        {
            float v = rng.nextFloat() * 2.0f - 1.0f;
            if (i == 3) v = 1.0e-40f;   // denormal
            if (i == 5) v = -0.0f;
            if (i == 7) v = 3.5f;       // over full scale
            b.setSample (ch, i, v);
        }
}

static bool sameBits (const juce::AudioBuffer<float>& a, const juce::AudioBuffer<float>& b)
{
    if (a.getNumChannels() != b.getNumChannels() || a.getNumSamples() != b.getNumSamples())
        return false;
    for (int ch = 0; ch < a.getNumChannels(); ++ch)
        if (std::memcmp (a.getReadPointer (ch), b.getReadPointer (ch), sizeof (float) * (size_t) a.getNumSamples()) != 0)
            return false;
    return true;
}

static void testProcessor (const juce::File& tmp, int channels, double rate, const juce::File& shotDir)
{
    setEnv ("SONICDNA_BOUNCES_DIR", tmp.getChildFile ("Bounces").getFullPathName());
    SonicDnaProcessor p;
    FakeCalendarClient fake;
    p.setCalendarClientForTesting (&fake);
    const auto set = channels == 1 ? juce::AudioChannelSet::mono() : juce::AudioChannelSet::stereo();
    juce::AudioProcessor::BusesLayout layout;
    layout.inputBuses.add (set);
    layout.outputBuses.add (set);
    CHECK (p.setBusesLayout (layout));
    CHECK (p.getLatencySamples() == 0);
    TestPlayHead head;
    p.setPlayHead (&head);
    const int block = 480;
    p.setRateAndBufferSizeDetails (rate, block);
    p.prepareToPlay (rate, block);
    p.setLabel ("Test \"mix\" / v1");

    juce::Random rng (1234 + channels);
    juce::MidiBuffer midi;
    juce::AudioBuffer<float> recordedRef (channels, 0);
    int recordedFrames = 0;
    std::vector<juce::AudioBuffer<float>> played;

    auto run = [&] (int blocks, bool playing, bool expectRecorded) {
        head.playing = playing;
        for (int i = 0; i < blocks; ++i)
        {
            const int n = block - (i % 3) * 17; // varying block sizes
            juce::AudioBuffer<float> in (channels, n);
            fillNoise (in, rng);
            juce::AudioBuffer<float> io;
            io.makeCopyOf (in);
            p.processBlock (io, midi);
            CHECK (sameBits (in, io)); // bit-exact pass-through, armed or not
            if (expectRecorded)
            {
                played.push_back (in);
                recordedFrames += n;
            }
        }
    };

    run (20, true, false); // not armed: nothing recorded
    CHECK (p.arm());
    CHECK (p.getStatus().phase == SonicDnaProcessor::Phase::armed);
    const auto wav = p.getStatus().file;
    CHECK (wav.getParentDirectory() == tmp.getChildFile ("Bounces"));
    CHECK (wav.getFileName().startsWith ("Test _mix_ _ v1-") && wav.hasFileExtension ("wav"));
    run (150, true, true);
    run (30, false, false); // transport stopped: not recorded
    run (120, true, true);

    std::unique_ptr<SonicDnaEditor> editor;
    if (shotDir != juce::File())
    {
        editor.reset (dynamic_cast<SonicDnaEditor*> (p.createEditor()));
        editor->refresh();
        shotDir.createDirectory();
        juce::PNGImageFormat png;
        juce::FileOutputStream out (shotDir.getChildFile ("plugin-recording.png"));
        out.setPosition (0);
        out.truncate();
        png.writeImageToStream (editor->createComponentSnapshot (editor->getLocalBounds(), true, 2.0f), out);
    }

    p.stampRecording();
    p.waitForStampForTesting();
    const auto s = p.getStatus();
    CHECK (s.phase == SonicDnaProcessor::Phase::waiting);
    CHECK (s.calendars == 4);
    CHECK (s.receipt.existsAsFile());
    CHECK (s.receipt.getSiblingFile (s.receipt.getFileName() + ".ots").existsAsFile());
    CHECK (p.droppedFrames() == 0);

    // The WAV is 32-bit float at the host rate/channels and holds exactly the audio that played.
    juce::WavAudioFormat fmt;
    std::unique_ptr<juce::AudioFormatReader> reader (fmt.createReaderFor (wav.createInputStream().release(), true));
    CHECK (reader != nullptr);
    if (reader != nullptr)
    {
        CHECK (reader->usesFloatingPointData && reader->bitsPerSample == 32);
        CHECK ((int) reader->numChannels == channels && reader->sampleRate == rate);
        CHECK ((int) reader->lengthInSamples == recordedFrames);
        juce::AudioBuffer<float> all (channels, recordedFrames);
        reader->read (&all, 0, recordedFrames, 0, true, channels > 1);
        juce::AudioBuffer<float> ref (channels, recordedFrames);
        int pos = 0;
        for (auto& b : played)
        {
            for (int ch = 0; ch < channels; ++ch)
                ref.copyFrom (ch, pos, b, ch, 0, b.getNumSamples());
            pos += b.getNumSamples();
        }
        CHECK (sameBits (all, ref));
    }

    if (editor != nullptr)
    {
        editor->refresh();
        juce::PNGImageFormat png;
        juce::FileOutputStream out (shotDir.getChildFile ("plugin-stamped.png"));
        out.setPosition (0);
        out.truncate();
        png.writeImageToStream (editor->createComponentSnapshot (editor->getLocalBounds(), true, 2.0f), out);
        editor.reset();
    }

    // Arm + stamp with no playback: no empty WAV left behind.
    head.playing = false;
    CHECK (p.arm());
    const auto empty = p.getStatus().file;
    run (5, false, false);
    p.stampRecording();
    CHECK (p.getStatus().phase == SonicDnaProcessor::Phase::idle);
    CHECK (! empty.existsAsFile());

    // State round trip keeps the label.
    juce::MemoryBlock state;
    p.getStateInformation (state);
    SonicDnaProcessor q;
    q.setStateInformation (state.getData(), (int) state.getSize());
    CHECK (q.getLabel() == "Test \"mix\" / v1");
    p.setPlayHead (nullptr);
}

static void testNames()
{
    const auto t = juce::Time (2026, 11, 11, 9, 5, 7, 0, true);
    CHECK (SonicDnaProcessor::bounceFileName ("", t) == "Bounce-20261211-090507.wav");
    CHECK (SonicDnaProcessor::bounceFileName ("  Midnight Drive - v2 ", t) == "Midnight Drive - v2-20261211-090507.wav");
    CHECK (SonicDnaProcessor::bounceFileName ("a/b\\c:d*?", t) == "a_b_c_d-20261211-090507.wav");
    CHECK (SonicDnaProcessor::bounceFileName ("..", t) == "Bounce-20261211-090507.wav");
}

static void testSkinChoice (const juce::File& tmp)
{
    const auto settings = tmp.getChildFile ("settings.json"), pass = tmp.getChildFile ("founders.acasperk");
    CHECK (readSkinChoice (settings, pass).id == "02"); // no app settings yet: the default
    settings.replaceWithText (R"({"skin": "09", "reduce_motion": true})");
    CHECK (readSkinChoice (settings, pass).id == "09" && readSkinChoice (settings, pass).reduceMotion);
    settings.replaceWithText (R"({"skin": "nope"})");
    CHECK (readSkinChoice (settings, pass).id == "02");
    settings.replaceWithText (R"({"skin": "06"})");
    CHECK (readSkinChoice (settings, pass).id == "02"); // VIP needs the Founders pass
    settings.replaceWithText (R"({"founders_gold": true})");
    pass.replaceWithText ("token");
    CHECK (readSkinChoice (settings, pass).id == "06"); // 0.2.x gold setting -> VIP skin
    CHECK (allSkins().size() == 10 && skinById ("10").light && skinById ("06").founders);
}

static void saveSkinShots (const juce::File& shotDir)
{
    // One editor PNG per skin: lets a reviewer check every look without a DAW.
    SonicDnaProcessor p;
    p.prepareToPlay (48000.0, 512);
    for (auto& s : allSkins())
    {
        std::unique_ptr<SonicDnaEditor> editor (dynamic_cast<SonicDnaEditor*> (p.createEditor()));
        editor->setSkinForTesting (s);
        juce::PNGImageFormat png;
        juce::FileOutputStream out (shotDir.getChildFile (juce::String ("plugin-skin-") + s.id + ".png"));
        out.setPosition (0);
        out.truncate();
        png.writeImageToStream (editor->createComponentSnapshot (editor->getLocalBounds(), true, 2.0f), out);
    }
}

int main (int argc, char** argv)
{
    juce::ScopedJuceInitialiser_GUI gui;
    juce::File shotDir;
    for (int i = 1; i + 1 < argc; ++i)
        if (std::strcmp (argv[i], "--screenshot") == 0)
            shotDir = juce::File (juce::String::fromUTF8 (argv[i + 1]));

    const auto tmp = juce::File::getSpecialLocation (juce::File::tempDirectory)
                         .getChildFile ("sonicdna-plugin-tests-" + juce::String::toHexString (juce::Random::getSystemRandom().nextInt64()));
    tmp.createDirectory();

    try
    {
        testVectors();
        testStamper (tmp);
        testNames();
        testSkinChoice (tmp);
        testProcessor (tmp.getChildFile ("stereo"), 2, 48000.0, shotDir);
        testProcessor (tmp.getChildFile ("mono"), 1, 44100.0, {});
        if (shotDir != juce::File())
            saveSkinShots (shotDir);
    }
    catch (const std::exception& e)
    {
        ++failed;
        std::cerr << "FAIL exception: " << e.what() << "\n";
    }
    tmp.deleteRecursively();
    std::cout << passed << " checks passed, " << failed << " failed\n";
    return failed == 0 ? 0 : 1;
}
