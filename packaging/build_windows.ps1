param(
    [string]$Python = 'python',
    [ValidateSet('Win10','Win11','Both')][string]$Target = 'Both',
    [string]$Cache = (Join-Path $env:TEMP 'BaoXiaoBuildCache'),
    [string]$Output = ''
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
if (!$Output) { $Output = Join-Path $root 'dist' }
$version = [regex]::Match([IO.File]::ReadAllText("$root\server\main.py"), 'VERSION = "([\d.]+)"').Groups[1].Value
if (!$version -or ![IO.File]::ReadAllText("$PSScriptRoot\version.txt").Contains("'$version'")) {
    throw '请先同步应用版本和 Windows 文件版本。'
}
[void][IO.Directory]::CreateDirectory($Cache)
[void][IO.Directory]::CreateDirectory($Output)
Add-Type -AssemblyName System.IO.Compression.FileSystem

function Get-VerifiedBundle($File, $Url, $Digest) {
    $archive = Join-Path $Cache $File
    if (!(Test-Path -LiteralPath $archive)) {
        & curl.exe --fail --location --silent --show-error --retry 3 --output $archive $Url
        if ($LASTEXITCODE) { throw "下载失败，请清理未完成的缓存后重试 $archive" }
    }
    if ((Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash -ne $Digest) {
        throw "依赖校验失败 $archive"
    }
    return $archive
}

function Build-Window($Platform, $Work) {
    $desktop = Join-Path $Work 'desktop'
    [void][IO.Directory]::CreateDirectory($desktop)
    $icon = "$root\web\assets\app.ico"
    if ($Platform -eq 'Win11') {
        $sdk = Get-VerifiedBundle 'webview2-1.0.3650.58.nupkg' `
            'https://api.nuget.org/v3-flatcontainer/microsoft.web.webview2/1.0.3650.58/microsoft.web.webview2.1.0.3650.58.nupkg' `
            '911A472128C82AC8BAA0C486C23342CC9DD6E7DC50D754E676726642CA065C60'
        [IO.Compression.ZipFile]::ExtractToDirectory($sdk, "$Work\sdk")
        foreach ($dll in @('Core','WinForms')) {
            Copy-Item -LiteralPath "$Work\sdk\lib\net462\Microsoft.Web.WebView2.$dll.dll" -Destination $desktop
        }
        Copy-Item -LiteralPath "$Work\sdk\runtimes\win-x64\native\WebView2Loader.dll","$Work\sdk\LICENSE.txt" -Destination $desktop
        & "$env:SystemRoot\Microsoft.NET\Framework64\v4.0.30319\csc.exe" /nologo /codepage:65001 /target:winexe /platform:x64 /optimize+ `
            "/win32icon:$icon" "/out:$desktop\Assistant.exe" /r:System.Windows.Forms.dll /r:System.Drawing.dll `
            "/r:$desktop\Microsoft.Web.WebView2.Core.dll" "/r:$desktop\Microsoft.Web.WebView2.WinForms.dll" "$PSScriptRoot\Assistant.cs"
        if ($LASTEXITCODE) { throw '独立窗口编译失败。' }
    } else {
        $file = 'electron-v45.8.2-win32-x64.zip'
        $archive = Get-VerifiedBundle $file "https://github.com/electron/electron/releases/download/v45.8.2/$file" `
            '995589212D0DACEB6E37E828DCC565765C343ABA9BF2B7ACBC4F912C8B1BE3B3'
        [IO.Compression.ZipFile]::ExtractToDirectory($archive, "$Work\engine")
        # 保留原始许可证及 Chromium 声明，仅分发中文与英文界面资源。
        Get-ChildItem -LiteralPath "$Work\engine" -File | Copy-Item -Destination $desktop
        [void][IO.Directory]::CreateDirectory("$desktop\locales")
        foreach ($locale in @('zh-CN','zh-TW','en-US')) {
            Copy-Item -LiteralPath "$Work\engine\locales\$locale.pak" -Destination "$desktop\locales"
        }
        $app = "$desktop\resources\app"
        [void][IO.Directory]::CreateDirectory($app)
        Copy-Item -LiteralPath "$PSScriptRoot\desktop.js" -Destination "$app\main.js"
        Copy-Item -LiteralPath $icon -Destination $app
        [IO.File]::WriteAllText("$app\package.json", (@{name='baoxiao';version=$version;main='main.js'} | ConvertTo-Json))
    }
    $env:FAPIAO_DESKTOP_DIR = $desktop
    & $Python -m PyInstaller --noconfirm --distpath "$Work\dist" --workpath "$Work\build" "$PSScriptRoot\报销助手.spec"
    if ($LASTEXITCODE) { throw '打包失败，请查看上方日志。' }
    $exe = Join-Path $Output "BaoXiaoAssistant-v$version-$Platform-x64.exe"
    Copy-Item -LiteralPath "$Work\dist\报销助手.exe" -Destination $exe
    Get-FileHash -LiteralPath $exe -Algorithm SHA256
}

$previous = $env:FAPIAO_DESKTOP_DIR
try {
    foreach ($platform in @('Win10','Win11')) {
        if ($Target -eq 'Both' -or $Target -eq $platform) {
            $work = Join-Path $env:TEMP ('BaoXiaoBuild-' + [guid]::NewGuid().ToString('N'))
            try {
                Build-Window $platform $work
            } finally {
                $dir = [IO.Path]::GetFullPath($work)
                if ((Split-Path $dir -Parent) -eq [IO.Path]::GetFullPath($env:TEMP).TrimEnd('\') -and
                    (Split-Path $dir -Leaf) -match '^BaoXiaoBuild-[a-f0-9]{32}$' -and (Test-Path -LiteralPath $dir)) {
                    Remove-Item -LiteralPath $dir -Recurse -Force
                }
            }
        }
    }
} finally {
    $env:FAPIAO_DESKTOP_DIR = $previous
}
