@echo off
REM ============================================================
REM Sonic DNA - Windows build (runs in GitHub Actions; never build releases locally)
REM Produces: dist\SonicDNA_Windows_<version>_Setup.exe (Inno Setup 6): app + VST3 plugin, ONE installer.
REM   The installer stage needs the built (in CI: signed) plugin. SONICDNA_PLUGIN_DIR = the folder that
REM   holds "Sonic DNA.vst3" (default dist-plugin\VST3, where CI downloads the plugin_windows artifact).
REM   set SONICDNA_BUILD_STAGE=app         clean + Nuitka build + output check, then stop
REM   set SONICDNA_BUILD_STAGE=installer   Inno Setup only, from the existing dist\SonicDNA\
REM ============================================================

setlocal enabledelayedexpansion
set REPO_ROOT=%~dp0..
cd /d %REPO_ROOT%
set PYTHON=%REPO_ROOT%\.venv-build\Scripts\python.exe
if not exist "%PYTHON%" for %%I in (python.exe) do set PYTHON=%%~$PATH:I
if not exist "%PYTHON%" (
    echo ERROR: Python was not found in .venv-build or PATH
    exit /b 1
)
set VERSION=%~1
if "%VERSION%"=="" for /f "delims=" %%V in ('"%PYTHON%" -c "import sys; sys.path.insert(0, 'scripts'); from nuitka_build import app_version; print(app_version())"') do set VERSION=%%V

echo.
echo ==========================================
echo   Sonic DNA Windows Build  v%VERSION%
echo ==========================================
echo.

if /i "%SONICDNA_BUILD_STAGE%"=="installer" if not exist dist\SonicDNA\SonicDNA.exe (
    echo ERROR: installer stage needs dist\SonicDNA\SonicDNA.exe from the app stage
    exit /b 1
)
if /i "%SONICDNA_BUILD_STAGE%"=="installer" goto :package

echo [1/4] Cleaning previous build...
if exist dist rmdir /s /q dist
if exist build rmdir /s /q build

echo [2/4] Building SonicDNA.exe (Nuitka)...
set ORIGINAL_PATH=!PATH!
set PATH=%SystemRoot%\System32;%SystemRoot%;%SystemRoot%\System32\Wbem;%REPO_ROOT%\.venv-build\Scripts
"%PYTHON%" scripts\nuitka_build.py --version "%VERSION%" --output-dir build\nuitka --dist-dir dist --jobs 4
set BUILD_EXIT=!ERRORLEVEL!
set PATH=!ORIGINAL_PATH!
if not "!BUILD_EXIT!"=="0" (
    echo ERROR: desktop build failed
    exit /b 1
)
if not exist dist\SonicDNA\SonicDNA.exe (
    echo ERROR: dist\SonicDNA\SonicDNA.exe was not produced
    exit /b 1
)

echo [3/4] Checking the output ships no Sonic DNA source or bytecode...
"%PYTHON%" scripts\verify_build_output.py dist\SonicDNA
if errorlevel 1 (
    echo ERROR: the build output check failed
    exit /b 1
)

:package
if /i "%SONICDNA_BUILD_STAGE%"=="app" (
    echo App stage complete: dist\SonicDNA\ is ready for signing and the installer stage.
    exit /b 0
)
if not defined SONICDNA_PLUGIN_DIR set "SONICDNA_PLUGIN_DIR=%REPO_ROOT%\dist-plugin\VST3"
if not exist "%SONICDNA_PLUGIN_DIR%\Sonic DNA.vst3\Contents\x86_64-win\Sonic DNA.vst3" (
    echo ERROR: the VST3 plugin is missing: %SONICDNA_PLUGIN_DIR%\Sonic DNA.vst3
    exit /b 1
)
echo [4/4] Creating installer with Inno Setup (app + VST3 plugin)...
set ISCC=""
if exist "C:\Program Files (x86)\Inno Setup 6\ISCC.exe" set ISCC="C:\Program Files (x86)\Inno Setup 6\ISCC.exe"
if exist "C:\Program Files\Inno Setup 6\ISCC.exe" set ISCC="C:\Program Files\Inno Setup 6\ISCC.exe"
if %ISCC%=="" (
    echo ERROR: Inno Setup 6 not found
    exit /b 1
)
%ISCC% /DAppVersion=%VERSION% "/DPluginDir=%SONICDNA_PLUGIN_DIR%" scripts\installer_windows.iss
if errorlevel 1 (
    echo ERROR: Inno Setup packaging failed
    exit /b 1
)
echo.
echo Installer: dist\SonicDNA_Windows_%VERSION%_Setup.exe
