#!/bin/sh
# ONE Windows build: PyInstaller onedir -> Inno Setup installer, plus a standalone one-file portable .exe (no zip)
set -e
export PATH=/workspace/wine-portable/current/bin:$PATH WINEPREFIX=/workspace/exwifi/.wine WINEDEBUG=-all
cd /workspace/ex-storage-lab
V=1.1.0
rm -rf build dist build1f
wine 'C:\Python311\python.exe' -m PyInstaller --noconfirm "EX STORAGE LAB.spec" > pyi.log 2>&1; echo PYI_DONE
wine 'C:\InnoSetup\ISCC.exe' installer.iss > iss.log 2>&1; echo ISS_DONE
EXSL_ONEFILE=1 wine 'C:\Python311\python.exe' -m PyInstaller --noconfirm --workpath build1f --distpath dist1f "EX STORAGE LAB.spec" > pyi1f.log 2>&1; echo PYI1F_DONE
mv -f "dist1f/EX STORAGE LAB Portable.exe" "dist/EX.STORAGE.LAB.Portable.$V.exe"
ls -la "dist/EX.STORAGE.LAB.Setup.$V.exe" "dist/EX.STORAGE.LAB.Portable.$V.exe"
sha256sum "dist/EX.STORAGE.LAB.Setup.$V.exe" "dist/EX.STORAGE.LAB.Portable.$V.exe"
