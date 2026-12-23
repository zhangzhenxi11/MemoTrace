# =============================================================================
# MemoTrace 一键运行脚本 (PowerShell)
# =============================================================================
# 功能：
#   1. 自动检测/创建 Python 虚拟环境
#   2. 自动安装 requirements.txt 依赖
#   3. 自动检测本机微信版本 (3.x / 4.0)
#   4. 按微信版本生成并运行对应的解密脚本
#   5. 解密成功后自动校验产物 (db_storage / Msg)
#
# 使用方式（必须以管理员身份运行 PowerShell）：
#   cd E:\githubprj\MemoTrace
#   powershell -ExecutionPolicy Bypass -File .\run.ps1
#
# 参数：
#   -SkipInstall    跳过依赖安装（依赖已装好时加速）
#   -ForceV3        强制按微信 3.x 处理
#   -ForceV4        强制按微信 4.0 处理
#   -PythonExe      指定 python 解释器路径
# =============================================================================

param(
    [switch]$SkipInstall,
    [switch]$ForceV3,
    [switch]$ForceV4,
    [string]$PythonExe = ""
)

$ErrorActionPreference = "Stop"

# ---------- 工具函数 ----------
function Write-Step  { param($msg) Write-Host "`n>> $msg" -ForegroundColor Cyan }
function Write-Ok    { param($msg) Write-Host "  [OK] $msg" -ForegroundColor Green }
function Write-Warn  { param($msg) Write-Host "  [!]  $msg" -ForegroundColor Yellow }
function Write-Err   { param($msg) Write-Host "  [X]  $msg" -ForegroundColor Red }

# ---------- 0. 环境定位 ----------
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
Set-Location $ScriptDir

Write-Host "=============================================" -ForegroundColor Magenta
Write-Host "  MemoTrace 一键运行脚本" -ForegroundColor Magenta
Write-Host "=============================================" -ForegroundColor Magenta
Write-Host "项目目录: $ScriptDir"

if (-not (Test-Path (Join-Path $ScriptDir "requirements.txt"))) {
    Write-Err "当前目录不是 MemoTrace 项目根目录，未找到 requirements.txt"
    exit 1
}

# ---------- 1. 管理员权限检查 ----------
Write-Step "检查管理员权限"
$isAdmin = ([Security.Principal.WindowsPrincipal] `
    [Security.Principal.WindowsIdentity]::GetCurrent()
).IsInRole([Security.Principal.WindowsBuiltInRole]::Administrator)

if ($isAdmin) {
    Write-Ok "已具备管理员权限"
} else {
    Write-Warn "当前非管理员权限。读取微信进程内存获取解密 key 需要管理员权限，"
    Write-Warn "建议关闭本窗口，右键 PowerShell 选择『以管理员身份运行』后重试。"
    Write-Warn "是否继续？(5 秒后自动继续，按 Ctrl+C 中止)"
    Start-Sleep -Seconds 5
}

# ---------- 2. 定位 Python ----------
Write-Step "定位 Python 解释器"
$venvPath = Join-Path $ScriptDir "venv"
$venvPy   = Join-Path $venvPath "Scripts\python.exe"

if ($PythonExe -and (Test-Path $PythonExe)) {
    $basePython = $PythonExe
    Write-Ok "使用指定解释器: $PythonExe"
} else {
    $basePython = $null
    foreach ($cmd in @("py", "python")) {
        try {
            $found = & $cmd -c "import sys; print(sys.executable)" 2>$null
            if ($LASTEXITCODE -eq 0 -and $found) { $basePython = $found.Trim(); break }
        } catch { }
    }
    if (-not $basePython) {
        Write-Err "未找到 Python。请先安装 Python 3.10+ 并加入 PATH。"
        Write-Err "下载地址: https://www.python.org/downloads/windows/"
        exit 1
    }
    Write-Ok "基础解释器: $basePython"
}

# 版本校验（要求 >= 3.9）
$pyVerRaw = (& $basePython -c "import sys; print(f'{sys.version_info.major}.{sys.version_info.minor}')" | Out-String).Trim()
if (-not $pyVerRaw) {
    Write-Err "无法获取 Python 版本号"
    exit 1
}
$pyVer = [version]$pyVerRaw
if ($pyVer.Major -ne 3 -or $pyVer.Minor -lt 9) {
    Write-Err "Python 版本 $pyVerRaw 过低。本项目需要 Python 3.10+（3.9 为最低下限）。"
    exit 1
}
Write-Ok "Python 版本: $pyVerRaw"
Write-Host ""

# ---------- 3. 创建/复用虚拟环境 ----------
Write-Step "准备虚拟环境"
if (Test-Path $venvPy) {
    Write-Ok "已存在虚拟环境: $venvPath"
    $pyExe = $venvPy
} else {
    Write-Host "  正在创建虚拟环境 (首次较慢，请耐心等待)..."
    & $basePython -m venv $venvPath
    if (-not (Test-Path $venvPy)) {
        Write-Err "虚拟环境创建失败"
        exit 1
    }
    $pyExe = $venvPy
    Write-Ok "虚拟环境创建完成: $venvPath"
}

# ---------- 4. 安装依赖 ----------
if (-not $SkipInstall) {
    Write-Step "安装依赖 (requirements.txt)"
    Write-Host "  正在升级 pip..."
    & $pyExe -m pip install --upgrade pip --quiet

    Write-Host "  正在安装依赖，首次安装包含 pywin32 / pymem / pysilk-mod 等，"
    Write-Host "  体积较大且需要编译，可能耗时数分钟..."

    & $pyExe -m pip install -r (Join-Path $ScriptDir "requirements.txt")
    if ($LASTEXITCODE -ne 0) {
        Write-Warn "标准安装失败，尝试忽略依赖关系重试..."
        & $pyExe -m pip install -r (Join-Path $ScriptDir "requirements.txt") --no-deps
        if ($LASTEXITCODE -ne 0) {
            Write-Err "依赖安装失败。请检查网络（建议配置国内镜像源）后重试。"
            Write-Err "可尝试: $pyExe -m pip install -r requirements.txt -i https://pypi.tuna.tsinghua.edu.cn/simple"
            exit 1
        }
        Write-Warn "已使用 --no-deps 安装，部分间接依赖可能缺失，若运行报错请手动补齐。"
    }
    Write-Ok "依赖安装完成"

    # 关键包校验
    Write-Host "  校验关键依赖..."
    & $pyExe -c "import win32api, pymem, Crypto, lz4, zstandard; print('deps-ok')" 2>$null
    if ($LASTEXITCODE -eq 0) { Write-Ok "关键依赖校验通过" }
    else { Write-Warn "部分关键依赖导入异常，若解密失败请检查 pywin32 是否安装正确" }

    # 已知冲突修复：PyPI 的 crypto 空壳包会抢占 Crypto 命名空间，
    # 导致 from Crypto.Protocol.KDF import PBKDF2 失败。仅保留 pycryptodome。
    Write-Host "  检查 Crypto 命名空间冲突..."
    & $pyExe -c "from Crypto.Protocol.KDF import PBKDF2" 2>$null
    if ($LASTEXITCODE -ne 0) {
        Write-Warn "检测到 Crypto 导入异常，正在修复（卸载空壳包 crypto，重装 pycryptodome）..."
        & $pyExe -m pip uninstall -y crypto 2>$null | Out-Null
        & $pyExe -m pip install --force-reinstall pycryptodome -i https://pypi.tuna.tsinghua.edu.cn/simple 2>$null | Out-Null
        & $pyExe -c "from Crypto.Protocol.KDF import PBKDF2" 2>$null
        if ($LASTEXITCODE -eq 0) { Write-Ok "Crypto 冲突已修复" }
        else { Write-Warn "Crypto 冲突修复后仍导入失败，请手动检查加密库" }
    } else {
        Write-Ok "Crypto 命名空间正常"
    }
} else {
    Write-Step "跳过依赖安装 (-SkipInstall)"
}

# ---------- 4b. 依赖体检（无论是否跳过安装都执行） ----------
# 校验两个已知缺陷项：python-docx 缺失、Crypto 命名空间被空壳包污染
Write-Step "依赖体检"
& $pyExe -c "import docx" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Warn "缺少 python-docx（exporter 导出 DOCX 必需），正在自动安装..."
    & $pyExe -m pip install python-docx -i https://pypi.tuna.tsinghua.edu.cn/simple 2>$null | Out-Null
    & $pyExe -c "import docx" 2>$null
    if ($LASTEXITCODE -eq 0) { Write-Ok "python-docx 已安装" }
    else { Write-Warn "python-docx 安装失败，改为仅影响 DOCX 导出" }
} else { Write-Ok "python-docx 正常" }

& $pyExe -c "from Crypto.Protocol.KDF import PBKDF2" 2>$null
if ($LASTEXITCODE -ne 0) {
    Write-Warn "Crypto 命名空间被污染，正在修复..."
    & $pyExe -m pip uninstall -y crypto 2>$null | Out-Null
    & $pyExe -m pip install --force-reinstall pycryptodome -i https://pypi.tuna.tsinghua.edu.cn/simple 2>$null | Out-Null
    & $pyExe -c "from Crypto.Protocol.KDF import PBKDF2" 2>$null
    if ($LASTEXITCODE -eq 0) { Write-Ok "Crypto 冲突已修复" }
    else {
        Write-Err "无法修复 Crypto 冲突。请手动执行："
        Write-Err "  $pyExe -m pip uninstall -y crypto"
        Write-Err "  $pyExe -m pip install --force-reinstall pycryptodome"
        exit 1
    }
} else { Write-Ok "Crypto 命名空间正常" }

# 完整解密链校验
& $pyExe -c "from wxManager.decrypt import get_info_v4, get_info_v3; from wxManager import Me; print('ok')" 2>$null
if ($LASTEXITCODE -eq 0) { Write-Ok "解密模块链导入正常" }
else { Write-Warn "解密模块导入异常，请检查上述依赖告警" }

# ---------- 5. 检测微信版本 ----------
Write-Step "检测本机微信版本"

# 微信进程是否存在
$wxProc = Get-Process -Name "WeChat", "Weixin" -ErrorAction SilentlyContinue
if (-not $wxProc) {
    Write-Warn "未检测到微信进程！"
    Write-Err  "请先启动并登录 PC 版微信，再运行本脚本（必须保持微信运行状态）。"
    exit 1
}
Write-Ok "检测到微信进程: $(($wxProc | Select-Object -First 1).ProcessName) (PID=$(($wxProc | Select-Object -First 1).Id))"

# 尝试定位微信安装目录，判断 4.0 (xwechat_files) 还是 3.x (WeChat Files)
$wxRoot = $null
$docRoot = [Environment]::GetFolderPath("MyDocuments")

$proc   = $wxProc | Select-Object -First 1
$procPath = $proc.Path
$procName = $proc.ProcessName

# 读取微信可执行文件的真实版本号（最可靠信号）
$procVer = $null
if ($procPath -and (Test-Path $procPath)) {
    $procVer = (Get-Item $procPath -ErrorAction SilentlyContinue).VersionInfo.ProductVersion
}

# 数据目录候选（注意：微信 4.0 数据目录多为 xwechat_files，
# 但历史遗留的 WeChat Files 目录可能仍存在，故不作为主判据）
$v4Dir = Join-Path $docRoot "xwechat_files"
$v3Dir = Join-Path $docRoot "WeChat Files"

Write-Host "  进程名  : $procName"
Write-Host "  进程路径: $procPath"
if ($procVer) { Write-Host "  文件版本: $procVer" }

$detected  = $null
$detectWhy = ""

if ($ForceV4) {
    $detected = 4; $detectWhy = "命令行强制 (-ForceV4)"
} elseif ($ForceV3) {
    $detected = 3; $detectWhy = "命令行强制 (-ForceV3)"
} else {
    # 判据优先级 1：可执行文件版本号（最可信）
    if ($procVer -and $procVer -match '^(\d+)\.') {
        $major = [int]$Matches[1]
        if ($major -ge 4) {
            $detected = 4; $detectWhy = "可执行文件版本 $procVer >= 4.0"
        } elseif ($major -eq 3) {
            $detected = 3; $detectWhy = "可执行文件版本 $procVer 属于 3.x"
        }
    }

    # 判据优先级 2：进程名（Weixin=4.0 / WeChat=3.x）
    if (-not $detected) {
        if ($procName -eq "Weixin") {
            $detected = 4; $detectWhy = "进程名为 Weixin（微信4.0专用进程名）"
        } elseif ($procName -eq "WeChat") {
            $detected = 3; $detectWhy = "进程名为 WeChat（微信3.x进程名）"
        }
    }

    # 判据优先级 3：4.0 数据目录是否存在
    if (-not $detected -and (Test-Path $v4Dir)) {
        $detected = 4; $detectWhy = "存在 4.0 数据目录 $v4Dir"
    }

    # 判据优先级 4：进程安装路径特征
    if (-not $detected -and $procPath -match "\\Weixin\\|xwechat") {
        $detected = 4; $detectWhy = "安装路径含 \\Weixin\\ 或 xwechat"
    }

    # 兜底
    if (-not $detected) {
        $detected = 3; $detectWhy = "无明确信号，默认按微信 3.x 处理"
        Write-Warn "未能可靠判定微信版本，将按 3.x 尝试。若失败请用 -ForceV4 重跑。"
    }
}

$color = if ($detected -eq 4) { "Green" } else { "Yellow" }
Write-Host "  最终使用微信版本: $detected.x  (判据: $detectWhy)" -ForegroundColor $color

if ($detected -eq 4 -and (Test-Path $v3Dir) -and -not (Test-Path $v4Dir)) {
    Write-Warn "注意：仅发现 3.x 的 WeChat Files 目录，但已按 4.0 处理。"
    Write-Warn "若解密失败，请确认微信 4.0 是否已正常登录并产生聊天数据。"
}

# ---------- 6. 生成解密脚本并运行 ----------
Write-Step "生成并运行解密脚本"
$decryptScript = Join-Path $ScriptDir "example\_run_decrypt.py"

$callV3 = if ($detected -eq 3) { "dump_v3()" } else { "# dump_v3()" }
$callV4 = if ($detected -eq 4) { "dump_v4()" } else { "# dump_v4()" }

$content = @"
#!/usr/bin/env python
# -*- coding: utf-8 -*-
# 本文件由 run.ps1 自动生成，请勿手动修改
import json, os
from multiprocessing import freeze_support

from wxManager import Me
from wxManager.decrypt import get_info_v4, get_info_v3
from wxManager.decrypt.decrypt_dat import get_decode_code_v4
from wxManager.decrypt import decrypt_v4, decrypt_v3

def dump_v3():
    version_list_path = os.path.join(os.path.dirname(__file__), '..', 'wxManager', 'decrypt', 'version_list.json')
    with open(version_list_path, "r", encoding="utf-8") as f:
        version_list = json.loads(f.read())
    r_3 = get_info_v3(version_list)
    for wx_info in r_3:
        print(wx_info)
        me = Me()
        me.wx_dir = wx_info.wx_dir
        me.wxid = wx_info.wxid
        me.name = wx_info.nick_name
        info_data = me.to_json()
        output_dir = wx_info.wxid
        key = wx_info.key
        if not key:
            print('error! 未找到key，请重启微信后再试')
            continue
        decrypt_v3.decrypt_db_files(key, src_dir=wx_info.wx_dir, dest_dir=output_dir)
        with open(os.path.join(output_dir, 'Msg', 'info.json'), 'w', encoding='utf-8') as f:
            json.dump(info_data, f, ensure_ascii=False, indent=4)
        print(f'数据库解析成功，在{os.path.join(output_dir, "Msg")}路径下')

def dump_v4():
    r_4 = get_info_v4()
    for wx_info in r_4:
        print(wx_info)
        me = Me()
        me.wx_dir = wx_info.wx_dir
        me.wxid = wx_info.wxid
        me.name = wx_info.nick_name
        me.xor_key = get_decode_code_v4(wx_info.wx_dir)
        info_data = me.to_json()
        output_dir = wx_info.wxid
        key = wx_info.key
        if not key:
            print('error! 未找到key，请重启微信后再试')
            continue
        decrypt_v4.decrypt_db_files(key, src_dir=wx_info.wx_dir, dest_dir=output_dir)
        with open(os.path.join(output_dir, 'db_storage', 'info.json'), 'w', encoding='utf-8') as f:
            json.dump(info_data, f, ensure_ascii=False, indent=4)
        print(f'数据库解析成功，在{os.path.join(output_dir, "db_storage")}路径下')

if __name__ == '__main__':
    freeze_support()
    $callV3
    $callV4
"@

Set-Content -Path $decryptScript -Value $content -Encoding UTF8
Write-Ok "已生成解密脚本: $decryptScript"

# 关键：脚本位于 example/ 子目录，需将项目根目录加入 PYTHONPATH，
# 否则 Python 以脚本所在目录作为 sys.path[0]，无法 import 根目录下的 wxManager
$prevPythonPath  = $env:PYTHONPATH
$prevPythonIOEnc = $env:PYTHONIOENCODING
$env:PYTHONPATH = if ($prevPythonPath) { "$ScriptDir;$prevPythonPath" } else { $ScriptDir }
$env:PYTHONIOENCODING = "utf-8"   # 避免中文日志在 GBK 控制台变成乱码

Push-Location (Join-Path $ScriptDir "example")
try {
    & $pyExe $decryptScript
    $exitCode = $LASTEXITCODE
} finally {
    Pop-Location
    $env:PYTHONPATH        = $prevPythonPath    # 还原环境，避免污染后续步骤
    $env:PYTHONIOENCODING  = $prevPythonIOEnc
}

if ($exitCode -ne 0) {
    Write-Err "解密脚本执行失败 (退出码 $exitCode)"
    Write-Warn "排查建议："
    Write-Warn "  1) 务必以【管理员身份】运行 PowerShell —— 读取微信内存 key 必须管理员权限"
    Write-Warn "  2) 确认微信已登录并保持运行，不要处于启动/更新状态"
    Write-Warn "  3) 关闭可能拦截内存读取的安全软件，或将本程序加入白名单"
    Write-Warn "  4) 重启微信，必要时重启电脑后重试"
    Write-Warn "  5) 若提示『未找到 key』，通常是权限不足或微信未完全登录"
    exit 1
}

# ---------- 7. 校验产物 ----------
Write-Step "校验解密产物"
$dbRoots = Get-ChildItem -Path $ScriptDir -Directory -Filter "wxid_*" -ErrorAction SilentlyContinue

$foundDb = $false
if ($dbRoots) {
    foreach ($root in $dbRoots) {
        $dbStorage = Join-Path $root.FullName "db_storage"
        $msgDir    = Join-Path $root.FullName "Msg"
        if (Test-Path $dbStorage) {
            Write-Ok "$($root.Name)  →  db_storage (微信4.0)"
            if (-not $env:MT_DB_DIR) {
                $env:MT_DB_DIR     = $dbStorage
                $env:MT_DB_VERSION = 4
            }
            $foundDb = $true
        } elseif (Test-Path $msgDir) {
            Write-Ok "$($root.Name)  →  Msg (微信3.x)"
            if (-not $env:MT_DB_DIR) {
                $env:MT_DB_DIR     = $msgDir
                $env:MT_DB_VERSION = 3
            }
            $foundDb = $true
        } else {
            Write-Warn "$($root.Name)  →  未找到 db_storage / Msg"
        }
    }
}

if (-not $foundDb) {
    Write-Host ""
    Write-Err "解密未产生有效数据库。最可能的原因："
    Write-Err "  1) 未使用【管理员权限】运行 —— 这是本项目最高频的失败原因。"
    Write-Err "     请关闭窗口，右键 PowerShell『以管理员身份运行』后重跑本脚本。"
    Write-Err "  2) 微信未完全登录或正处于启动/更新状态 —— 待微信完全就绪后重启本脚本。"
    Write-Err "  3) 安全软件拦截了内存读取 —— 将本程序/Python 加入白名单。"
    Write-Err "  4) 若日志出现『未找到key』，重启微信（必要时重启电脑）后再试。"
    Write-Host ""
    exit 1
}

# ---------- 8. 完成提示 ----------
Write-Host "`n=============================================" -ForegroundColor Green
Write-Host "  解密完成！" -ForegroundColor Green
Write-Host "=============================================" -ForegroundColor Green
Write-Host "数据库路径 (MT_DB_DIR)    : $env:MT_DB_DIR"
Write-Host "数据库版本 (MT_DB_VERSION): $env:MT_DB_VERSION"
Write-Host "`n下一步：运行联系人查看 / 导出"
Write-Host "  下一步脚本 (3-exporter 改造版) 将自动读取上述环境变量。" -ForegroundColor Cyan
Write-Host "  也可先手动验证: example\2-contact.py"
Write-Host ""
