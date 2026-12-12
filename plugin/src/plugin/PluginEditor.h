#pragma once

#include "PluginProcessor.h"
#include "PluginSkin.h"

#include <juce_gui_basics/juce_gui_basics.h>

namespace sdna
{
class SonicLookAndFeel : public juce::LookAndFeel_V4
{
public:
    SonicLookAndFeel();
    void setSkin (const Skin&);
    const Skin* skin = &skinById ("02");
    void drawButtonBackground (juce::Graphics&, juce::Button&, const juce::Colour&, bool highlighted, bool down) override;
    juce::Font getTextButtonFont (juce::TextButton&, int buttonHeight) override;
    void fillTextEditorBackground (juce::Graphics&, int w, int h, juce::TextEditor&) override;
    void drawTextEditorOutline (juce::Graphics&, int w, int h, juce::TextEditor&) override;
};

class SonicDnaEditor : public juce::AudioProcessorEditor, private juce::Timer
{
public:
    explicit SonicDnaEditor (SonicDnaProcessor&);
    ~SonicDnaEditor() override;

    void paint (juce::Graphics&) override;
    void resized() override;

    /** Refresh from the processor now (the timer does this 10x a second). */
    void refresh();

    /** Tests/screenshots: wear ``s`` regardless of the app's settings. */
    void setSkinForTesting (const Skin& s);

private:
    void timerCallback() override;
    void loadSkin (bool force);
    void applySkin (const Skin&, bool noMotion);
    void paintOverChildren (juce::Graphics&) override;
    void mainButtonClicked();
    void chooseFile();
    void showInFolder();

    SonicDnaProcessor& proc;
    SonicLookAndFeel lnf;
    const Skin* skin = &skinById ("02");
    bool reduceMotion = false;
    juce::Time settingsStamp;
    int ticks = 0;
    juce::Rectangle<int> stampPanel;
    juce::TextEditor labelEditor;
    juce::TextButton mainButton, fileButton { "Stamp a file..." }, folderButton { "Show in folder" }, retryButton { "Retry" };
    juce::String headline, detail;
    juce::Colour statusColour;
    juce::Rectangle<int> statusArea;
    std::unique_ptr<juce::FileChooser> chooser;

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR (SonicDnaEditor)
};
} // namespace sdna
