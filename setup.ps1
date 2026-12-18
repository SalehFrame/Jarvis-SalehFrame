param([switch]$NoLaunch)
# Jarvis installer. Safe to stop and run again: every step checks what is already installed.
$ErrorActionPreference = 'Continue'
Set-Location $PSScriptRoot
[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$ProgressPreference = 'SilentlyContinue'

# A click inside this window freezes the output (QuickEdit). Turn it off.
try {
    Add-Type -Namespace Native -Name ConMode -MemberDefinition @'
[DllImport("kernel32.dll")] public static extern System.IntPtr GetStdHandle(int n);
[DllImport("kernel32.dll")] public static extern bool GetConsoleMode(System.IntPtr h, out uint m);
[DllImport("kernel32.dll")] public static extern bool SetConsoleMode(System.IntPtr h, uint m);
'@
    $hIn = [Native.ConMode]::GetStdHandle(-10)
    [uint32]$mode = 0
    if ([Native.ConMode]::GetConsoleMode($hIn, [ref]$mode)) {
        [void][Native.ConMode]::SetConsoleMode($hIn, [uint32](($mode -band [uint32]4294967103) -bor [uint32]128))
    }
} catch {}

$agree = '--accept-source-agreements', '--accept-package-agreements'
$winget = Get-Command winget -ErrorAction SilentlyContinue
if (-not (Test-Path config.json)) { Copy-Item config.default.json config.json }
$config = Get-Content config.json -Raw -Encoding UTF8 | ConvertFrom-Json
$mirrors = Get-Content mirrors.json -Raw | ConvertFrom-Json
function Save-Config { $config | ConvertTo-Json -Depth 6 | Set-Content config.json -Encoding UTF8 }
if ($config.proxy -like 'http*') {
    $env:HTTP_PROXY = $config.proxy; $env:HTTPS_PROXY = $config.proxy; $env:NO_PROXY = 'localhost,127.0.0.1'
    [Net.WebRequest]::DefaultWebProxy = New-Object Net.WebProxy($config.proxy, $true)   # $true: never use the proxy for localhost
}

if (-not $config.models_chosen) {
    Add-Type -AssemblyName System.Windows.Forms, System.Drawing
    $form = New-Object Windows.Forms.Form -Property @{ Text = 'Jarvis Setup - SalehFrame'; ClientSize = '420,350'; StartPosition = 'CenterScreen'; BackColor = 'Black'; ForeColor = 'White'; TopMost = $true; Font = (New-Object Drawing.Font('Tahoma', 10)) }
    $logo = New-Object Windows.Forms.PictureBox -Property @{ ImageLocation = "$PSScriptRoot\logo.png"; SizeMode = 'Zoom'; Bounds = '30,10,360,140' }
    function New-Choice($label, $items, $top) {
        $l = New-Object Windows.Forms.Label -Property @{ Text = $label; Bounds = "20,$top,380,40" }
        $c = New-Object Windows.Forms.ComboBox -Property @{ DropDownStyle = 'DropDown'; Bounds = "20,$($top + 42),380,28" }
        $c.Items.AddRange([object[]]$items); $c.SelectedIndex = 0
        $form.Controls.AddRange(@($l, $c)); $c
    }
    $llm = New-Choice 'Offline AI model (you can also type any Ollama model name)' @('qwen3:4b (2.5 GB) - recommended', 'qwen3:1.7b (1.4 GB) - faster', 'qwen3:8b (5.2 GB) - stronger, slower', 'none - no local model, API only') 150
    $stt = New-Choice 'Speech recognition model' @('large-v3-turbo (1.6 GB) - best', 'small (0.5 GB) - faster', 'base (0.15 GB) - light') 230
    $ok = New-Object Windows.Forms.Button -Property @{ Text = 'Continue'; Bounds = '130,305,160,34'; BackColor = '#8cff00'; ForeColor = 'Black'; DialogResult = 'OK' }
    $form.Controls.AddRange(@($logo, $ok)); $form.AcceptButton = $ok
    [void]$form.ShowDialog()
    $model = ($llm.Text.Trim() -split '\s+')[0]
    if ($model -eq 'none') { $config.active = 'avalai' } elseif ($model) { $config.providers.ollama.model = $model }
    $whisper = ($stt.Text.Trim() -split '\s+')[0]
    if ($whisper) { $config.whisper_model = $whisper }
    $config | Add-Member -Force -NotePropertyName models_chosen -NotePropertyValue $true
    Save-Config
}
$model = $config.providers.ollama.model
$useOllama = ($config.active -eq 'ollama')
$venv = '.venv\Scripts\python.exe'
$reqHash = (Get-FileHash requirements.txt).Hash

# ---- progress bookkeeping (sizes in MB) ----
$sizes = @{ python = 30; ollama = 1500; libs = 350; voices = 130; speech = 1600; model = 2500; exe = 5 }
if ($config.whisper_model -eq 'small') { $sizes.speech = 500 } elseif ($config.whisper_model -eq 'base') { $sizes.speech = 150 }
if ($model -eq 'qwen3:1.7b') { $sizes.model = 1400 } elseif ($model -eq 'qwen3:8b') { $sizes.model = 5200 }
if (-not $useOllama) { $sizes.ollama = 0; $sizes.model = 0 }
$total = ($sizes.Values | Measure-Object -Sum).Sum
$script:done = 0; $script:workMb = 0; $script:workSec = 0; $t0 = Get-Date

function Fmt($sec) { '{0:00}:{1:00}' -f [int][math]::Floor($sec / 60), [int]($sec % 60) }
function Report($text) {
    $pct = [int](100 * $script:done / $total)
    $eta = 'calculating'
    if ($script:workMb -gt 50 -and $script:workSec -gt 10) { $eta = Fmt (($total - $script:done) / ($script:workMb / $script:workSec)) }
    $Host.UI.RawUI.WindowTitle = "Jarvis setup $pct%"
    Write-Host ("[{0,3}%] {1}   |  elapsed {2}  |  remaining about {3}" -f $pct, $text, (Fmt ((Get-Date) - $t0).TotalSeconds), $eta) -ForegroundColor Cyan
}
function Run-Step($name, $label, [scriptblock]$check, [scriptblock]$action, [bool]$optional = $false) {
    Report $label
    if ([bool](& $check)) { $script:done += $sizes[$name]; Write-Host '        already done, skipped'; return }
    $began = Get-Date
    & $action | Out-Host
    if (-not [bool](& $check)) {
        if ($optional) { Write-Host "        WARNING: '$label' did not finish. Run install.bat again later to retry." -ForegroundColor Yellow }
        else { throw "$label failed" }
    }
    $script:workSec += ((Get-Date) - $began).TotalSeconds
    $script:workMb += $sizes[$name]
    $script:done += $sizes[$name]
}

# ---- helpers ----
function Find-First($paths) { $paths | Where-Object { Test-Path $_ } | Select-Object -First 1 }
function Find-Python { Find-First "$env:LOCALAPPDATA\Programs\Python\Python314\python.exe", "$env:ProgramFiles\Python314\python.exe" }
function Find-Ollama {
    $cmd = Get-Command ollama -ErrorAction SilentlyContinue
    if ($cmd) { return $cmd.Source }
    Find-First "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe"
}
function Test-Venv {
    if (-not (Test-Path $venv)) { return $false }
    & $venv -c "import sys; sys.exit(0 if sys.version_info[:2] == (3, 14) else 1)" 2>$null | Out-Null
    return ($LASTEXITCODE -eq 0)
}
function Test-Sig($file, $signer) {
    $s = Get-AuthenticodeSignature $file
    return ($s.Status -eq 'Valid' -and $s.SignerCertificate.Subject -match $signer)
}
function Get-File($url, $file) {
    if (Get-Command curl.exe -ErrorAction SilentlyContinue) {
        # --fail: HTTP errors are errors; speed-limit/time: give up on a stalled connection instead of waiting forever
        & curl.exe -L -f -C - --retry 5 --retry-delay 3 --connect-timeout 20 --speed-limit 10000 --speed-time 60 -o $file $url
        return $LASTEXITCODE
    }
    Invoke-WebRequest $url -OutFile $file -UseBasicParsing
    return 0
}
function Install-Exe($urls, $name, $signer, $argList) {
    $dir = Join-Path $env:TEMP 'jarvis-dl'
    New-Item -ItemType Directory -Force $dir | Out-Null
    foreach ($f in @((Join-Path $PSScriptRoot $name), (Join-Path $dir $name))) {   # a file you copied here by hand is used first
        if ((Test-Path $f) -and (Test-Sig $f $signer)) { Start-Process $f -ArgumentList $argList -Wait; return }
    }
    $file = Join-Path $dir $name
    foreach ($url in $urls) {
        Write-Host "        downloading $url"
        try { $rc = Get-File $url $file } catch { Write-Host "        failed: $_"; continue }
        if ($rc -ne 0) {
            if ($rc -eq 22 -or $rc -eq 33) { Remove-Item $file -ErrorAction SilentlyContinue }   # not found, or a broken partial file
            Write-Host '        download failed or stalled, trying next source'
            continue
        }
        if (Test-Sig $file $signer) { Start-Process $file -ArgumentList $argList -Wait; return }
        Write-Host '        invalid file, trying next source'
        Remove-Item $file -ErrorAction SilentlyContinue
    }
}
function Run-Winget($wargs, $seconds) {
    if (-not $winget) { return }
    try { $p = Start-Process winget -ArgumentList ($wargs + $agree) -NoNewWindow -PassThru } catch { Write-Host '        winget is not usable here, skipped'; return }
    if (-not $p.WaitForExit($seconds * 1000)) {
        try { $p.Kill() } catch {}
        Write-Host '        winget took too long, skipped'
    }
}
function Maybe-Upgrade($id) {
    if (-not $winget) { return }
    $stamp = ".upgrade-$id"
    if ((Test-Path $stamp) -and (((Get-Date) - (Get-Item $stamp).LastWriteTime).TotalDays -lt 7)) { return }
    Run-Winget @('upgrade', '-e', '--id', $id) 300
    Set-Content $stamp (Get-Date)
}
function Ensure-Ollama {
    $o = Find-Ollama
    if (-not $o) { return }
    try { Invoke-WebRequest 'http://localhost:11434' -UseBasicParsing -TimeoutSec 3 | Out-Null; return } catch {}
    Start-Process $o -ArgumentList 'serve' -WindowStyle Hidden
    foreach ($i in 1..15) {
        Start-Sleep 1
        try { Invoke-WebRequest 'http://localhost:11434' -UseBasicParsing -TimeoutSec 3 | Out-Null; return } catch {}
    }
}
function Get-PythonVersions {
    # newest 3.14.x patch numbers, read from the first mirror that answers
    foreach ($m in $mirrors.python) {
        try {
            $page = (Invoke-WebRequest "$m/" -UseBasicParsing -TimeoutSec 20).Content
            $nums = [regex]::Matches($page, '3\.14\.(\d+)/') | ForEach-Object { [int]$_.Groups[1].Value } | Sort-Object -Descending -Unique
            if ($nums) { return @($nums) }
        } catch {}
    }
    return @(0)
}
function Fetch($what) {
    foreach ($endpoint in $mirrors.huggingface) {
        $env:HF_ENDPOINT = $endpoint; $env:HF_HUB_DISABLE_XET = '1'; $env:HF_HUB_DOWNLOAD_TIMEOUT = '60'
        Write-Host "        source: $endpoint"
        & $venv fetch_models.py $what
        if ($LASTEXITCODE -eq 0) { return }
    }
}

try {
    Write-Host ''
    Write-Host 'Jarvis setup. You can close this window at any time and run install.bat again; it continues where it stopped.' -ForegroundColor Green
    Write-Host 'Please do not click inside this window.'
    Write-Host ''
    if (Find-Python) { Maybe-Upgrade 'Python.Python.3.14' }
    Run-Step 'python' '[1/7] Python' { [bool](Find-Python) } {
        foreach ($patch in (Get-PythonVersions | Select-Object -First 6)) {
            if (Find-Python) { break }
            $v = "3.14.$patch"
            $urls = $mirrors.python | ForEach-Object { "$_/$v/python-$v-amd64.exe" }
            Install-Exe $urls "python-$v-amd64.exe" 'Python Software Foundation' @('/passive', 'PrependPath=1')
        }
        if (-not (Find-Python)) { Run-Winget @('install', '-e', '--id', 'Python.Python.3.14') 600 }
    }
    Run-Step 'libs' '[2/7] Python libraries' {
        (Test-Venv) -and (Test-Path .venv\libs.ok) -and ((Get-Content .venv\libs.ok -ErrorAction SilentlyContinue) -eq $reqHash)
    } {
        if (-not (Test-Venv)) {
            if (Test-Path .venv) { Remove-Item .venv -Recurse -Force }
            & (Find-Python) -m venv .venv
        }
        foreach ($index in $mirrors.pip) {
            Write-Host "        source: $index"
            & $venv -m pip install -U --timeout 30 --retries 2 -i $index pip
            & $venv -m pip install --timeout 30 --retries 2 -i $index -r requirements.txt
            if ($LASTEXITCODE -eq 0) { Set-Content .venv\libs.ok $reqHash; break }
        }
    }
    Run-Step 'voices' '[3/7] Offline voices' { & $venv fetch_models.py voices check *> $null; $LASTEXITCODE -eq 0 } { Fetch 'voices' } $true
    Run-Step 'speech' '[4/7] Speech recognition model' { & $venv fetch_models.py speech check *> $null; $LASTEXITCODE -eq 0 } { Fetch 'speech' } $true
    Run-Step 'exe' '[5/7] Jarvis.exe' { Test-Path Jarvis.exe } {
        $code = @"
using System; using System.Diagnostics; using System.IO;
class Launcher {
    static void Main() {
        string dir = AppDomain.CurrentDomain.BaseDirectory;
        string py = Path.Combine(dir, @".venv\Scripts\python.exe");
        if (!File.Exists(py)) { Console.WriteLine("Run install.bat first."); Console.ReadKey(); return; }
        var info = new ProcessStartInfo(py, "ui.py"); info.WorkingDirectory = dir; info.UseShellExecute = false;
        var p = Process.Start(info); p.WaitForExit();
        if (p.ExitCode != 0) { Console.WriteLine("Jarvis stopped. Press any key."); Console.ReadKey(); }
    }
}
"@
        $cp = New-Object System.CodeDom.Compiler.CompilerParameters
        $cp.GenerateExecutable = $true
        $cp.OutputAssembly = "$PSScriptRoot\Jarvis.exe"
        $cp.CompilerOptions = "/win32icon:`"$PSScriptRoot\SF.ico`""
        [void]$cp.ReferencedAssemblies.Add('System.dll')
        Add-Type -TypeDefinition $code -CompilerParameters $cp
    }
    # The big, slow downloads come last, so Jarvis is already usable (with an online API) if they fail.
    if ($useOllama) {
        if (Find-Ollama) { Maybe-Upgrade 'Ollama.Ollama' }
        Run-Step 'ollama' '[6/7] Ollama (local AI engine, about 1.5 GB)' { [bool](Find-Ollama) } {
            Install-Exe $mirrors.ollama 'OllamaSetup.exe' 'Ollama' '/SILENT'
            if (-not (Find-Ollama)) { Run-Winget @('install', '-e', '--id', 'Ollama.Ollama') 900 }
        } $true
        Run-Step 'model' "[7/7] AI model $model" {
            Ensure-Ollama
            $o = Find-Ollama
            [bool]($o -and (@((& $o list 2>$null) -match [regex]::Escape($model)).Count -gt 0))
        } {
            Ensure-Ollama
            $o = Find-Ollama
            if (-not $o) { return }
            & $o pull $model
            if ($LASTEXITCODE -ne 0 -and $model -eq 'qwen3:4b') {
                foreach ($m in $mirrors.model) { & $o pull $m; if ($LASTEXITCODE -eq 0) { & $o cp $m $model; break } }
            }
        } $true
    }
} catch {
    Write-Host ''
    Write-Host "ERROR: $_" -ForegroundColor Red
    Write-Host 'Run install.bat again to continue where it stopped.' -ForegroundColor Yellow
    exit 1
}
$script:done = $total
Report 'Finished'
Write-Host 'Jarvis is installed.' -ForegroundColor Green
if ($useOllama -and -not (Find-Ollama)) { Write-Host 'Ollama is not installed yet. Jarvis opens anyway: choose an online AI in Settings, or put OllamaSetup.exe next to install.bat and run install.bat again.' -ForegroundColor Yellow }
if (-not $NoLaunch -and (Test-Path Jarvis.exe)) { Start-Process "$PSScriptRoot\Jarvis.exe" }
exit 0
