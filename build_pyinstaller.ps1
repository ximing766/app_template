#Requires -Version 7.0
<#
.SYNOPSIS
    使用 PyInstaller 打包本应用（在 conda 环境 myenv 中执行）。

.DESCRIPTION
    产物（位于 dist\）：
      - <Name>.exe        主程序（GUI，onefile）
      - uwb_pyhost.exe    内嵌 Python 解释器 + pyserial 的脚本宿主，
                          主程序用它运行 PnP 测距脚本 —— 目标机器无需安装 Python。
      - PnP\              测距脚本与 viki.pl（可编辑，主程序优先使用此目录）

    - 自动切换到指定 conda 环境（默认 myenv），用其 Python 运行 PyInstaller。
    - 打包全部背景图与图标等运行资源，不影响任何功能。
    - 排除未使用的重量级依赖与 Qt 模块以减小体积（不牺牲功能）。

.PARAMETER EnvName
    用于打包的 conda 环境名，默认 myenv。

.PARAMETER Name
    主程序 exe 名称（默认读取 core/constants.py 的 APP_NAME）。

.PARAMETER Mode
    主程序 onefile（单文件，默认）或 onedir（目录）。

.PARAMETER Upx
    若 PATH 中存在 upx.exe，则启用 UPX 压缩（默认禁用，避免偶发误报/损坏）。

.PARAMETER KeepBuild
    保留 build 目录以加快二次构建（仍会重建 dist）。

.PARAMETER SkipInstall
    缺少 PyInstaller 时不自动安装，直接报错。

.PARAMETER Release
    构建后生成版本 ZIP；不会自动提交、推送或创建远端 Release。

.EXAMPLE
    pwsh -File .\build_pyinstaller.ps1
    pwsh -File .\build_pyinstaller.ps1 -Mode onedir
    pwsh -File .\build_pyinstaller.ps1 -Name UWB-Ranging
    pwsh -File .\build_pyinstaller.ps1 -Release

.NOTES
    Python 与 pyserial 已随 uwb_pyhost.exe 一并打包；仅 Viki 解码需要目标机器
    单独安装 Perl（体积过大，不适合打包）。
#>
[CmdletBinding()]
param(
    [string]$EnvName = 'myenv',
    [string]$Name = '',
    [ValidateSet('onefile', 'onedir')]
    [string]$Mode = 'onefile',
    [switch]$Upx,
    [switch]$KeepBuild,
    [switch]$SkipInstall,
    [switch]$Release
)

$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSCommandPath
Push-Location $Root
try {
    # ------------------------------------------------------------------
    # 0. 基本检查
    # ------------------------------------------------------------------
    if (-not (Test-Path (Join-Path $Root 'main.py'))) {
        throw "main.py 未找到，请把脚本放在项目根目录。"
    }
    if (-not (Test-Path (Join-Path $Root 'tools/uwb_pyhost.py'))) {
        throw "tools/uwb_pyhost.py 未找到（脚本宿主入口）。"
    }
    if (-not (Test-Path (Join-Path $Root 'assets/logo.ico'))) {
        throw "assets/logo.ico 未找到，无法设置程序图标。"
    }
    if (-not (Test-Path (Join-Path $Root 'assets/uwb_app_icon.svg'))) {
        throw "assets/uwb_app_icon.svg 未找到（应用图标源文件）。"
    }

    # ------------------------------------------------------------------
    # 1. 定位 conda 并切换到目标环境
    # ------------------------------------------------------------------
    function Get-CondaExe {
        $cmd = Get-Command conda -ErrorAction SilentlyContinue
        if ($cmd) { return $cmd.Source }
        $candidates = @(
            "$env:USERPROFILE\miniconda3\Scripts\conda.exe",
            "$env:USERPROFILE\anaconda3\Scripts\conda.exe",
            "$env:USERPROFILE\miniforge3\Scripts\conda.exe",
            "$env:ProgramData\miniconda3\Scripts\conda.exe",
            "$env:ProgramData\anaconda3\Scripts\conda.exe",
            "$env:LOCALAPPDATA\miniconda3\Scripts\conda.exe"
        )
        foreach ($p in $candidates) {
            if ($p -and (Test-Path $p)) { return $p }
        }
        throw "未找到 conda，请确认已安装 Miniconda/Anaconda 并在 PATH 中。"
    }

    $conda = Get-CondaExe
    Write-Host "[1/6] 切换到 conda 环境 '$EnvName' ..." -ForegroundColor Cyan

    try {
        (& $conda 'shell.powershell' 'hook') | Out-String | Invoke-Expression
    }
    catch {
        Write-Warning "无法初始化 conda shell hook：$($_.Exception.Message)"
    }
    try {
        conda activate $EnvName
    }
    catch {
        Write-Warning "conda activate 未生效，将直接使用 'conda run' 解析解释器。"
    }

    $pyExe = (& $conda run -n $EnvName python -c "import sys;print(sys.executable)" 2>$null |
        Select-Object -Last 1)
    if ($pyExe) { $pyExe = $pyExe.Trim() }
    if (-not $pyExe -or -not (Test-Path $pyExe)) {
        throw "无法解析环境 '$EnvName' 中的 Python 解释器。"
    }
    if ($env:CONDA_DEFAULT_ENV -ne $EnvName) {
        Write-Warning "当前 shell 环境为 '$($env:CONDA_DEFAULT_ENV)'，但将使用 '$EnvName' 的 Python：$pyExe"
    }
    Write-Host "     Python: $pyExe" -ForegroundColor DarkGray

    # ------------------------------------------------------------------
    # 2. 确认 PyInstaller
    # ------------------------------------------------------------------
    Write-Host "[2/6] 检查 PyInstaller ..." -ForegroundColor Cyan
    & $pyExe -c "import PyInstaller" 2>$null
    if ($LASTEXITCODE -ne 0) {
        if ($SkipInstall) {
            throw "环境中缺少 PyInstaller（已指定 -SkipInstall）。请先 pip install pyinstaller。"
        }
        Write-Host "     未安装，正在安装 pyinstaller ..." -ForegroundColor Yellow
        & $pyExe -m pip install --disable-pip-version-check -q pyinstaller
        if ($LASTEXITCODE -ne 0) { throw "pip 安装 pyinstaller 失败。" }
    }
    $pyiVersion = (& $pyExe -m PyInstaller --version 2>$null | Select-Object -Last 1)
    Write-Host "     PyInstaller: $pyiVersion" -ForegroundColor DarkGray

    # ------------------------------------------------------------------
    # 3. 解析主程序名称
    # ------------------------------------------------------------------
    if (-not $Name) {
        try {
            $Name = (& $pyExe -c "import sys;sys.path.insert(0,'.');from core.constants import APP_NAME;print(APP_NAME)" 2>$null |
                Select-Object -Last 1)
            if ($Name) { $Name = $Name.Trim() }
        }
        catch { }
        if (-not $Name) { $Name = 'app-demo' }
    }

    # ------------------------------------------------------------------
    # 4. 清理 + 组装主程序参数（打包全部资源，含所有背景图）
    # ------------------------------------------------------------------
    Write-Host "[3/6] 清理旧构建 ..." -ForegroundColor Cyan
    Remove-Item -Recurse -Force (Join-Path $Root 'dist') -ErrorAction SilentlyContinue
    if (-not $KeepBuild) {
        Remove-Item -Recurse -Force (Join-Path $Root 'build') -ErrorAction SilentlyContinue
    }

    $datas = @(
        '--add-data', ((Join-Path $Root 'assets/logo.ico') + ';assets')
        '--add-data', ((Join-Path $Root 'assets/uwb_app_icon.svg') + ';assets')
        '--add-data', ((Join-Path $Root 'assets/images/svg_icons') + ';assets/images/svg_icons')
        '--add-data', ((Join-Path $Root 'assets/images/svg_images') + ';assets/images/svg_images')
        '--add-data', ((Join-Path $Root 'assets/PIC') + ';assets/PIC')
        '--add-data', ((Join-Path $Root 'config/config.json') + ';config')
        '--add-data', ((Join-Path $Root 'PnP') + ';PnP')
    )

    $excludes = @(
        'tkinter', '_tkinter',
        'scipy', 'pandas', 'PIL', 'IPython', 'jupyter', 'notebook',
        'pytest', 'zmq', 'tornado', 'jinja2', 'h5py', 'numpy.f2py',
        'PyQt5', 'PyQt6', 'PySide2',
        'PySide6.QtWebEngineCore', 'PySide6.QtWebEngineWidgets', 'PySide6.QtWebEngineQuick',
        'PySide6.QtQml', 'PySide6.QtQuick', 'PySide6.QtQuickWidgets', 'PySide6.QtQuick3D',
        'PySide6.Qt3DCore', 'PySide6.Qt3DRender', 'PySide6.Qt3DInput',
        'PySide6.Qt3DLogic', 'PySide6.Qt3DAnimation', 'PySide6.Qt3DExtras',
        'PySide6.QtMultimedia', 'PySide6.QtMultimediaWidgets',
        'PySide6.QtCharts', 'PySide6.QtDataVisualization',
        'PySide6.QtBluetooth', 'PySide6.QtNfc', 'PySide6.QtPositioning', 'PySide6.QtLocation',
        'PySide6.QtSerialPort', 'PySide6.QtSerialBus',
        'PySide6.QtWebSockets', 'PySide6.QtWebChannel',
        'PySide6.QtTest', 'PySide6.QtPdf', 'PySide6.QtPdfWidgets'
    )

    $pyiArgs = @(
        '-m', 'PyInstaller'
        '--noconfirm', '--clean', '--windowed'
        '--name', $Name
        '--icon', (Join-Path $Root 'assets/logo.ico')
        '--distpath', (Join-Path $Root 'dist')
        '--workpath', (Join-Path $Root 'build')
        '--specpath', (Join-Path $Root 'build')
        '--log-level', 'WARN'
        # matplotlib backend: only the Qt/Agg bridge is needed; --collect-data
        # would pull in the full ~100 MB data tree.  These hidden imports cover
        # everything pdoa_plot.py and live_plot.py actually import at runtime.
        '--hidden-import', 'matplotlib.backends.backend_qtagg'
        '--hidden-import', 'matplotlib.backends.backend_agg'
        '--hidden-import', 'matplotlib.figure'
        '--hidden-import', 'matplotlib.axes'
        '--hidden-import', 'matplotlib.pyplot'
        '--collect-data', 'matplotlib'
    )
    if ($Mode -eq 'onefile') { $pyiArgs += '--onefile' } else { $pyiArgs += '--onedir' }
    if (-not $Upx) { $pyiArgs += '--noupx' }
    $pyiArgs += $datas
    foreach ($m in $excludes) { $pyiArgs += @('--exclude-module', $m) }
    $pyiArgs += (Join-Path $Root 'main.py')

    # ------------------------------------------------------------------
    # 5. 打包主程序
    # ------------------------------------------------------------------
    Write-Host "[4/6] 打包主程序（$Mode）..." -ForegroundColor Cyan
    & $pyExe @pyiArgs
    if ($LASTEXITCODE -ne 0) { throw "主程序打包失败（退出码 $LASTEXITCODE）。" }

    if ($Mode -eq 'onefile') {
        $guiDir = Join-Path $Root 'dist'
    }
    else {
        $guiDir = Join-Path $Root "dist/$Name"
    }
    $guiExe = Join-Path $guiDir "$Name.exe"
    if (-not (Test-Path $guiExe)) { throw "未找到主程序：$guiExe" }

    # ------------------------------------------------------------------
    # 6. 打包脚本宿主（内嵌 Python + pyserial），并复制 PnP
    # ------------------------------------------------------------------
    Write-Host "[5/6] 打包脚本宿主 uwb_pyhost.exe（内嵌 Python + pyserial）..." -ForegroundColor Cyan
    $hostExcludes = @(
        'tkinter', '_tkinter', 'matplotlib', 'matplotlib.backends',
        'scipy', 'pandas', 'PIL', 'IPython', 'jupyter', 'notebook',
        'pytest', 'zmq', 'tornado', 'jinja2', 'h5py', 'numpy.f2py',
        'PySide6', 'PyQt5', 'PyQt6', 'PySide2'
    )
    $hostWork = Join-Path $Root 'build/host'
    $hostArgs = @(
        '-m', 'PyInstaller'
        '--noconfirm', '--clean', '--console', '--onefile'
        '--name', 'uwb_pyhost'
        '--distpath', $guiDir
        '--workpath', $hostWork
        '--specpath', $hostWork
        '--log-level', 'WARN'
    )
    if (-not $Upx) { $hostArgs += '--noupx' }
    foreach ($m in $hostExcludes) { $hostArgs += @('--exclude-module', $m) }
    $hostArgs += (Join-Path $Root 'tools/uwb_pyhost.py')

    & $pyExe @hostArgs
    if ($LASTEXITCODE -ne 0) { throw "脚本宿主打包失败（退出码 $LASTEXITCODE）。" }

    $hostExe = Join-Path $guiDir 'uwb_pyhost.exe'
    if (-not (Test-Path $hostExe)) { throw "未找到脚本宿主：$hostExe" }

    # PnP 目录放到 exe 同级，主程序会优先使用它（可编辑、可替换）
    $pnpDest = Join-Path $guiDir 'PnP'
    Remove-Item -Recurse -Force $pnpDest -ErrorAction SilentlyContinue
    Copy-Item -Recurse -Force (Join-Path $Root 'PnP') $pnpDest

    # ------------------------------------------------------------------
    # 汇总
    # ------------------------------------------------------------------
    $guiMb = [math]::Round((Get-Item $guiExe).Length / 1MB, 1)
    $hostMb = [math]::Round((Get-Item $hostExe).Length / 1MB, 1)
    Write-Host "[6/6] 完成" -ForegroundColor Green
    Write-Host "     主程序 : $guiExe ($guiMb MB)" -ForegroundColor Green
    Write-Host "     运行时 : $hostExe ($hostMb MB)" -ForegroundColor Green
    Write-Host "     脚本   : $pnpDest" -ForegroundColor Green
    Write-Host ""
    Write-Host "说明：" -ForegroundColor Yellow
    Write-Host "  - Python + pyserial 已打包进 uwb_pyhost.exe，目标机器无需安装 Python。"
    Write-Host "  - 仅 Viki 解码需要目标机器安装 Perl（如 Strawberry Perl / Git 自带 perl）。"
    Write-Host "  - 分发时请把整个 '$([System.IO.Path]::GetFileName($guiDir))' 目录（主程序 + uwb_pyhost.exe + PnP）一起拷走。"

    if ($Release) {
        $version = (& $pyExe -c "import sys;sys.path.insert(0,'.');from core.constants import APP_VERSION;print(APP_VERSION)" 2>$null | Select-Object -Last 1).Trim()
        $zipPath = Join-Path $Root "dist/$Name-v$version-Windows.zip"
        if (Test-Path $zipPath) { Remove-Item -LiteralPath $zipPath -Force }

        # Stage a single top-level folder so the ZIP extracts cleanly, and so the
        # archive never tries to include itself while it is being written.
        $stage = Join-Path ([System.IO.Path]::GetTempPath()) "uwb-release-$PID"
        $stageApp = Join-Path $stage $Name
        Remove-Item -Recurse -Force $stage -ErrorAction SilentlyContinue
        New-Item -ItemType Directory -Path $stageApp -Force | Out-Null
        Copy-Item -LiteralPath $guiExe -Destination $stageApp
        Copy-Item -LiteralPath $hostExe -Destination $stageApp
        Copy-Item -Recurse -Force $pnpDest (Join-Path $stageApp 'PnP')

        Compress-Archive -Path $stageApp -DestinationPath $zipPath -CompressionLevel Optimal
        Remove-Item -Recurse -Force $stage -ErrorAction SilentlyContinue

        Write-Host "     ZIP    : $zipPath" -ForegroundColor Green
        Write-Host "  - 此开关只构建 ZIP，不会执行 Git commit、push 或远端发布。" -ForegroundColor Yellow
    }
}
finally {
    Pop-Location
}
