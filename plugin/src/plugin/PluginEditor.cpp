#include "PluginEditor.h"

namespace sdna
{
// ------------------------------------------------------------------ look and feel

SonicLookAndFeel::SonicLookAndFeel() { setSkin (*skin); }

void SonicLookAndFeel::setSkin (const Skin& s)
{
    skin = &s;
    const juce::Colour text (s.text);
    setColour (juce::TextButton::textColourOffId, text);
    setColour (juce::TextButton::textColourOnId, text);
    setColour (juce::TextEditor::textColourId, text);
    setColour (juce::TextEditor::highlightColourId, juce::Colour (s.c2).withAlpha (0.35f));
    setColour (juce::TextEditor::highlightedTextColourId, text);
    setColour (juce::CaretComponent::caretColourId, juce::Colour (s.c1));
    setColour (juce::ResizableWindow::backgroundColourId, juce::Colour (s.base));
}

void SonicLookAndFeel::drawButtonBackground (juce::Graphics& g, juce::Button& b, const juce::Colour&, bool highlighted,
                                             bool down)
{
    const auto& s = *skin;
    auto r = b.getLocalBounds().toFloat().reduced (0.5f);
    const float radius = 12.0f;
    const bool primary = b.getProperties()["primary"];
    const bool armed = b.getProperties()["armed"];
    if (! b.isEnabled())
    {
        g.setColour (s.glass());
        g.fillRoundedRectangle (r, radius);
        return;
    }
    if (primary)
    {
        if (armed) // recording: always red/amber so it reads as "live" in every skin
        {
            juce::ColourGradient grad (juce::Colour (0xffd8314f), r.getX(), 0, juce::Colour (0xffffb347), r.getRight(), 0, false);
            g.setGradientFill (grad);
        }
        else if (s.founders) // VIP foil
        {
            juce::ColourGradient grad (juce::Colour (0xffa86b12), r.getX(), 0, juce::Colour (0xffa86b12), r.getRight(), 0, false);
            grad.addColour (0.35, juce::Colour (0xfff0b94a));
            grad.addColour (0.5, juce::Colour (0xfffff4c8));
            grad.addColour (0.65, juce::Colour (0xfff0b94a));
            g.setGradientFill (grad);
        }
        else
        {
            juce::ColourGradient grad (juce::Colour (s.c1), r.getX(), 0, juce::Colour (s.c3), r.getRight(), 0, false);
            grad.addColour (0.5, juce::Colour (s.c2));
            g.setGradientFill (grad);
        }
        g.fillRoundedRectangle (r, radius);
        if (highlighted || down)
        {
            g.setColour (juce::Colours::white.withAlpha (down ? 0.18f : 0.10f));
            g.fillRoundedRectangle (r, radius);
        }
        return;
    }
    g.setColour (down ? juce::Colour (s.c2).withAlpha (0.3f) : highlighted ? s.glass().brighter (0.2f).withMultipliedAlpha (1.6f) : s.glass());
    g.fillRoundedRectangle (r, radius);
    g.setColour (highlighted ? juce::Colour (s.c2) : s.edge());
    g.drawRoundedRectangle (r, radius, 1.0f);
}

juce::Font SonicLookAndFeel::getTextButtonFont (juce::TextButton& b, int h)
{
    const bool primary = b.getProperties()["primary"];
    return juce::Font (juce::FontOptions (primary ? juce::jmin (16.0f, h * 0.36f) : juce::jmin (13.5f, h * 0.42f),
                                          primary ? juce::Font::bold : juce::Font::plain));
}

void SonicLookAndFeel::fillTextEditorBackground (juce::Graphics& g, int w, int h, juce::TextEditor&)
{
    g.setColour (skin->light ? juce::Colour (0xc0ffffff) : juce::Colour (0x47000000));
    g.fillRoundedRectangle (0.5f, 0.5f, (float) w - 1.0f, (float) h - 1.0f, 11.0f);
}

void SonicLookAndFeel::drawTextEditorOutline (juce::Graphics& g, int w, int h, juce::TextEditor& e)
{
    g.setColour (e.hasKeyboardFocus (true) ? juce::Colour (skin->c1) : skin->edge());
    g.drawRoundedRectangle (0.5f, 0.5f, (float) w - 1.0f, (float) h - 1.0f, 11.0f, 1.0f);
}

// ------------------------------------------------------------------ editor

SonicDnaEditor::SonicDnaEditor (SonicDnaProcessor& p) : juce::AudioProcessorEditor (p), proc (p)
{
    setLookAndFeel (&lnf);
    labelEditor.setFont (juce::Font (juce::FontOptions (14.0f)));
    labelEditor.setIndents (12, 8);
    labelEditor.setText (proc.getLabel(), false);
    labelEditor.onTextChange = [this] { proc.setLabel (labelEditor.getText()); };
    addAndMakeVisible (labelEditor);

    mainButton.getProperties().set ("primary", true);
    mainButton.onClick = [this] { mainButtonClicked(); };
    fileButton.onClick = [this] { chooseFile(); };
    folderButton.onClick = [this] { showInFolder(); };
    retryButton.onClick = [this] { proc.retry(); refresh(); };
    fileButton.setTooltip ("Stamp a bounce you already exported");
    for (auto* b : { &mainButton, &fileButton, &folderButton, &retryButton })
        addAndMakeVisible (b);

    loadSkin (true);
    setSize (480, 380);
    refresh();
    startTimerHz (30);
}

void SonicDnaEditor::setSkinForTesting (const Skin& s)
{
    stopTimer();
    applySkin (s, true);
    refresh();
}

void SonicDnaEditor::loadSkin (bool force)
{
    const auto settings = acasDataDir().getChildFile ("Sonic DNA").getChildFile ("settings.json");
    const auto stamp = settings.getLastModificationTime();
    if (! force && stamp == settingsStamp)
        return;
    settingsStamp = stamp;
    const auto choice = readSkinChoice();
    applySkin (skinById (choice.id), choice.reduceMotion);
}

void SonicDnaEditor::applySkin (const Skin& s, bool noMotion)
{
    skin = &s;
    reduceMotion = noMotion;
    lnf.setSkin (*skin);
    labelEditor.setTextToShowWhenEmpty ("Label (optional), e.g. Midnight Drive, master v2", juce::Colour (skin->muted));
    labelEditor.applyColourToAllText (juce::Colour (skin->text));
    for (auto* b : { &fileButton, &folderButton, &retryButton })
    {
        b->setColour (juce::TextButton::textColourOffId, juce::Colour (skin->text));
        b->setColour (juce::TextButton::textColourOnId, juce::Colour (skin->text));
    }
    mainButton.setColour (juce::TextButton::textColourOffId, juce::Colour (skin->buttonText));
    mainButton.setColour (juce::TextButton::textColourOnId, juce::Colour (skin->buttonText));
    statusColour = juce::Colour (skin->muted);
    headline.clear(); // force the status card to repaint in the new colours
    repaint();
}

void SonicDnaEditor::timerCallback()
{
    if (++ticks % 3 == 0)
        refresh(); // 10x a second
    if (ticks % 60 == 0)
        loadSkin (false); // follow skin changes made in the app, every 2 s
    if (skin->founders && ! reduceMotion)
        repaint(); // VIP shimmer + sparkles
}

SonicDnaEditor::~SonicDnaEditor()
{
    stopTimer();
    setLookAndFeel (nullptr);
}

void SonicDnaEditor::refresh()
{
    const auto s = proc.getStatus();
    using P = SonicDnaProcessor::Phase;
    const bool armed = s.phase == P::armed;
    const bool busy = s.phase == P::stamping;

    mainButton.setButtonText (armed ? "Stamp this bounce" : "Arm");
    mainButton.getProperties().set ("armed", armed);
    mainButton.setEnabled (! busy);
    mainButton.setTooltip (armed ? "Finish the recording and timestamp it on Bitcoin"
                                 : "Record what plays through this plugin, then stamp it");
    fileButton.setEnabled (! busy && ! armed);
    folderButton.setEnabled (s.file != juce::File() || SonicDnaProcessor::bouncesFolder().isDirectory());
    retryButton.setVisible (s.phase == P::failed && s.file.existsAsFile());
    labelEditor.setReadOnly (busy);

    juce::String h, d = s.detail;
    juce::Colour c (skin->muted);
    switch (s.phase)
    {
        case P::idle: h = "Ready"; break;
        case P::armed:
        {
            const auto secs = (int) proc.recordedSeconds();
            const auto time = juce::String (secs / 60) + ":" + juce::String (secs % 60).paddedLeft ('0', 2);
            h = proc.isHostPlaying() ? "Recording  " + time : "Armed, waiting for playback  " + time;
            c = proc.isHostPlaying() ? skin->red() : skin->amber();
            if (proc.droppedFrames() > 0)
                d = "Warning: the disk could not keep up, some audio was not recorded. " + d;
            break;
        }
        case P::stamping: h = "Stamping"; c = juce::Colour (skin->c2); break;
        case P::waiting: h = "Waiting for Bitcoin"; c = skin->amber(); break;
        case P::failed: h = "Stamp failed"; c = skin->red(); break;
    }
    if (h != headline || d != detail || c != statusColour)
    {
        headline = h;
        detail = d;
        statusColour = c;
        repaint (statusArea);
    }
    mainButton.repaint();
}

void SonicDnaEditor::mainButtonClicked()
{
    if (proc.getStatus().phase == SonicDnaProcessor::Phase::armed)
        proc.stampRecording();
    else
        proc.arm();
    refresh();
}

void SonicDnaEditor::chooseFile()
{
    chooser = std::make_unique<juce::FileChooser> ("Stamp a bounce", SonicDnaProcessor::bouncesFolder().isDirectory()
                                                                         ? SonicDnaProcessor::bouncesFolder()
                                                                         : juce::File::getSpecialLocation (juce::File::userDocumentsDirectory),
                                                   "*.wav;*.aif;*.aiff;*.flac;*.mp3;*.ogg;*.m4a;*");
    chooser->launchAsync (juce::FileBrowserComponent::openMode | juce::FileBrowserComponent::canSelectFiles,
                          [this] (const juce::FileChooser& fc) {
                              const auto f = fc.getResult();
                              if (f.existsAsFile())
                              {
                                  proc.stampExisting (f);
                                  refresh();
                              }
                          });
}

void SonicDnaEditor::showInFolder()
{
    const auto s = proc.getStatus();
    if (s.receipt.existsAsFile())
        s.receipt.revealToUser();
    else if (s.file.existsAsFile())
        s.file.revealToUser();
    else
    {
        const auto dir = SonicDnaProcessor::bouncesFolder();
        dir.createDirectory();
        dir.startAsProcess();
    }
}

void SonicDnaEditor::paint (juce::Graphics& g)
{
    const auto& s = *skin;
    paintSkinBackground (g, getLocalBounds().toFloat(), s);
    paintMark (g, juce::Rectangle<float> (16, 12, 56, 56), s);

    g.setColour (juce::Colour (s.text));
    g.setFont (juce::Font (juce::FontOptions (21.0f, juce::Font::bold)).withExtraKerningFactor (0.22f));
    g.drawText ("SONIC DNA", 82, 16, 300, 26, juce::Justification::centredLeft);
    g.setColour (juce::Colour (s.muted));
    g.setFont (juce::Font (juce::FontOptions (12.5f)));
    g.drawText ("Stamp this bounce  |  proof it existed, anchored in Bitcoin", 82, 42, 390, 18,
                juce::Justification::centredLeft);

    auto glass = [&] (juce::Rectangle<int> area, float radius) {
        auto r = area.toFloat();
        g.setColour (s.glass());
        g.fillRoundedRectangle (r, radius);
        g.setColour (s.edge());
        g.drawRoundedRectangle (r.reduced (0.5f), radius, 1.0f);
    };
    glass (stampPanel, 20.0f);
    glass (statusArea, 16.0f);

    auto inner = statusArea.reduced (16, 12);
    auto top = inner.removeFromTop (22);
    g.setColour (statusColour);
    g.fillEllipse (top.removeFromLeft (10).withSizeKeepingCentre (10, 10).toFloat());
    top.removeFromLeft (8);
    g.setColour (juce::Colour (s.text));
    g.setFont (juce::Font (juce::FontOptions (15.0f, juce::Font::bold)));
    g.drawText (headline, top, juce::Justification::centredLeft);
    g.setColour (juce::Colour (s.muted));
    g.setFont (juce::Font (juce::FontOptions (12.5f)));
    g.drawFittedText (detail, inner.withTrimmedTop (4), juce::Justification::topLeft, 4, 0.9f);

    g.setColour (juce::Colour (s.muted));
    g.setFont (juce::Font (juce::FontOptions (11.0f)));
    g.drawFittedText ("Only a 32-byte fingerprint leaves this computer, never the audio. "
                      "Proves when these exact bytes existed, not who made them.",
                      getLocalBounds().removeFromBottom (40).reduced (18, 4), juce::Justification::centred, 2);
}

void SonicDnaEditor::paintOverChildren (juce::Graphics& g)
{
    if (! skin->founders || reduceMotion)
        return;
    // Founders VIP: a light sweep every 6 s and three twinkles (same rhythm as the app).
    const double t = std::fmod (juce::Time::getMillisecondCounterHiRes(), 6000.0);
    const float w = (float) getWidth(), h = (float) getHeight();
    if (t < 1800.0)
    {
        const float x = -0.5f * w + (float) (t / 1800.0) * 2.0f * w, band = 0.28f * w;
        juce::ColourGradient grad (juce::Colour (0x00fff0c8), x - band, 0, juce::Colour (0x00fff0c8), x + band, h * 0.25f, false);
        grad.addColour (0.5, juce::Colour (0x2efff0c8));
        g.setGradientFill (grad);
        g.fillRect (getLocalBounds());
    }
    const float sparks[3][3] = { { 0.93f, 0.06f, 0.0f }, { 0.05f, 0.5f, 0.35f }, { 0.96f, 0.62f, 0.7f } };
    for (auto& sp : sparks)
    {
        const double phase = std::fmod (t / 2600.0 + sp[2], 1.0);
        const float a = (float) std::sin (phase * juce::MathConstants<double>::pi);
        const float r = (1.5f + 2.0f * a) * 3.0f;
        const juce::Point<float> c (sp[0] * w, sp[1] * h);
        juce::ColourGradient grad (juce::Colour (0xfffff4c8).withAlpha (0.9f * a), c, juce::Colour (0x00fff4c8), c.translated (r, 0), true);
        g.setGradientFill (grad);
        g.fillEllipse (juce::Rectangle<float> (2 * r, 2 * r).withCentre (c));
    }
}

void SonicDnaEditor::resized()
{
    auto r = getLocalBounds().reduced (18, 0);
    r.removeFromTop (80);
    stampPanel = r.removeFromTop (14 + 36 + 10 + 48 + 10 + 36 + 14);
    auto p = stampPanel.reduced (14, 14);
    labelEditor.setBounds (p.removeFromTop (36));
    p.removeFromTop (10);
    mainButton.setBounds (p.removeFromTop (48));
    p.removeFromTop (10);
    auto row = p.removeFromTop (36);
    const int w = (row.getWidth() - 16) / 3;
    fileButton.setBounds (row.removeFromLeft (w));
    row.removeFromLeft (8);
    folderButton.setBounds (row.removeFromLeft (w));
    row.removeFromLeft (8);
    retryButton.setBounds (row);
    r.removeFromTop (12);
    statusArea = r.removeFromTop (r.getHeight() - 40);
}
} // namespace sdna
