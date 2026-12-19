param([string[]]$Select, [switch]$Yes)
# Jarvis uninstaller. Run uninstall.bat and tick what you want to remove.
# Silent use:  powershell -File uninstall.ps1 -Select app,venv,voices -Yes     (ids are listed in the window)
$ErrorActionPreference = 'Continue'
Set-Location $PSScriptRoot
$onWindows = ($PSVersionTable.PSEdition -ne 'Core') -or $IsWindows
$userHome = [Environment]::GetFolderPath('UserProfile')
$local = [Environment]::GetFolderPath('LocalApplicationData')
$roaming = [Environment]::GetFolderPath('ApplicationData')
$hub = if ($env:HF_HOME) { Join-Path $env:HF_HOME 'hub' } else { Join-Path (Join-Path $userHome '.cache') (Join-Path 'huggingface' 'hub') }
$ollamaData = Join-Path $userHome '.ollama'
$dataNames = @('config.json', 'data.json')

$config = $null
try { $config = Get-Content config.json -Raw -Encoding UTF8 -ErrorAction Stop | ConvertFrom-Json } catch {}
$model = 'qwen3:4b'
if ($config -and $config.providers.ollama.model) { $model = $config.providers.ollama.model }

$ollamaExe = $null
$cmd = Get-Command ollama -ErrorAction SilentlyContinue | Select-Object -First 1
if ($cmd) { $ollamaExe = $cmd.Source }
elseif (Test-Path (Join-Path $local 'Programs\Ollama\ollama.exe')) { $ollamaExe = Join-Path $local 'Programs\Ollama\ollama.exe' }
$ollamaUninstaller = Join-Path $local 'Programs\Ollama\unins000.exe'
$startupFile = ''
if ($roaming) { $startupFile = Join-Path $roaming 'Microsoft\Windows\Start Menu\Programs\Startup\jarvis_start.bat' }

function MB($path) {
    if (-not (Test-Path $path)) { return 0 }
    $sum = (Get-ChildItem $path -Recurse -Force -File -ErrorAction SilentlyContinue | Measure-Object Length -Sum).Sum
    return [int][math]::Round($sum / 1MB)
}
function Test-DataFile($item) { return ($dataNames -contains $item.Name) -or ($item.Name -like 'jarvis.session*') -or ($item.Name -like '*.bad') }
function Ensure-OllamaServer {
    if (-not $ollamaExe) { return }
    & $ollamaExe list *> $null
    if ($LASTEXITCODE -eq 0) { return }
    Start-Process $ollamaExe -ArgumentList 'serve' -WindowStyle Hidden
    Start-Sleep 6
}
function Get-JarvisModels {
    if (-not $ollamaExe) { return @() }
    Ensure-OllamaServer
    $names = @(& $ollamaExe list 2>$null | Select-Object -Skip 1 | ForEach-Object { ($_ -split '\s+')[0] } | Where-Object { $_ })
    $base = $model -replace ':', '-'
    return @($names | Where-Object { $_ -like "$base-jarvis-*" -or $_ -eq $model -or $_ -eq "$model`:latest" -or $_ -like 'modelscope.cn/Qwen/Qwen3-4B-GGUF*' })
}

# ---- what can be removed ----
$appItems = @(Get-ChildItem -Force | Where-Object { $_.Name -notin @('.venv', 'voices', 'uninstall.ps1', 'uninstall.bat') -and -not (Test-DataFile $_) })
$appMB = 0
foreach ($i in $appItems) { $appMB += MB $i.FullName }
$jarvisModels = @(Get-JarvisModels)
$whisperDirs = @()
if (Test-Path $hub) { $whisperDirs = @(Get-ChildItem $hub -Directory -Filter 'models--*faster-whisper*' -ErrorAction SilentlyContinue) }
$whisperMB = 0
foreach ($d in $whisperDirs) { $whisperMB += MB $d.FullName }
$dataMB = 0
foreach ($i in @(Get-ChildItem -Force | Where-Object { Test-DataFile $_ })) { $dataMB += MB $i.FullName }

$items = @()
$items += @{ Id = 'app'; Text = 'Jarvis program files'; Size = $appMB; Default = $true; Danger = $false; Note = 'The scripts, Jarvis.exe, logs and this folder (your settings are kept unless you tick the box below).' }
if (Test-Path .venv) { $items += @{ Id = 'venv'; Text = 'Python libraries of Jarvis'; Size = (MB .venv); Default = $true; Danger = $false; Note = 'The .venv folder. Installing again downloads it again.' } }
if (Test-Path voices) { $items += @{ Id = 'voices'; Text = 'Offline voices'; Size = (MB voices); Default = $true; Danger = $false; Note = 'The Persian and English Piper voices.' } }
if ($dataMB -gt 0 -or (Test-Path config.json)) { $items += @{ Id = 'data'; Text = 'My settings, memory and Telegram login'; Size = $dataMB; Default = $false; Danger = $true; Note = 'config.json (API keys), data.json (notes, reminders) and jarvis.session. Cannot be recovered.' } }
if ($startupFile -and (Test-Path $startupFile)) { $items += @{ Id = 'startup'; Text = 'Start Jarvis with Windows'; Size = 0; Default = $true; Danger = $false; Note = 'Removes the autostart entry.' } }
if ($whisperDirs.Count -gt 0) { $items += @{ Id = 'whisper'; Text = 'Speech recognition models'; Size = $whisperMB; Default = $true; Danger = $false; Note = 'faster-whisper models in the Hugging Face cache.' } }
if ($jarvisModels.Count -gt 0) { $items += @{ Id = 'omodels'; Text = 'AI model(s) Jarvis uses in Ollama'; Size = 0; Default = $true; Danger = $false; Note = ($jarvisModels -join ', ') } }
if ($ollamaExe -or (Test-Path $ollamaUninstaller)) { $items += @{ Id = 'ollama'; Text = 'Ollama program'; Size = 0; Default = $false; Danger = $true; Note = 'Other programs may use Ollama. Its downloaded models stay unless you tick the next box.' } }
if (Test-Path $ollamaData) { $items += @{ Id = 'odata'; Text = 'ALL Ollama models and data (.ollama folder)'; Size = (MB $ollamaData); Default = $false; Danger = $true; Note = 'Includes models you downloaded yourself, not only Jarvis models.' } }
$items += @{ Id = 'python'; Text = 'Python 3.14'; Size = 0; Default = $false; Danger = $true; Note = 'Only if you installed it just for Jarvis. Other programs may need it.' }
$items += @{ Id = 'temp'; Text = 'Installer download cache'; Size = (MB (Join-Path ([IO.Path]::GetTempPath()) 'jarvis-dl')); Default = $true; Danger = $false; Note = 'Temporary installer files.' }

function Show-Gui($list) {
    Add-Type -AssemblyName System.Windows.Forms, System.Drawing
    $form = New-Object Windows.Forms.Form -Property @{ Text = 'Jarvis Uninstall - SalehFrame'; ClientSize = '620,600'; StartPosition = 'CenterScreen'; Font = (New-Object Drawing.Font('Tahoma', 9.5)); TopMost = $true }
    $head = New-Object Windows.Forms.Label -Property @{ Text = 'Choose what to remove:'; Bounds = '16,12,580,26'; Font = (New-Object Drawing.Font('Tahoma', 11, [Drawing.FontStyle]::Bold)) }
    $panel = New-Object Windows.Forms.Panel -Property @{ Bounds = '16,46,588,490'; AutoScroll = $true }
    $boxes = @{}
    $y = 0
    foreach ($it in $list) {
        $color = 'DimGray'
        if ($it.Danger) { $color = 'Firebrick' }
        $cb = New-Object Windows.Forms.CheckBox -Property @{ Text = ('{0}   ({1} MB)' -f $it.Text, $it.Size); Checked = [bool]$it.Default; Bounds = "0,$y,560,24" }
        $note = New-Object Windows.Forms.Label -Property @{ Text = $it.Note; Bounds = "24,$($y + 24),540,34"; ForeColor = $color }
        $panel.Controls.AddRange(@($cb, $note))
        $boxes[$it.Id] = $cb
        $y += 66
    }
    $ok = New-Object Windows.Forms.Button -Property @{ Text = 'Uninstall selected'; Bounds = '360,552,150,34'; DialogResult = 'OK' }
    $cancel = New-Object Windows.Forms.Button -Property @{ Text = 'Cancel'; Bounds = '520,552,84,34'; DialogResult = 'Cancel' }
    $form.Controls.AddRange(@($head, $panel, $ok, $cancel))
    $form.CancelButton = $cancel
    if ($form.ShowDialog() -ne 'OK') { return $null }
    return @($list | Where-Object { $boxes[$_.Id].Checked } | ForEach-Object { $_.Id })
}
function Show-Console($list) {
    Write-Host 'Choose what to remove (default answers are marked [x]):'
    $n = 1
    foreach ($it in $list) {
        $mark = ' '
        if ($it.Default) { $mark = 'x' }
        Write-Host ('  {0,2}) [{1}] {2} ({3} MB) - {4}' -f $n, $mark, $it.Text, $it.Size, $it.Note)
        $n++
    }
    $answer = Read-Host 'Numbers to remove, separated by commas (Enter = the [x] ones, q = cancel)'
    if ($answer -eq 'q') { return $null }
    if (-not $answer.Trim()) { return @($list | Where-Object { $_.Default } | ForEach-Object { $_.Id }) }
    return @($answer -split '[,\s]+' | Where-Object { $_ -match '^\d+$' -and [int]$_ -ge 1 -and [int]$_ -le $list.Count } | ForEach-Object { $list[[int]$_ - 1].Id })
}

# ---- choose ----
$chosen = $null
if ($Select) {
    $chosen = @($Select | ForEach-Object { $_ -split ',' } | Where-Object { $_ })
    if ($chosen -contains 'all') { $chosen = @($items | ForEach-Object { $_.Id }) }
} else {
    try { $chosen = Show-Gui $items } catch { Write-Host "Window not available ($_). Using the text menu."; $chosen = Show-Console $items }
}
if (-not $chosen -or $chosen.Count -eq 0) { Write-Host 'Nothing selected. Nothing was removed.'; exit 0 }
$chosen = @($chosen | Where-Object { $id = $_; $items | Where-Object { $_.Id -eq $id } })
if (-not $Yes -and -not $Select) {
    $names = ($items | Where-Object { $chosen -contains $_.Id } | ForEach-Object { '- ' + $_.Text }) -join "`n"
    try {
        Add-Type -AssemblyName System.Windows.Forms
        if ([Windows.Forms.MessageBox]::Show("These will be removed and cannot be restored:`n`n$names", 'Jarvis Uninstall', 'YesNo', 'Warning') -ne 'Yes') { Write-Host 'Cancelled.'; exit 0 }
    } catch {
        if ((Read-Host "Remove: $($chosen -join ', ')  - type yes to continue") -ne 'yes') { Write-Host 'Cancelled.'; exit 0 }
    }
}

# ---- remove ----
$report = @()
function Do-Step($label, [scriptblock]$work) {
    try { & $work; $script:report += "OK      $label" } catch { $script:report += "FAILED  $label : $_" }
}
function Stop-Procs($filter) {
    Get-Process -ErrorAction SilentlyContinue | Where-Object { $_.Id -ne $PID -and $_.Path -and (& $filter $_) } | Stop-Process -Force -ErrorAction SilentlyContinue
    Start-Sleep 1
}
Do-Step 'stop running Jarvis' { Stop-Procs { param($p) $p.Path.StartsWith($PSScriptRoot, [StringComparison]::OrdinalIgnoreCase) } }
if ($chosen -contains 'omodels' -and $ollamaExe) {
    Do-Step 'remove Jarvis AI models' { Ensure-OllamaServer; foreach ($m in $jarvisModels) { & $ollamaExe rm $m } }
}
if ($chosen -contains 'ollama' -or $chosen -contains 'odata') {
    Do-Step 'stop Ollama' { Stop-Procs { param($p) $p.Name -like 'ollama*' } }
}
if ($chosen -contains 'ollama') {
    Do-Step 'uninstall Ollama' {
        if (Test-Path $ollamaUninstaller) { Start-Process $ollamaUninstaller -ArgumentList '/SILENT' -Wait }
        elseif (Get-Command winget -ErrorAction SilentlyContinue) { winget uninstall -e --id Ollama.Ollama }
        else { throw 'no uninstaller found' }
    }
}
if ($chosen -contains 'odata') { Do-Step 'remove the .ollama folder' { Remove-Item $ollamaData -Recurse -Force } }
if ($chosen -contains 'whisper') { Do-Step 'remove speech models' { foreach ($d in $whisperDirs) { Remove-Item $d.FullName -Recurse -Force } } }
if ($chosen -contains 'startup') { Do-Step 'remove autostart entry' { Remove-Item $startupFile -Force } }
if ($chosen -contains 'temp') { Do-Step 'remove installer cache' { Remove-Item (Join-Path ([IO.Path]::GetTempPath()) 'jarvis-dl') -Recurse -Force -ErrorAction SilentlyContinue; Remove-Item (Join-Path ([IO.Path]::GetTempPath()) 'jarvis-update.cmd') -Force -ErrorAction SilentlyContinue } }
if ($chosen -contains 'venv') { Do-Step 'remove Python libraries' { Remove-Item .venv -Recurse -Force } }
if ($chosen -contains 'voices') { Do-Step 'remove offline voices' { Remove-Item voices -Recurse -Force } }
if ($chosen -contains 'data') {
    Do-Step 'remove settings, memory and Telegram login' { Get-ChildItem -Force | Where-Object { Test-DataFile $_ } | Remove-Item -Force }
}
if ($chosen -contains 'python') {
    Do-Step 'uninstall Python 3.14' {
        if (Get-Command winget -ErrorAction SilentlyContinue) { winget uninstall -e --id Python.Python.3.14 }
        else {
            $e = Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Uninstall\*' -ErrorAction SilentlyContinue | Where-Object { $_.DisplayName -like 'Python 3.14.* (64-bit)' } | Select-Object -First 1
            if (-not $e) { throw 'Python 3.14 was not found' }
            Start-Process cmd -ArgumentList '/c', $e.UninstallString, '/passive' -Wait
        }
    }
}
if ($chosen -contains 'app') {
    Do-Step 'remove Jarvis program files' { foreach ($i in $appItems) { Remove-Item $i.FullName -Recurse -Force } }
    if ($onWindows) {
        # this script and its launcher delete themselves a moment after it exits (the folder only if it is empty)
        $q = '"' + $PSScriptRoot + '"'
        Start-Process cmd -ArgumentList '/c', "ping 127.0.0.1 -n 4 >nul & del /q $q\uninstall.ps1 & del /q $q\uninstall.bat & rmdir $q" -WindowStyle Hidden
    }
}
Write-Host ''
$report | ForEach-Object { Write-Host $_ }
if (-not $Select) { try { [void][Windows.Forms.MessageBox]::Show(($report -join "`n"), 'Jarvis Uninstall') } catch {} }
exit 0
