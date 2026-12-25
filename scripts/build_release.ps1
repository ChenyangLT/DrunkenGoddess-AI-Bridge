$root = Split-Path -Parent $PSScriptRoot
Set-Location $root
Get-Process DGAIBridge,pythonw -ErrorAction SilentlyContinue | Where-Object { $_.ProcessName -eq 'DGAIBridge' -or $_.MainWindowTitle -like '*酒诡*' } | Stop-Process -Force -ErrorAction SilentlyContinue
Start-Sleep -Milliseconds 500
Remove-Item -Recurse -Force dist\DGAIBridge, build\DGAIBridge, build\DGAIInstaller -ErrorAction SilentlyContinue
$ErrorActionPreference='Continue'; python -m PyInstaller --noconfirm DGAIBridge.spec *> logs\build_app.log
if ($LASTEXITCODE -ne 0) { Get-Content logs\build_app.log -Tail 30; throw 'app build failed' }
Copy-Item config.json,README.md dist\DGAIBridge -Force
Copy-Item assets dist\DGAIBridge\assets -Recurse -Force
Copy-Item docs dist\DGAIBridge\docs -Recurse -Force
$ErrorActionPreference='Continue'; python -m PyInstaller --noconfirm DGAIInstaller.spec *> logs\build_installer.log
if ($LASTEXITCODE -ne 0) { Get-Content logs\build_installer.log -Tail 30; throw 'installer build failed' }
Copy-Item dist\DGAIInstaller.exe "$env:USERPROFILE\Desktop\酒诡AI桥-安装程序.exe" -Force
$p = Start-Process -FilePath "$env:USERPROFILE\Desktop\酒诡AI桥-安装程序.exe" -ArgumentList '--silent' -Wait -PassThru
'installer_exit=' + $p.ExitCode
Get-Item dist\DGAIBridge\DGAIBridge.exe, dist\DGAIInstaller.exe, "$env:LOCALAPPDATA\Programs\DGAIBridge\DGAIBridge.exe", "$env:USERPROFILE\Desktop\酒诡AI桥-安装程序.exe" | Select-Object FullName,Length,LastWriteTime | Format-List
$src=(Get-FileHash 'mods\DGAIBridge\Scripts\main.lua' -Algorithm SHA256).Hash; $app=(Get-FileHash "$env:LOCALAPPDATA\Programs\DGAIBridge\_internal\mods\DGAIBridge\Scripts\main.lua" -Algorithm SHA256 -ErrorAction SilentlyContinue).Hash; $game=(Get-FileHash 'D:\Program Files (x86)\Steam\steamapps\common\PUKEY_GODDESS_SHOT_TRICK\PUKEY_GODDESS_SHOT_TRICK\Binaries\Win64\ue4ss\Mods\DGAIBridge\Scripts\main.lua' -Algorithm SHA256 -ErrorAction SilentlyContinue).Hash
'mod_hashes src=' + $src.Substring(0,8) + ' installed=' + $app.Substring(0,8) + ' game=' + $game.Substring(0,8)
'icon_installed=' + (Test-Path "$env:LOCALAPPDATA\Programs\DGAIBridge\docs\app_icon.ico") + ' assets_installed=' + (Test-Path "$env:LOCALAPPDATA\Programs\DGAIBridge\assets\decor.png")