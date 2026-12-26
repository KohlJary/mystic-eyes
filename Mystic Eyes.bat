@echo off
rem Mystic Eyes for Windows: double-click to spar the bot in 3rd Strike (Fightcade). No install, nothing downloaded.
setlocal EnableDelayedExpansion
cd /d "%~dp0"
title Mystic Eyes
if not exist "local\players" mkdir "local\players"
if not exist "games\sfiii3\mystic-watch" mkdir "games\sfiii3\mystic-watch"

rem ---- find Fightcade (remembered after the first time) ------------------------------------------------
set "FC="
if exist "local\fightcade-folder.txt" set /p FC=<"local\fightcade-folder.txt"
if defined FC if not exist "!FC!\emulator\fbneo\fcadefbneo.exe" set "FC="
if not defined FC for %%D in ("%USERPROFILE%\Fightcade" "%USERPROFILE%\Desktop\Fightcade" "%USERPROFILE%\Downloads\Fightcade" "%USERPROFILE%\Documents\Fightcade" "C:\Fightcade" "D:\Fightcade" "%LOCALAPPDATA%\Fightcade" "%ProgramFiles%\Fightcade") do (
  if not defined FC if exist "%%~D\emulator\fbneo\fcadefbneo.exe" set "FC=%%~D"
)
:askfc
if not defined FC (
  echo.
  echo I couldn't find Fightcade. Open your Fightcade folder in Explorer ^(the one with "emulator" inside^),
  echo click the address bar, copy the path, and paste it here.
  set /p FC=Fightcade folder: 
  set FC=!FC:"=!
  if not exist "!FC!\emulator\fbneo\fcadefbneo.exe" (
    echo That folder doesn't have emulator\fbneo\fcadefbneo.exe in it. Try again.
    set "FC="
    goto askfc
  )
)
> "local\fightcade-folder.txt" echo !FC!

cls
echo.
echo   MYSTIC EYES   a fighting-game AI that sees you a quarter second late
echo.
echo   You play P1 (left side). The bot plays P2. It reads your habits as you play.
echo.

rem ---- who's playing ------------------------------------------------------------------------------------
set "PLAYER="
set n=0
for %%F in ("local\players\*.lua") do (
  set "nm=%%~nF"
  if /i not "!nm:~0,8!"=="regular-" (
    set /a n+=1
    set "P!n!=%%~nF"
    echo   !n!  !nm!
  )
)
set /a NEW=n+1, GUEST=n+2
echo   !NEW!  New player
echo   !GUEST!  Guest ^(no profile; the match log stays on this computer^)
echo.
set /p W=Who's playing? [1-!GUEST!] 
if "!W!"=="!GUEST!" goto chara
if "!W!"=="!NEW!" goto newplayer
if defined P!W! (set "PLAYER=!P%W%!") else (goto chara)
goto chara
:newplayer
set /p NAME=Your name ^(letters and numbers^): 
set "NAME=!NAME: =_!"
echo.
echo   The bot will remember how you play ^(your habits per situation and what works against you^)
echo   in local\players\!NAME!.lua on this computer. Nothing leaves this computer. Delete that file
echo   any time to be forgotten. ^(Every match also leaves a play log in games\sfiii3\mystic-watch,
echo   on this computer only; delete it whenever you like.^)
echo.
choice /c yn /m "Is that okay"
if errorlevel 2 (echo Playing as guest, then.& goto chara)
set "PLAYER=!NAME!"

rem ---- bot character and difficulty ---------------------------------------------------------------------
:chara
echo.
echo   Bot plays:   1 Ken ^(the best-tested^)   2 Ryu   3 Akuma   4 Chun-Li   5 Dudley   6 Yun
echo                7 Urien   8 Makoto   9 Alex   0 type a character number
choice /c 1234567890 /n /m "Pick [1-9, 0]: "
set C=!errorlevel!
set "BOT=11"
if !C!==2 set BOT=2
if !C!==3 set BOT=14
if !C!==4 set BOT=16
if !C!==5 set BOT=4
if !C!==6 set BOT=3
if !C!==7 set BOT=13
if !C!==8 set BOT=17
if !C!==9 set BOT=1
if !C!==10 set /p BOT=Character number ^(1 Alex 2 Ryu 3 Yun 4 Dudley 5 Necro 6 Hugo 7 Ibuki 8 Elena 9 Oro 10 Yang 11 Ken 12 Sean 13 Urien 14 Akuma 16 Chun-Li 17 Makoto 18 Q 19 Twelve 20 Remy^): 
echo.
echo   Difficulty:  1 easy   2 normal   3 sharp   4 max
choice /c 1234 /n /m "Pick [1-4]: "
set LV=0.6
if errorlevel 1 set LV=0.3
if errorlevel 2 set LV=0.6
if errorlevel 3 set LV=0.8
if errorlevel 4 set LV=1.0
echo.
echo   Mode:  1 spar ^(it reads you and plays against your habits^)
echo          2 sensei ^(it picks one habit, punishes only that, and tells you between rounds^)
choice /c 12 /n /m "Pick [1-2]: "
set MYSTIC_SENSEI=
if errorlevel 2 set MYSTIC_SENSEI=1

rem ---- go -------------------------------------------------------------------------------------------------
set MYSTIC_SPAR_P2=!BOT!
set MYSTIC_LEVEL=!LV!
set MYSTIC_SPAR_ROUNDS=1
rem a set is first to 3 games; then the bot closes the game and the set is in your profile
set MYSTIC_SPAR_FT=3
set MYSTIC_SPAR_READ=1
set MYSTIC_SPAR_LEARN=1
set MYSTIC_OVERLAY=full
set MYSTIC_PLAYER=!PLAYER!
set "SCRIPT=%~dp0games\sfiii3\spar.lua"
set "EMU=!FC!\emulator\fbneo\fcadefbneo.exe"
echo.
if defined MYSTIC_DRYRUN (
  echo DRYRUN player=[!MYSTIC_PLAYER!] bot=!MYSTIC_SPAR_P2! level=!MYSTIC_LEVEL! sensei=[!MYSTIC_SENSEI!] emu=[!EMU!] script=[!SCRIPT!]
) else if exist "tools\fbneo-lua-load.exe" (
  echo Starting 3rd Strike with the bot loaded. Close the game window when you're done.
  "tools\fbneo-lua-load.exe" --launch "\"!EMU!\" sfiii3nr1" "!SCRIPT!" 60
) else (
  echo Starting 3rd Strike. When the game window opens:
  echo   Game menu ^> Lua Scripting ^> New Lua Script Window ^> Browse ^> pick
  echo   !SCRIPT!
  echo   then press Run.
  start "" /D "!FC!\emulator\fbneo" "!EMU!" sfiii3nr1
  pause
)
endlocal
