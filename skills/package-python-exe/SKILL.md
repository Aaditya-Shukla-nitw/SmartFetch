---
name: package-python-exe
description: Packages a Python desktop or command-line app (Tkinter, pygame, PySide/PyQt, wxPython, CLI) into compiled Windows .exe files plus a normal setup installer, using Nuitka and Inno Setup, without shipping source code, without antivirus-triggering packers, and without needing a code-signing certificate. Use when the user wants to turn a Python app into an exe, an installer, or a Windows build to give to other people.
license: MIT
compatibility: Claude Code on Windows 10/11 with internet access (pip, Nuitka downloads). Needs Python 3.9-3.13 and, ideally, Visual Studio Build Tools (C++); Inno Setup 6 or 7 for the installer.
---

# Package a Python app as a Windows exe + installer

You turn the user's Python project into:
1. `packaging/dist/<Exe>/<Exe>.exe` -- one folder per entry point, compiled to machine code by Nuitka (no `.py`/`.pyc` inside), and
2. `packaging/installer/<AppId>_Setup_<version>.exe` -- an Inno Setup installer that puts the app in Program Files, adds Start-menu shortcuts and an uninstaller, and (optionally) creates a writable data folder.

Everything you create lives in ONE new folder, `packaging/`, inside the user's project.

## Rules (read first)

- **Never touch the user's Python environment or other projects.** Build only inside `packaging/.venv` (created by the build script). Do not `pip install` into the system Python, do not change PATH, do not delete anything outside `packaging/`.
- **Do not edit the app's source code without asking.** Report problems (Step 1) and propose the smallest fix; apply it only after the user agrees.
- **Ask before installing tools** on the machine (Visual Studio Build Tools, Inno Setup) and before running the installer on the user's machine (prefer Windows Sandbox or a VM). Once the user agrees, a silent per-user install into a folder inside `packaging/` followed by the uninstall (Step 6) is the acceptable on-machine test.
- **No onefile, no UPX, no obfuscators, no "crypters".** Compressed self-extractors are the #1 cause of false antivirus alarms. The shape antivirus trusts is: a normal installer + a program folder of normal DLLs/EXEs with version information.
- **Be honest about protection.** Nuitka turns Python into C and machine code: no source, no bytecode to decompile (unlike PyInstaller). It is NOT encryption: strings and constants are still visible to a determined reverse engineer. Never let the user ship secrets (API keys, passwords) inside the app.
- Run `ISCC` and the build script from **PowerShell** (Git Bash mangles Inno Setup's `/D...` switches into paths).

## Step 0 -- Check the machine

Run these in PowerShell and summarise for the user:
```powershell
py --list                                   # Python versions (the "py" launcher)
& "${env:ProgramFiles(x86)}\Microsoft Visual Studio\Installer\vswhere.exe" -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath
Get-ChildItem "$env:LOCALAPPDATA\Programs\Inno Setup *\ISCC.exe","${env:ProgramFiles(x86)}\Inno Setup *\ISCC.exe","$env:ProgramFiles\Inno Setup *\ISCC.exe" -ErrorAction SilentlyContinue
Get-PSDrive -PSProvider FileSystem | Select-Object Name, @{n='FreeGB';e={[math]::Round($_.Free/1GB,1)}}
```
- **Python**: prefer the version the app already runs on (3.10-3.12 are the safest with Nuitka). If none suitable, ask the user to install one from python.org.
- **C compiler**: MSVC (any Visual Studio 2022 edition -- Community, Build Tools, ... -- with the "Desktop development with C++" workload; vswhere printing a path means it is there) is strongly preferred -- binaries look like ordinary Windows software. If missing, offer: `winget install --id Microsoft.VisualStudio.2022.BuildTools -e --override "--quiet --wait --add Microsoft.VisualStudio.Workload.VCTools --includeRecommended"` (needs ~6 GB and admin). Without MSVC the script falls back to Nuitka's own MinGW download (works on Python <= 3.12; more AV false positives).
- **Inno Setup**: if missing, offer `winget install --id JRSoftware.InnoSetup -e`. Tell the user: free for non-commercial use; companies are asked to buy a licence (jrsoftware.org/isorder.php).
- **Disk**: a build needs 2-5 GB. Caches go to `packaging/.cache` (the project's drive), never the user profile.

## Step 1 -- Inspect the app

Read the project and answer each item (report findings before building):
1. **Entry points**: which script(s) start the app? GUI or console? Each becomes one exe.
2. **GUI toolkit -> Nuitka plugin**: Tkinter `tk-inter`; PySide6 `pyside6`; PyQt5/6 `pyqt5`/`pyqt6`; pygame, wxPython, Kivy: none needed (just test).
3. **Data files**: folders/files read at runtime (images, fonts, json, sounds, models). They go in `data_dirs` / `data_files`.
4. **How files are found**: paths must be built from the code's own location (`os.path.dirname(os.path.abspath(__file__))`), NOT from the current working directory. `open("assets/x.png")` breaks when the exe is started from a shortcut. Flag every relative `open()`/`load()`.
5. **Where files are written**: anything saved next to the code breaks once installed (Program Files is read-only). It must go to `%LOCALAPPDATA%\<App>` (per user) or `%PROGRAMDATA%\<Publisher>\<App>` (shared; the installer can create it writable).
6. **Dynamic imports**: `importlib.import_module(name)`, `__import__(name)`, plugins found by scanning a folder, `pkg_resources` entry points. Nuitka cannot see these: list the packages in `include_packages` / modules in `include_modules`.
7. **Secrets**: keys/tokens in the code or config -> warn the user; they will be readable.
8. **Dependencies**: `requirements.txt` (or pyproject). If there is none, create `packaging/requirements.txt` listing what the code imports, with versions from the user's environment (`pip freeze`), after confirming with the user -- and then set `"requirements": "packaging/requirements.txt"` in app.json (the path is relative to the project root).
9. **Native extras**: drivers, external exes, DLLs the app calls. DLLs/EXEs inside data folders are NOT copied by `--include-data-dir`; list them in `data_files`.

If the app has a "self test" or quiet mode, note it -- you will use it to smoke-test the exe.

## Step 2 -- Write `packaging/app.json`

```json
{
  "name": "Demo Notes",
  "id": "DemoNotes",
  "publisher": "Example Org",
  "version": "1.0.0",
  "description": "Demo Notes - keeps short notes",
  "python": "3.11",
  "requirements": "requirements.txt",
  "icon": "app.ico",
  "entries": [
    { "script": "main.py", "exe": "DemoNotes",      "console": false },
    { "script": "cli.py",  "exe": "demo-notes-cli", "console": true }
  ],
  "data_dirs":        ["assets"],
  "data_files":       [],
  "include_packages": ["plugins"],
  "include_modules":  [],
  "plugins":          ["tk-inter"],
  "nuitka_extra":     []
}
```
- `python`: the version found in Step 0 (e.g. `"3.10"`) or a full path to `python.exe`. It is used only when `packaging/.venv` is created; to switch versions later, rebuild with `-Clean`. The build script's `-Python` switch is a one-off override.
- `id`: ASCII letters/digits only, stable forever (used for log names, the installer file name and the data folder).
- `version`: `major.minor.patch`; bump it for every release.
- Paths are relative to the project root (the folder that contains `packaging/`). Use forward slashes.
- `entries[].console`: `false` for GUI (no black window; output goes to a log), `true` for command-line tools.
- Each entry is its own complete program folder (`dist/<exe>/`); the installer puts the first entry in the install folder and every other entry in a sub-folder named after its exe. They are not added to PATH.
- `entries[].data` (optional): `false` skips the data folders for an entry that never reads them (smaller installer). Check the code first: a CLI that reads one config file still needs them.
- `icon`: optional `.ico` (multi-size, 16-256 px). Omit the key if there is none.
- `nuitka_extra`: rare flags, e.g. `"--nofollow-import-to=tests"`, `"--include-package-data=certifi"`.

## Step 3 -- Write `packaging/build.ps1` (copy exactly)

```powershell
<#  build.ps1 -- compile the app with Nuitka. Generated by the package-python-exe skill.
    powershell -ExecutionPolicy Bypass -File packaging\build.ps1          # build every entry
    powershell -ExecutionPolicy Bypass -File packaging\build.ps1 -Clean   # fresh venv + output
    powershell -ExecutionPolicy Bypass -File packaging\build.ps1 -Python 3.11
    Reads packaging\app.json. Builds ONLY inside packaging\.venv -- the system Python is never touched. #>
param([switch]$Clean, [string]$Python = "")
$ErrorActionPreference = 'Stop'
$pack = $PSScriptRoot
$root = Split-Path $pack -Parent
$cfg  = Get-Content (Join-Path $pack 'app.json') -Raw -Encoding UTF8 | ConvertFrom-Json
$venv = Join-Path $pack '.venv'
$py   = Join-Path $venv 'Scripts\python.exe'
$work = Join-Path $pack 'build'
$dist = Join-Path $pack 'dist'
$env:NUITKA_CACHE_DIR = Join-Path $pack '.cache'      # compiler downloads + C objects stay in the project
$env:PIP_CACHE_DIR    = Join-Path $pack '.cache\pip'  # so do pip's downloads
$env:PYTHONUTF8 = '1'

function Invoke-Tool([string]$exe, [string[]]$argv) {
    # Native tools report progress on stderr: judge them by exit code only.
    $prev = $ErrorActionPreference; $ErrorActionPreference = 'Continue'
    try { & $exe @argv 2>&1 | ForEach-Object { Write-Host "$_" }; $code = $LASTEXITCODE }
    finally { $ErrorActionPreference = $prev }
    if ($code -ne 0) { throw "$exe $($argv[0..2] -join ' ') ... failed (exit $code)" }
}
function Get-Opt($obj, [string]$name, $default) {
    if ($obj.PSObject.Properties.Name -contains $name -and $null -ne $obj.$name) { return $obj.$name }
    return $default
}

if ($Clean) { foreach ($d in @($venv, $work, $dist)) { if (Test-Path $d) { Remove-Item $d -Recurse -Force } } }

# 1. Isolated build environment ------------------------------------------------
if (-not (Test-Path $py)) {
    $want = if ($Python) { $Python } else { Get-Opt $cfg 'python' '3.12' }
    Write-Host "[build] creating packaging\.venv (Python $want)" -ForegroundColor Cyan
    if (Test-Path $want) { Invoke-Tool $want @('-m', 'venv', $venv) }           # a path to python.exe
    elseif (Get-Command py -ErrorAction SilentlyContinue) { Invoke-Tool 'py' @("-$want", '-m', 'venv', $venv) }
    else { throw "No 'py' launcher. Pass -Python C:\path\to\python.exe" }
    Invoke-Tool $py @('-m', 'pip', 'install', '--upgrade', 'pip')
    $req = Join-Path $root (Get-Opt $cfg 'requirements' 'requirements.txt')
    if (Test-Path $req) { Invoke-Tool $py @('-m', 'pip', 'install', '-r', $req) }
    Invoke-Tool $py @('-m', 'pip', 'install', 'nuitka>=2.6', 'ordered-set', 'zstandard')
}

# 2. Compiler: MSVC if installed, else Nuitka's MinGW ----------------------------
$vswhere = Join-Path ${env:ProgramFiles(x86)} 'Microsoft Visual Studio\Installer\vswhere.exe'
$hasMsvc = (Test-Path $vswhere) -and [bool](& $vswhere -latest -products * -requires Microsoft.VisualStudio.Component.VC.Tools.x86.x64 -property installationPath)
$compiler = if ($hasMsvc) { '--msvc=latest' } else { '--mingw64' }
Write-Host "[build] compiler: $compiler" -ForegroundColor Cyan

# 3. One Nuitka build per entry --------------------------------------------------
$parts = "$($cfg.version)".Split('.') + @('0', '0', '0', '0')
$ver4  = ($parts[0..3]) -join '.'
$desc  = Get-Opt $cfg 'description' $cfg.name
New-Item -ItemType Directory -Force $dist | Out-Null
foreach ($e in $cfg.entries) {
    $exe = $e.exe
    $a = @('-m', 'nuitka', '--mode=standalone', $compiler, '--assume-yes-for-downloads', '--remove-output',
           "--output-dir=$work", "--output-filename=$exe.exe",
           "--company-name=$($cfg.publisher)", "--product-name=$($cfg.name)",
           "--file-version=$ver4", "--product-version=$ver4", "--file-description=$desc",
           "--copyright=(c) $((Get-Date).Year) $($cfg.publisher)")
    if ([bool](Get-Opt $e 'console' $false)) { $a += '--windows-console-mode=force' }
    else {
        # No console window: print() and tracebacks go to a log in %LOCALAPPDATA%.
        # Keep it a FLAT file name -- a missing folder in this path stops the exe from starting.
        $a += '--windows-console-mode=disable'
        $a += "--force-stdout-spec={CACHE_DIR}/$($cfg.id)-$exe.log"
        $a += "--force-stderr-spec={CACHE_DIR}/$($cfg.id)-$exe.errors.log"
    }
    $icon = Get-Opt $cfg 'icon' ''
    if ($icon) { $a += "--windows-icon-from-ico=$(Join-Path $root $icon)" }
    if ([bool](Get-Opt $e 'data' $true)) {
        foreach ($d in (Get-Opt $cfg 'data_dirs' @()))  { if ($d) { $a += "--include-data-dir=$(Join-Path $root $d)=$d" } }
        foreach ($f in (Get-Opt $cfg 'data_files' @())) { if ($f) { $a += "--include-data-files=$(Join-Path $root $f)=$f" } }
    }
    foreach ($p in (Get-Opt $cfg 'include_packages' @())) { if ($p) { $a += "--include-package=$p" } }
    foreach ($m in (Get-Opt $cfg 'include_modules' @()))  { if ($m) { $a += "--include-module=$m" } }
    foreach ($p in (Get-Opt $cfg 'plugins' @()))          { if ($p) { $a += "--enable-plugin=$p" } }
    foreach ($x in (Get-Opt $cfg 'nuitka_extra' @()))     { if ($x) { $a += "$x" } }
    $a += (Join-Path $root $e.script)

    Write-Host "[build] $($e.script) -> $exe.exe" -ForegroundColor Cyan
    Push-Location $root
    try { Invoke-Tool $py $a } finally { Pop-Location }
    $made   = Join-Path $work ([IO.Path]::GetFileNameWithoutExtension($e.script) + '.dist')
    $target = Join-Path $dist $exe
    if (Test-Path $target) { Remove-Item $target -Recurse -Force }
    Move-Item $made $target
    Write-Host "[build] ready: $target\$exe.exe" -ForegroundColor Green
}
```
Note: arguments are always built with `"--flag=$value"` interpolation. Never write `'--flag=' + $value` inside an array literal -- PowerShell turns it into TWO arguments.

## Step 4 -- Build and smoke-test

```powershell
Start-Process powershell -ArgumentList '-ExecutionPolicy','Bypass','-File','packaging\build.ps1' `
    -RedirectStandardOutput packaging\build.log -RedirectStandardError packaging\build.err -NoNewWindow -Wait
```
The first build downloads/compiles a lot (10-30 min; the log can stay quiet for minutes during pip and Nuitka downloads); later builds reuse `packaging/.cache`. Run it in the background or with a long timeout, and treat it as done when every entry has printed `[build] ready: ...` (or an exception ended it). Delete `build.log`/`build.err` afterwards.
Then, for each entry:
- Console exe: run it, it should print normally.
- GUI exe: start it (use the app's self-test flag if it has one), then read `%LOCALAPPDATA%\<id>-<Exe>.log` and `...errors.log` (`{CACHE_DIR}` in the build script is the per-user `%LOCALAPPDATA%`). An empty or missing errors log is good. Delete old logs before a test run -- they accumulate, and the uninstaller does not remove them.
- Test from a DIFFERENT working directory (e.g. `Set-Location $env:TEMP` first): this catches relative-path bugs.
- Confirm no source shipped: `(Get-ChildItem packaging\dist -Recurse -Include *.py,*.pyc).Count` must be `0`.
- Common failures and fixes:

| Symptom | Fix |
|---|---|
| `ModuleNotFoundError` in the errors log | add the package to `include_packages` (dynamic import) or to requirements |
| `FileNotFoundError` for an asset | add it to `data_dirs`/`data_files`; build the path from `__file__`, not the CWD |
| `PermissionError` once installed | the app writes next to itself -> use `%LOCALAPPDATA%`/`%PROGRAMDATA%` |
| exe exits instantly, no log | a log path whose folder does not exist; keep `{CACHE_DIR}/<file>` flat |
| Tk: `Can't find a usable init.tcl` | `"plugins": ["tk-inter"]` missing |
| Qt: no window / platform plugin error | `"plugins": ["pyside6"]` (or pyqt5/pyqt6) missing |
| compile error mentioning gcc on Python 3.13 | install MSVC Build Tools (MinGW does not support it) |
| disk full during build | move the project (and so `packaging/.cache`) to a drive with space |

## Step 5 -- Write `packaging/installer.iss`

Adapt the sample below to THIS app -- its values are the demo's:
- Generate a NEW GUID once (`[guid]::NewGuid().ToString().ToUpper()`) and put it in `AppGuid`, keeping the doubled opening brace `{{` (Inno Setup's escape -- intentional, not a typo). Never change it later: it is how Windows recognises upgrades.
- `AppName`, `AppId`, `Publisher` from app.json; `MainExe` = the `exe` of the first GUI entry.
- `[Files]`: the first line installs `dist\{#MainExe}`. The `demo-notes-cli` line is the demo's -- replace it with one line per OTHER entry, or delete it.
- `SetupIconFile`: path to app.json's `icon`, relative to `packaging/` (`..\app.ico` for an icon in the project root); delete the line if there is no icon.
- `[Dirs]`: keep only if the app writes to `%PROGRAMDATA%\<Publisher>\<AppId>`.
- A console-only app has no window to start: set `MainExe` to the main CLI exe, and delete the `[Run]` section and the desktop-icon `[Tasks]`/`[Icons]` lines.

```ini
; installer.iss -- Inno Setup 6/7 script. Generated by the package-python-exe skill.
; Compile (from PowerShell):  & "<path>\ISCC.exe" packaging\installer.iss
; Release a new version:      & "<path>\ISCC.exe" /DAppVersion=1.1.0 packaging\installer.iss
#define AppName   "Demo Notes"
#define AppId     "DemoNotes"
#define AppGuid   "{{00000000-0000-0000-0000-000000000000}"
#define Publisher "Example Org"
#define MainExe   "DemoNotes"
#ifndef AppVersion
  #define AppVersion "1.0.0"
#endif

[Setup]
AppId={#AppGuid}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#Publisher}
VersionInfoVersion={#AppVersion}
VersionInfoCompany={#Publisher}
VersionInfoDescription={#AppName} Setup
VersionInfoProductName={#AppName}
DefaultDirName={autopf}\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
PrivilegesRequired=admin
PrivilegesRequiredOverridesAllowed=dialog commandline
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
OutputDir=installer
OutputBaseFilename={#AppId}_Setup_{#AppVersion}
SetupIconFile=..\app.ico
UninstallDisplayIcon={app}\{#MainExe}.exe
Compression=lzma2/ultra64
SolidCompression=yes
WizardStyle=modern
CloseApplications=yes

[Tasks]
Name: "desktopicon"; Description: "{cm:CreateDesktopIcon}"; GroupDescription: "{cm:AdditionalIcons}"; Flags: unchecked

[Files]
Source: "dist\{#MainExe}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "dist\demo-notes-cli\*"; DestDir: "{app}\demo-notes-cli"; Flags: recursesubdirs createallsubdirs ignoreversion

[Dirs]
; Shared data folder, writable by every user; kept on uninstall (user data).
Name: "{commonappdata}\{#Publisher}\{#AppId}"; Permissions: users-modify; Flags: uninsneveruninstall

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\{#MainExe}.exe"
Name: "{group}\{cm:UninstallProgram,{#AppName}}"; Filename: "{uninstallexe}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\{#MainExe}.exe"; Tasks: desktopicon

[Run]
Filename: "{app}\{#MainExe}.exe"; Description: "{cm:LaunchProgram,{#AppName}}"; Flags: nowait postinstall skipifsilent
```
Inno Setup does not allow comments at the end of a line: keep every `;` comment on its own line.

Optional additions, only when the app needs them:
- A server/listening socket -> firewall rule in `[Run]`: `Filename: "{sys}\netsh.exe"; Parameters: "advfirewall firewall add rule name=""{#AppName}"" dir=in action=allow program=""{app}\{#MainExe}.exe"" enable=yes"; Flags: runhidden` (and a matching `delete rule` in `[UninstallRun]`).
- A device driver -> only a vendor-SIGNED `.inf` package: `Filename: "{sys}\pnputil.exe"; Parameters: "/add-driver ""{app}\drivers\x.inf"" /install"; Flags: runhidden`.
- Nuitka already ships the Visual C++ runtime DLLs it needs; do not add a VC++ redistributable unless a third-party DLL demands it.

## Step 6 -- Build the installer and check it

```powershell
$iscc = (Get-ChildItem "$env:LOCALAPPDATA\Programs\Inno Setup *\ISCC.exe","${env:ProgramFiles(x86)}\Inno Setup *\ISCC.exe","$env:ProgramFiles\Inno Setup *\ISCC.exe" -ErrorAction SilentlyContinue | Select-Object -First 1).FullName
& $iscc packaging\installer.iss
& "$env:ProgramFiles\Windows Defender\MpCmdRun.exe" -Scan -ScanType 3 -File (Resolve-Path packaging\installer\*_Setup_*.exe) -DisableRemediation
```
- Defender must report "found no threats". Do NOT upload the user's files to online scanners yourself: uploads become available to security vendors; suggest it and let the user decide.
- Install test: ideally in Windows Sandbox / a VM: run the setup, start the app from the Start menu, use it, uninstall. On the user's own machine only with permission. A per-user silent install needs no admin rights and is easy to undo:
  ```powershell
  $t = "$PWD\packaging\installtest"
  Start-Process (Resolve-Path packaging\installer\*_Setup_*.exe) -ArgumentList '/VERYSILENT','/SUPPRESSMSGBOXES','/CURRENTUSER',"/DIR=`"$t`"" -Wait
  # check: $t\<MainExe>.exe and $t\unins000.exe exist, a Start-menu shortcut exists; run the app (from another folder)
  Start-Process "$t\unins000.exe" -ArgumentList '/VERYSILENT','/SUPPRESSMSGBOXES' -Wait
  ```
  Then remove what the test left: the data folders the app created (`%LOCALAPPDATA%\<id>`, and `%PROGRAMDATA%\<Publisher>\<id>` -- `[Dirs]` creates it even in per-user mode and the uninstaller keeps it on purpose) and the `%LOCALAPPDATA%\<id>-*.log` files.
- The setup offers "install for all users" (admin) or "only for me" (no admin). In the all-users mode the `%PROGRAMDATA%` folder from `[Dirs]` is writable by every user; in the "only for me" mode it belongs to the installing user, so other accounts need the `%LOCALAPPDATA%` fallback (Step 1, item 5).

## Step 7 -- Hand over

Tell the user, briefly:
- where the installer is, its size, and the Defender result;
- what was tested and what was not (a clean machine/VM is the real test);
- how to release a new version: bump `version` in `app.json`, rebuild, run `ISCC /DAppVersion=x.y.z`;
- **SmartScreen**: an unsigned installer shows "Windows protected your PC" on first download (More info -> Run anyway). That is about reputation, not malware. Options, cheapest first: keep it unsigned for small/internal audiences; free signing for open-source projects (SignPath Foundation); Microsoft's cloud signing service (Artifact Signing, formerly Trusted Signing; monthly fee, identity checks, limited countries); an OV certificate from a CA. Since 2024 EV certificates no longer skip SmartScreen. Self-signed certificates only help on machines where you install that certificate yourself. Sign with `signtool sign /fd sha256 /tr <timestamp-url> /td sha256 <file>` -- the exes first, then the installer.
- **If an antivirus flags it anyway**: rebuild with MSVC (not MinGW), keep version info, never use onefile/UPX, and report the false positive to the vendor (Microsoft: microsoft.com/wdsi/filesubmission).

If the project uses git: append `packaging/.venv/`, `packaging/.cache/`, `packaging/build/`, `packaging/dist/` and `packaging/installer/` to its `.gitignore` (create one only in a repository's root), and suggest committing `app.json`, `build.ps1` and `installer.iss`. Never create a git repository for the user.
