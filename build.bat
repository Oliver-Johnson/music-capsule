@echo off
setlocal
rem Builds MusicCapsule.exe (next to this file) from the source in src,
rem using the C# compiler that ships inside Windows. Nothing to install.

set "FW=%WINDIR%\Microsoft.NET\Framework64\v4.0.30319"
if not exist "%FW%\csc.exe" set "FW=%WINDIR%\Microsoft.NET\Framework\v4.0.30319"
if not exist "%FW%\csc.exe" (
    echo Couldn't find the .NET Framework C# compiler in %WINDIR%\Microsoft.NET.
    if /i not "%~1"=="nopause" pause
    exit /b 1
)
set "WPF=%FW%\WPF"
set "WM=%WINDIR%\System32\WinMetadata"

pushd "%~dp0"
"%FW%\csc.exe" /nologo /target:winexe /optimize+ /unsafe /codepage:65001 /out:MusicCapsule.exe /win32manifest:src\app.manifest /win32icon:src\app.ico ^
  /reference:"%WPF%\PresentationCore.dll" /reference:"%WPF%\PresentationFramework.dll" /reference:"%WPF%\WindowsBase.dll" ^
  /reference:"%FW%\System.Xaml.dll" /reference:System.Windows.Forms.dll /reference:System.Drawing.dll ^
  /reference:"%WPF%\UIAutomationClient.dll" /reference:"%WPF%\UIAutomationTypes.dll" ^
  /reference:"%FW%\System.Runtime.dll" /reference:"%FW%\System.Runtime.InteropServices.WindowsRuntime.dll" ^
  /reference:"%WM%\Windows.Foundation.winmd" /reference:"%WM%\Windows.Media.winmd" /reference:"%WM%\Windows.Storage.winmd" ^
  src\*.cs
if errorlevel 1 (
    echo.
    echo Build failed - see the errors above. If you can't fix them, open an issue
    echo on the project's GitHub page and paste them in.
    popd
    if /i not "%~1"=="nopause" pause
    exit /b 1
)
echo.
echo Built MusicCapsule.exe
popd
if /i not "%~1"=="nopause" pause
