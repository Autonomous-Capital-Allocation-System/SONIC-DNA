#pragma once

#include "PluginProcessor.h"

#include <juce_gui_basics/juce_gui_basics.h>

namespace sdna
{
namespace colours
{
inline const juce::Colour background { 0xff06080c };
inline const juce::Colour surface { 0xff0d1218 };
inline const juce::Colour surfaceAlt { 0xff131b23 };
inline const juce::Colour border { 0xff1f2c38 };
inline const juce::Colour text { 0xffeef6f8 };
inline const juce::Colour muted { 0xff93a4b0 };
inline const juce::Colour accent { 0xff2ee6c5 };
inline const juce::Colour accentDeep { 0xff139c8f };
inline const juce::Colour blue { 0xff4fb3ff };
inline const juce::Colour amber { 0xffffb347 };
inline const juce::Colour green { 0xff4ade80 };
inline const juce::Colour red { 0xffff5c7a };
inline const juce::Colour disabled { 0xff4f5f6b };
} // namespace colours

class SonicLookAndFeel : public juce::LookAndFeel_V4
{
public:
    SonicLookAndFeel();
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

private:
    void timerCallback() override { refresh(); }
    void mainButtonClicked();
    void chooseFile();
    void showInFolder();

    SonicDnaProcessor& proc;
    SonicLookAndFeel lnf;
    juce::Image logo;
    juce::TextEditor labelEditor;
    juce::TextButton mainButton, fileButton { "Stamp a file..." }, folderButton { "Show in folder" }, retryButton { "Retry" };
    juce::String headline, detail;
    juce::Colour statusColour = colours::muted;
    juce::Rectangle<int> statusArea;
    std::unique_ptr<juce::FileChooser> chooser;

    JUCE_DECLARE_NON_COPYABLE_WITH_LEAK_DETECTOR (SonicDnaEditor)
};
} // namespace sdna
