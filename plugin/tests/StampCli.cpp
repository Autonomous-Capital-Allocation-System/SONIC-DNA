// sonicdna_stamp: the plugin's C++ stamper as a command line tool, for the compatibility tests
// (tests/test_plugin_compat.py stamps a WAV with it and verifies the result with the Python engine).
//
//   sonicdna_stamp <file> [--label TEXT] [--fake-calendar] [--calendar URL]...
// Prints the receipt path on success (exit 0); an error message on failure (exit 1).

#include "stamp/Stamper.h"

#include <iostream>

#if JUCE_WINDOWS
 #include <windows.h>
 #include <shellapi.h>
 #pragma comment(lib, "shell32.lib")
#endif

/** The real (Unicode) arguments: on Windows argv is in the ANSI code page, so read the wide ones. */
static juce::StringArray arguments (int argc, char** argv)
{
    juce::StringArray out;
#if JUCE_WINDOWS
    (void) argc; (void) argv;
    int n = 0;
    if (auto** w = CommandLineToArgvW (GetCommandLineW(), &n))
    {
        for (int i = 1; i < n; ++i)
            out.add (juce::String (w[i]));
        LocalFree (w);
    }
#else
    for (int i = 1; i < argc; ++i)
        out.add (juce::String::fromUTF8 (argv[i]));
#endif
    return out;
}

int main (int argc, char** argv)
{
    juce::String path, label;
    juce::StringArray calendars;
    bool fake = false;
    const auto args = arguments (argc, argv);
    for (int i = 0; i < args.size(); ++i)
    {
        const auto& a = args[i];
        if (a == "--label" && i + 1 < args.size())
            label = args[++i];
        else if (a == "--calendar" && i + 1 < args.size())
            calendars.add (args[++i]);
        else if (a == "--fake-calendar")
            fake = true;
        else
            path = a;
    }
    if (path.isEmpty())
    {
        std::cerr << "usage: sonicdna_stamp <file> [--label TEXT] [--fake-calendar] [--calendar URL]...\n";
        return 2;
    }
    sdna::FakeCalendarClient fakeClient;
    sdna::HttpCalendarClient http ("sonicdna-plugin/" SONICDNA_VERSION_STRING);
    sdna::StampOptions o;
    o.label = label;
    o.tool = "sonicdna plugin " SONICDNA_VERSION_STRING;
    o.calendars = calendars;
    o.client = fake ? static_cast<sdna::CalendarClient*> (&fakeClient) : &http;
    o.progress = [] (const juce::String& m) { std::cerr << m << "\n"; };
    const auto r = sdna::stampFile (juce::File::getCurrentWorkingDirectory().getChildFile (path), o);
    if (! r.ok)
    {
        std::cerr << r.error << "\n";
        return 1;
    }
    std::cerr << "accepted by " << r.accepted.size() << " calendar(s)\n";
    std::cout << r.receipt.getFullPathName() << "\n";
    return 0;
}
