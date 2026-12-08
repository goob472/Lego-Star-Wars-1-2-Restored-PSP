@echo off
setlocal
rem LEGO Star Wars (LSW1) for PSP - builds LSW1_PSP.iso from your own LSW2 PSP and LSW1 PS2 discs.
rem Put lsw2_psp.iso and lsw1_ps2.iso next to this file (or pass their paths), then run it.
cd /d "%~dp0"
set "PSP=%~1"
if "%PSP%"=="" set "PSP=lsw2_psp.iso"
set "PS2=%~2"
if "%PS2%"=="" set "PS2=lsw1_ps2.iso"
set "XD=xdelta3.exe"
set "OUT=LSW1_PSP.iso"

if not exist "%XD%" ( echo xdelta3.exe is missing from this folder. & goto fail )
if not exist "%PSP%" ( echo Not found: %PSP%  ^(LEGO Star Wars II: The Original Trilogy, PSP, USA ULUS-10155^) & goto fail )
if not exist "%PS2%" ( echo Not found: %PS2%  ^(LEGO Star Wars: The Video Game, PS2, USA SLUS-21083^) & goto fail )

call :check "%PSP%" 16e1d0b9aef892b5794996b36d2a7b1b || goto fail
call :check "%PS2%" 48cf20e6476d6f4f20992522a2d2d37e || goto fail

echo Joining the two discs into a temporary source file (about 3.1 GB)...
copy /b "%PSP%"+"%PS2%" source.tmp >nul || goto fail
echo Applying patch...
"%XD%" -d -f -B 2147483648 -s source.tmp lsw1_psp.xdelta "%OUT%"
set "ERR=%ERRORLEVEL%"
del source.tmp
if not "%ERR%"=="0" ( echo xdelta3 failed. & goto fail )
call :check "%OUT%" 119a238738b21a90a1beacc86a20d165 || goto fail
echo.
echo Done: %OUT%  - copy it to the ISO folder of your memory stick (CFW such as ARK-5) or open it in PPSSPP.
pause
exit /b 0

:check
echo Checking %~1 ...
set "H="
for /f "tokens=* delims=" %%h in ('certutil -hashfile "%~1" MD5 ^| findstr /v ":"') do set "H=%%h" & goto got
:got
set "H=%H: =%"
if /i "%H%"=="%~2" ( echo   OK & exit /b 0 )
echo   MD5 %H% does not match the expected %~2 - wrong dump/region or a modified image.
exit /b 1

:fail
pause
exit /b 1
