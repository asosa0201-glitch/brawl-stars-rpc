@echo off
cd /d "%~dp0"
echo Building Brawl Stars RPC, this can take a few minutes...
py -m pip install pypresence==4.6.2 requests pillow pystray imageio-ffmpeg pyinstaller || goto :fail
py -m PyInstaller --noconfirm --onefile --windowed --name BrawlStarsRPC --icon icon.ico --hidden-import pystray._win32 --collect-all imageio_ffmpeg --add-data "icon.ico;." --add-data "icon.png;." --add-data "assets;assets" app.py || goto :fail
if not exist "%APPDATA%\BrawlStarsRPC" mkdir "%APPDATA%\BrawlStarsRPC"
if not exist "%APPDATA%\BrawlStarsRPC\config.json" copy config.json "%APPDATA%\BrawlStarsRPC\config.json" >nul
powershell -NoProfile -Command "$s=(New-Object -ComObject WScript.Shell).CreateShortcut([Environment]::GetFolderPath('Desktop')+'\Brawl Stars RPC.lnk'); $s.TargetPath=(Resolve-Path 'dist\BrawlStarsRPC.exe').Path; $s.Save()"
echo.
echo Done. Open "Brawl Stars RPC" on your desktop.
pause
exit /b
:fail
echo.
echo Something went wrong. Send a screenshot of this window.
pause
