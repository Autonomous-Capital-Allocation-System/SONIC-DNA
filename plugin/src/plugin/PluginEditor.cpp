#include "PluginEditor.h"

#include "SonicDnaAssets.h"

namespace sdna
{
// ------------------------------------------------------------------ look and feel

SonicLookAndFeel::SonicLookAndFeel()
{
    setColour (juce::TextButton::textColourOffId, colours::text);
    setColour (juce::TextButton::textColourOnId, colours::text);
    setColour (juce::TextEditor::textColourId, colours::text);
    setColour (juce::TextEditor::highlightColourId, juce::Colour (0xff163a3a));
    setColour (juce::TextEditor::highlightedTextColourId, colours::text);
    setColour (juce::CaretComponent::caretColourId, colours::accent);
    setColour (juce::ResizableWindow::backgroundColourId, colours::background);
}

void SonicLookAndFeel::drawButtonBackground (juce::Graphics& g, juce::Button& b, const juce::Colour&, bool highlighted,
                                             bool down)
{
    auto r = b.getLocalBounds().toFloat().reduced (0.5f);
    const bool primary = b.getProperties()["primary"];
    const bool armed = b.getProperties()["armed"];
    if (! b.isEnabled())
    {
        g.setColour (colours::surfaceAlt);
        g.fillRoundedRectangle (r, 10.0f);
        return;
    }
    if (primary)
    {
        juce::ColourGradient grad (armed ? colours::red.darker (0.3f) : colours::accentDeep, r.getX(), 0,
                                   armed ? colours::amber : colours::blue, r.getRight(), 0, false);
        grad.addColour (0.6, armed ? colours::red : colours::accent);
        g.setGradientFill (grad);
        g.fillRoundedRectangle (r, 10.0f);
        if (highlighted || down)
        {
            g.setColour (juce::Colours::white.withAlpha (down ? 0.18f : 0.10f));
            g.fillRoundedRectangle (r, 10.0f);
        }
        return;
    }
    g.setColour (down ? colours::accent.withAlpha (0.18f) : highlighted ? colours::accent.withAlpha (0.10f)
                                                                        : juce::Colours::white.withAlpha (0.035f));
    g.fillRoundedRectangle (r, 10.0f);
    g.setColour (highlighted ? colours::accent : colours::border);
    g.drawRoundedRectangle (r, 10.0f, 1.0f);
}

juce::Font SonicLookAndFeel::getTextButtonFont (juce::TextButton& b, int h)
{
    const bool primary = b.getProperties()["primary"];
    return juce::Font (juce::FontOptions (primary ? juce::jmin (16.0f, h * 0.42f) : juce::jmin (13.5f, h * 0.45f),
                                          primary ? juce::Font::bold : juce::Font::plain));
}

void SonicLookAndFeel::fillTextEditorBackground (juce::Graphics& g, int w, int h, juce::TextEditor&)
{
    g.setColour (juce::Colour (0xff0f151c));
    g.fillRoundedRectangle (0.5f, 0.5f, (float) w - 1.0f, (float) h - 1.0f, 9.0f);
}

void SonicLookAndFeel::drawTextEditorOutline (juce::Graphics& g, int w, int h, juce::TextEditor& e)
{
    g.setColour (e.hasKeyboardFocus (true) ? colours::accent : colours::border);
    g.drawRoundedRectangle (0.5f, 0.5f, (float) w - 1.0f, (float) h - 1.0f, 9.0f, 1.0f);
}

// ------------------------------------------------------------------ editor

SonicDnaEditor::SonicDnaEditor (SonicDnaProcessor& p) : juce::AudioProcessorEditor (p), proc (p)
{
    setLookAndFeel (&lnf);
    logo = juce::ImageCache::getFromMemory (SonicDnaAssets::sonicdnalogo512_png, SonicDnaAssets::sonicdnalogo512_pngSize);

    labelEditor.setTextToShowWhenEmpty ("Label (optional), e.g. Midnight Drive - master v2", colours::muted);
    labelEditor.setFont (juce::Font (juce::FontOptions (14.0f)));
    labelEditor.setIndents (10, 7);
    labelEditor.setText (proc.getLabel(), false);
    labelEditor.onTextChange = [this] { proc.setLabel (labelEditor.getText()); };
    addAndMakeVisible (labelEditor);

    mainButton.getProperties().set ("primary", true);
    mainButton.setColour (juce::TextButton::textColourOffId, juce::Colour (0xff031312));
    mainButton.setColour (juce::TextButton::textColourOnId, juce::Colour (0xff031312));
    mainButton.onClick = [this] { mainButtonClicked(); };
    fileButton.onClick = [this] { chooseFile(); };
    folderButton.onClick = [this] { showInFolder(); };
    retryButton.onClick = [this] { proc.retry(); refresh(); };
    fileButton.setTooltip ("Stamp a bounce you already exported");
    for (auto* b : { &mainButton, &fileButton, &folderButton, &retryButton })
        addAndMakeVisible (b);

    setSize (480, 330);
    refresh();
    startTimerHz (10);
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
    juce::Colour c = colours::muted;
    switch (s.phase)
    {
        case P::idle: h = "Ready"; break;
        case P::armed:
        {
            const auto secs = (int) proc.recordedSeconds();
            const auto time = juce::String (secs / 60) + ":" + juce::String (secs % 60).paddedLeft ('0', 2);
            h = proc.isHostPlaying() ? "Recording  " + time : "Armed, waiting for playback  " + time;
            c = proc.isHostPlaying() ? colours::red : colours::amber;
            if (proc.droppedFrames() > 0)
                d = "Warning: the disk could not keep up, some audio was not recorded. " + d;
            break;
        }
        case P::stamping: h = "Stamping"; c = colours::accent; break;
        case P::waiting: h = "Waiting for Bitcoin"; c = colours::amber; break;
        case P::failed: h = "Stamp failed"; c = colours::red; break;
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
    g.fillAll (colours::background);

    if (logo.isValid())
        g.drawImage (logo, juce::Rectangle<float> (18, 14, 44, 44), juce::RectanglePlacement::centred);

    g.setColour (colours::accent);
    g.setFont (juce::Font (juce::FontOptions (21.0f, juce::Font::bold)).withExtraKerningFactor (0.22f));
    g.drawText ("SONIC DNA", 74, 14, 300, 26, juce::Justification::centredLeft);
    g.setColour (colours::muted);
    g.setFont (juce::Font (juce::FontOptions (12.0f)));
    g.drawText ("Stamp this bounce  |  proof it existed, anchored in Bitcoin", 74, 38, 390, 18,
                juce::Justification::centredLeft);

    // Status card
    auto card = statusArea.toFloat();
    g.setColour (colours::surface);
    g.fillRoundedRectangle (card, 12.0f);
    g.setColour (colours::border);
    g.drawRoundedRectangle (card.reduced (0.5f), 12.0f, 1.0f);
    auto inner = statusArea.reduced (14, 10);
    auto top = inner.removeFromTop (22);
    g.setColour (statusColour);
    g.fillEllipse (top.removeFromLeft (10).withSizeKeepingCentre (10, 10).toFloat());
    top.removeFromLeft (8);
    g.setColour (colours::text);
    g.setFont (juce::Font (juce::FontOptions (15.0f, juce::Font::bold)));
    g.drawText (headline, top, juce::Justification::centredLeft);
    g.setColour (colours::muted);
    g.setFont (juce::Font (juce::FontOptions (12.5f)));
    g.drawFittedText (detail, inner.withTrimmedTop (4), juce::Justification::topLeft, 4, 0.9f);

    g.setColour (colours::muted.withAlpha (0.8f));
    g.setFont (juce::Font (juce::FontOptions (11.0f)));
    g.drawFittedText ("Only a 32-byte fingerprint leaves this computer, never the audio. "
                      "Proves when these exact bytes existed, not who made them.",
                      getLocalBounds().removeFromBottom (40).reduced (18, 4), juce::Justification::centred, 2);
}

void SonicDnaEditor::resized()
{
    auto r = getLocalBounds().reduced (18, 0);
    r.removeFromTop (70);
    labelEditor.setBounds (r.removeFromTop (34));
    r.removeFromTop (10);
    mainButton.setBounds (r.removeFromTop (44));
    r.removeFromTop (10);
    auto row = r.removeFromTop (32);
    const int w = (row.getWidth() - 16) / 3;
    fileButton.setBounds (row.removeFromLeft (w));
    row.removeFromLeft (8);
    folderButton.setBounds (row.removeFromLeft (w));
    row.removeFromLeft (8);
    retryButton.setBounds (row);
    r.removeFromTop (10);
    statusArea = r.removeFromTop (r.getHeight() - 40);
}
} // namespace sdna
