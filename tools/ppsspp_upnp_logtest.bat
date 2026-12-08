@echo off
:: Starts YOUR main PPSSPP with UPnP logging to tools\ppsspp_upnp_test.log.
:: In the game: START -> Wireless Lobby -> Create Game, wait ~30 s, then close PPSSPP and tell Claude.
cd /d "%~dp0.."
del /q "tools\ppsspp_upnp_test.log" 2>nul
start "" "PPSSPP\PPSSPPWindows64.exe" --loglevel=4 --log="%CD%\tools\ppsspp_upnp_test.log" "%CD%\output\LSW2_BountyHunters_Restored"
