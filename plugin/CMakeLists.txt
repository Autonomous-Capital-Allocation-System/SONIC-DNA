cmake_minimum_required(VERSION 3.22)

# Sonic DNA plugin ("Stamp this bounce"): VST3 + AU + Standalone, JUCE 8.0.15.
# Build out of tree, e.g.  cmake -S plugin -B E:\build\sonicdna-plugin
# Installers/releases are built by CI only (.github/workflows/build.yml).

set(CMAKE_OSX_DEPLOYMENT_TARGET "11.0" CACHE STRING "Minimum macOS version")

# Numeric version here; the full string (with the pre-release tag) is SONICDNA_VERSION_STRING and
# must equal VERSION in ../sonicdna.py (tests/test_build.py checks it).
project(SonicDNAPlugin VERSION 0.2.0 LANGUAGES C CXX)
set(SONICDNA_VERSION_STRING "0.2.0-beta.2")

set(CMAKE_CXX_STANDARD 20)
set(CMAKE_CXX_STANDARD_REQUIRED ON)

if(MSVC)
    add_compile_options(/utf-8)
endif()

include(FetchContent)
FetchContent_Declare(
    JUCE
    GIT_REPOSITORY https://github.com/juce-framework/JUCE.git
    GIT_TAG 8.0.15
    GIT_SHALLOW TRUE
    UPDATE_DISCONNECTED TRUE
)
FetchContent_MakeAvailable(JUCE)

enable_testing()

# ---------------------------------------------------------------------------
# Stamping core: SHA-256, .ots writer, receipt JSON (pure C++, no JUCE).
# ---------------------------------------------------------------------------
add_library(sonicdna_core STATIC
    src/core/Sha256.cpp
    src/core/Ots.cpp
    src/core/Receipt.cpp
)
target_include_directories(sonicdna_core PUBLIC src)
target_compile_features(sonicdna_core PUBLIC cxx_std_20)
set_target_properties(sonicdna_core PROPERTIES POSITION_INDEPENDENT_CODE ON)

juce_add_binary_data(SonicDnaAssets
    HEADER_NAME SonicDnaAssets.h
    NAMESPACE SonicDnaAssets
    SOURCES ${CMAKE_CURRENT_SOURCE_DIR}/../design/assets/sonic-dna-logo-512.png
)
set_target_properties(SonicDnaAssets PROPERTIES POSITION_INDEPENDENT_CODE ON)

set(SONICDNA_DEFS
    SONICDNA_VERSION_STRING="${SONICDNA_VERSION_STRING}"
    JUCE_WEB_BROWSER=0
    JUCE_USE_CURL=0
    JUCE_DISPLAY_SPLASH_SCREEN=0
    _CRT_SECURE_NO_WARNINGS
)

set(SONICDNA_PLUGIN_SOURCES
    ${CMAKE_CURRENT_SOURCE_DIR}/src/stamp/Stamper.cpp
    ${CMAKE_CURRENT_SOURCE_DIR}/src/plugin/BounceRecorder.cpp
    ${CMAKE_CURRENT_SOURCE_DIR}/src/plugin/PluginProcessor.cpp
    ${CMAKE_CURRENT_SOURCE_DIR}/src/plugin/PluginEditor.cpp
)

# ---------------------------------------------------------------------------
# The plugin
# ---------------------------------------------------------------------------
juce_add_plugin(SonicDnaPlugin
    VERSION ${PROJECT_VERSION}
    PRODUCT_NAME "Sonic DNA"
    PLUGIN_NAME "Sonic DNA"
    COMPANY_NAME "ACAS Tools"
    COMPANY_WEBSITE "https://acasintelligence.com"
    COMPANY_EMAIL "hello@acasintelligence.com"
    COMPANY_COPYRIGHT "Copyright 2026 ACAS Tools."
    BUNDLE_ID com.acastools.sonicdna
    PLUGIN_MANUFACTURER_CODE Jcic
    PLUGIN_CODE SnDn
    DESCRIPTION "Stamp this bounce: Bitcoin-timestamped proof that your mix existed"
    FORMATS VST3 AU Standalone
    IS_SYNTH FALSE
    NEEDS_MIDI_INPUT FALSE
    NEEDS_MIDI_OUTPUT FALSE
    IS_MIDI_EFFECT FALSE
    EDITOR_WANTS_KEYBOARD_FOCUS TRUE
    COPY_PLUGIN_AFTER_BUILD FALSE
    VST3_CATEGORIES "Fx" "Analyzer"
    AU_MAIN_TYPE kAudioUnitType_Effect
)
target_sources(SonicDnaPlugin PRIVATE ${SONICDNA_PLUGIN_SOURCES})
target_compile_definitions(SonicDnaPlugin PUBLIC ${SONICDNA_DEFS} JUCE_VST3_CAN_REPLACE_VST2=0)
target_link_libraries(SonicDnaPlugin
    PRIVATE
        sonicdna_core
        SonicDnaAssets
        juce::juce_audio_utils
    PUBLIC
        juce::juce_recommended_config_flags
        juce::juce_recommended_lto_flags
        juce::juce_recommended_warning_flags
)
set_target_properties(SonicDnaPlugin sonicdna_core SonicDnaAssets PROPERTIES
    C_VISIBILITY_PRESET hidden
    CXX_VISIBILITY_PRESET hidden
    VISIBILITY_INLINES_HIDDEN ON)
if(APPLE)
    target_link_options(SonicDnaPlugin PRIVATE $<$<CONFIG:Release>:-Wl,-dead_strip>)
elseif(MSVC)
    target_link_options(SonicDnaPlugin PRIVATE $<$<CONFIG:Release>:/DEBUG:NONE>)
endif()

# ---------------------------------------------------------------------------
# Tests (offline; network tests only with SONICDNA_LIVE=1)
#   sonicdna_plugin_tests [--screenshot out.png]   core vectors + processor bit-exact/record/stamp
#   sonicdna_stamp <file> [--label L] [--fake-calendar] [--calendar URL]...   the C++ stamper as a CLI
# ---------------------------------------------------------------------------
juce_add_console_app(sonicdna_plugin_tests PRODUCT_NAME "sonicdna_plugin_tests")
target_sources(sonicdna_plugin_tests PRIVATE tests/PluginTests.cpp ${SONICDNA_PLUGIN_SOURCES})
target_include_directories(sonicdna_plugin_tests PRIVATE src)
target_compile_definitions(sonicdna_plugin_tests PRIVATE ${SONICDNA_DEFS}
    JucePlugin_Name="Sonic DNA" JucePlugin_Build_Standalone=0
    SONICDNA_VECTORS_FILE="${CMAKE_CURRENT_SOURCE_DIR}/tests/vectors/ots_vectors.json")
target_link_libraries(sonicdna_plugin_tests PRIVATE
    sonicdna_core SonicDnaAssets juce::juce_audio_utils
    PUBLIC juce::juce_recommended_config_flags)
add_test(NAME plugin_tests COMMAND sonicdna_plugin_tests)

juce_add_console_app(sonicdna_stamp PRODUCT_NAME "sonicdna_stamp")
target_sources(sonicdna_stamp PRIVATE tests/StampCli.cpp src/stamp/Stamper.cpp)
target_include_directories(sonicdna_stamp PRIVATE src)
target_compile_definitions(sonicdna_stamp PRIVATE ${SONICDNA_DEFS})
target_link_libraries(sonicdna_stamp PRIVATE
    sonicdna_core juce::juce_core
    PUBLIC juce::juce_recommended_config_flags)
