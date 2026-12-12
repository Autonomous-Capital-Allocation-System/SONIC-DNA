#pragma once

// The plugin wears the skin chosen in the Sonic DNA app (Settings > Appearance), read from the
// app's settings.json. Same ten schemes as desktop/skins.py; "06" Founders VIP only shows when the
// shared ACAS Founders pass file is present (the app verifies the pass before it lets anyone pick it).

#include <juce_gui_basics/juce_gui_basics.h>

#include <array>
#include <cmath>

namespace sdna
{
struct Blob
{
    float x, y, r;
    juce::uint32 colour;
};

struct Skin
{
    const char* id;
    juce::uint32 c1, c2, c3, text, muted, base;
    std::array<Blob, 2> blobs; // r == 0: unused
    std::array<juce::uint32, 3> linear; // light skins: top-left, middle, bottom-right (0 = unused)
    bool light, founders;
    juce::uint32 buttonText;

    juce::Colour colour (juce::uint32 c) const { return juce::Colour (c); }
    juce::Colour glass() const { return founders ? juce::Colour (0x12ffdc96) : light ? juce::Colour (0x8cffffff) : juce::Colour (0x12ffffff); }
    juce::Colour edge() const { return founders ? juce::Colour (0x4dffd78c) : light ? juce::Colour (0xe6ffffff) : juce::Colour (0x29ffffff); }
    juce::Colour green() const { return juce::Colour (light ? 0xff11703f : 0xff7dffc4); }
    juce::Colour amber() const { return juce::Colour (light ? 0xff8a4f00 : 0xffffd08a); }
    juce::Colour red() const { return juce::Colour (light ? 0xffb8173f : 0xffff8fa3); }
};

inline const std::array<Skin, 10>& allSkins()
{
    static const std::array<Skin, 10> skins { {
        { "01", 0xff1fd3ea, 0xff3d8bf2, 0xff7a3cf0, 0xff16193a, 0xff4a5278, 0xffeef3fa, {}, { 0xffffffff, 0xffe4ecf7, 0xffefe6ff }, true, false, 0xffffffff },
        { "02", 0xff2ef2ff, 0xff5b7cff, 0xff9b4dff, 0xffeef3ff, 0xffa9b4d6, 0xff070b1a, { { { 0.2f, 0.1f, 0.55f, 0xff1b3a8a }, { 0.9f, 0.85f, 0.6f, 0xff5a1d9e } } }, {}, false, false, 0xffffffff },
        { "03", 0xff3cf5b0, 0xff22c7e8, 0xff8a5cff, 0xffeafff7, 0xffa6d8c8, 0xff04140f, { { { 0.15f, 0.1f, 0.55f, 0xff0f6b52 }, { 0.9f, 0.7f, 0.6f, 0xff3b2a8f } } }, {}, false, false, 0xff04140f },
        { "04", 0xffffb03b, 0xffff4f8b, 0xff9b3cff, 0xfffff1f6, 0xffe0b3cc, 0xff170824, { { { 0.8f, 0.1f, 0.55f, 0xff8a2a5a }, { 0.1f, 0.9f, 0.6f, 0xff4a1a8a } } }, {}, false, false, 0xff1a0710 },
        { "05", 0xffffffff, 0xff9fb0c4, 0xffe9f1ff, 0xfff2f6fb, 0xffb3bfcc, 0xff14181e, { { { 0.3f, 0.0f, 0.65f, 0xff3a4452 }, { 0, 0, 0, 0 } } }, {}, false, false, 0xff12161c },
        { "06", 0xfffff4c8, 0xfff0b94a, 0xffa86b12, 0xfffbe7b0, 0xffd8c391, 0xff0b0906, { { { 0.5f, 0.0f, 0.65f, 0xff5a3f10 }, { 1.0f, 1.0f, 0.6f, 0xff3a2508 } } }, {}, false, true, 0xff1a1205 },
        { "07", 0xff16193a, 0xff16193a, 0xff16193a, 0xff16193a, 0xff4f4a40, 0xfff3efe6, {}, { 0xfffbf8f1, 0xfff3efe5, 0xffece6d8 }, true, false, 0xffffffff },
        { "08", 0xffb8ff5a, 0xff2fe08a, 0xff14b8a6, 0xffe9fff2, 0xffa3d4b9, 0xff03120c, { { { 0.85f, 0.15f, 0.55f, 0xff145a3a }, { 0.1f, 0.85f, 0.6f, 0xff0a4a4a } } }, {}, false, false, 0xff03120c },
        { "09", 0xffc08bff, 0xff8a3cff, 0xffff4fd8, 0xfff7efff, 0xffc9b3e6, 0xff09051a, { { { 0.15f, 0.15f, 0.55f, 0xff4a1a9e }, { 0.85f, 0.85f, 0.6f, 0xff8a1a7a } } }, {}, false, false, 0xffffffff },
        { "10", 0xff0aa6d6, 0xff2563eb, 0xff4f46e5, 0xff0f1e3d, 0xff3f5276, 0xffe6f1fb, {}, { 0xfff2f9ff, 0xffd6e9fb, 0xffe3e6ff }, true, false, 0xffffffff },
    } };
    return skins;
}

inline const Skin& skinById (const juce::String& id)
{
    for (auto& s : allSkins())
        if (id == s.id)
            return s;
    return allSkins()[1]; // 02 Midnight glass
}

/** <user app data>: %APPDATA% on Windows, ~/Library/Application Support on macOS (same as the app). */
inline juce::File acasDataDir()
{
    auto base = juce::File::getSpecialLocation (juce::File::userApplicationDataDirectory);
#if JUCE_MAC
    base = base.getChildFile ("Application Support");
#endif
    return base.getChildFile ("ACAS Tools");
}

struct SkinChoice
{
    juce::String id = "02";
    bool reduceMotion = false;
};

/** The app's choice, resolved like desktop/skins.resolve(): unknown -> 02, VIP only with a Founders pass. */
inline SkinChoice readSkinChoice (const juce::File& settingsFile, const juce::File& foundersPass)
{
    SkinChoice c;
    const auto json = juce::JSON::parse (settingsFile);
    if (auto* o = json.getDynamicObject())
    {
        juce::String want = o->getProperty ("skin").toString();
        if (want.isEmpty() && (bool) o->getProperty ("founders_gold"))
            want = "06";
        c.reduceMotion = (bool) o->getProperty ("reduce_motion");
        const auto& s = skinById (want);
        if (want == s.id && (! s.founders || foundersPass.existsAsFile()))
            c.id = s.id;
    }
    return c;
}

inline SkinChoice readSkinChoice()
{
    const auto dir = acasDataDir();
    return readSkinChoice (dir.getChildFile ("Sonic DNA").getChildFile ("settings.json"),
                           dir.getChildFile ("Founders").getChildFile ("founders.acasperk"));
}

// ------------------------------------------------------------------ drawing

inline void paintSkinBackground (juce::Graphics& g, juce::Rectangle<float> r, const Skin& s)
{
    if (s.light)
    {
        juce::ColourGradient grad (juce::Colour (s.linear[0]), r.getTopLeft(), juce::Colour (s.linear[2]), r.getBottomRight(), false);
        grad.addColour (0.5, juce::Colour (s.linear[1]));
        g.setGradientFill (grad);
        g.fillRect (r);
        return;
    }
    g.setColour (juce::Colour (s.base));
    g.fillRect (r);
    const float span = juce::jmax (r.getWidth(), r.getHeight());
    for (auto& b : s.blobs)
    {
        if (b.r <= 0)
            continue;
        const juce::Point<float> c (r.getX() + b.x * r.getWidth(), r.getY() + b.y * r.getHeight());
        juce::ColourGradient grad (juce::Colour (b.colour), c, juce::Colour (b.colour).withAlpha (0.0f),
                                   c.translated (b.r * span, 0), true);
        g.setGradientFill (grad);
        g.fillRect (r);
    }
}

/** The helix + sound-wave mark on a 200 x 200 grid (same geometry as desktop/logo.py). */
inline void paintMark (juce::Graphics& g, juce::Rectangle<float> area, const Skin& s)
{
    const float side = juce::jmin (area.getWidth(), area.getHeight());
    const float k = side / 200.0f;
    const auto o = area.getCentre() - juce::Point<float> (side / 2, side / 2);
    auto P = [&] (float x, float y) { return juce::Point<float> (o.x + x * k, o.y + y * k); };
    constexpr float A = 27.0f, Y0 = 14.0f, Y1 = 186.0f, CX = 100.0f, T = (Y1 - Y0) / 3.0f;
    const float pi = juce::MathConstants<float>::pi;

    juce::ColourGradient grad (juce::Colour (s.c1), P (20, 60), juce::Colour (s.c3), P (180, 140), false);
    grad.addColour (0.5, juce::Colour (s.c2));
    g.setGradientFill (grad);
    const juce::PathStrokeType thick (9.5f * k, juce::PathStrokeType::curved, juce::PathStrokeType::rounded);

    juce::Path rungs;
    for (float y = Y0 + 7; y < Y1 - 4; y += 8.6f)
    {
        const float xa = CX + A * std::cos (pi * (y - Y0) / T), xb = 2 * CX - xa;
        if (std::abs (xa - xb) > 14)
            rungs.addLineSegment ({ P (juce::jmin (xa, xb) + 6, y), P (juce::jmax (xa, xb) - 6, y) }, 0);
    }
    g.setOpacity (0.85f);
    g.strokePath (rungs, juce::PathStrokeType (4.0f * k, juce::PathStrokeType::curved, juce::PathStrokeType::rounded));
    g.setOpacity (1.0f);
    for (float phase : { pi, 0.0f })
    {
        juce::Path strand;
        for (float y = Y0; y <= Y1 + 0.001f; y += 1.0f)
        {
            const auto p = P (CX + A * std::cos (pi * (y - Y0) / T + phase), y);
            if (y == Y0) strand.startNewSubPath (p); else strand.lineTo (p);
        }
        g.strokePath (strand, thick);
    }
    juce::Path bars;
    const float xs[] = { 62, 50, 39, 29 }, hs[] = { 86, 64, 46, 30 };
    for (int i = 0; i < 4; ++i)
        for (float x : { xs[i], 200 - xs[i] })
        {
            juce::Path bar;
            bar.startNewSubPath (P (x, 100 - hs[i] / 2));
            bar.lineTo (P (x, 100 + hs[i] / 2));
            bars.addPath (bar);
        }
    g.strokePath (bars, juce::PathStrokeType (6.0f * k, juce::PathStrokeType::curved, juce::PathStrokeType::rounded));
    for (float cx : { 20.0f, 180.0f })
        g.fillEllipse (juce::Rectangle<float> (6.8f * k, 6.8f * k).withCentre (P (cx, 100)));
}
} // namespace sdna
