# Start the saved portal and its local PPT API. Running it again reuses healthy services.
$ErrorActionPreference = 'Stop'
$python = (Get-Command python -CommandType Application | Select-Object -First 1).Source
$logs = Join-Path $PSScriptRoot '.ppt-backend-data'
[void](New-Item -ItemType Directory -Path $logs -Force)

function Start-LocalService($Name, $Port, $Arguments, $HealthPath, $ExpectedField) {
    $uri = "http://127.0.0.1:$Port/$HealthPath"
    function Test-Service {
        try {
            $result = Invoke-RestMethod -Uri $uri -TimeoutSec 2
            return ($result.PSObject.Properties.Name -contains $ExpectedField)
        } catch { return $false }
    }
    if (Test-Service) { return }
    if (Get-NetTCPConnection -LocalPort $Port -State Listen -ErrorAction SilentlyContinue) {
        throw "Port $Port is occupied and $uri did not return the expected response."
    }
    $process = Start-Process -FilePath $python -ArgumentList $Arguments -WorkingDirectory $PSScriptRoot -PassThru -WindowStyle Hidden -RedirectStandardOutput (Join-Path $logs "$Name.stdout.log") -RedirectStandardError (Join-Path $logs "$Name.stderr.log")
    for ($i = 0; $i -lt 90; $i++) {
        if (Test-Service) { return }
        if ($process.HasExited) { break }
        Start-Sleep -Milliseconds 300
    }
    throw "Failed to start $Name. See $logs\$Name.stderr.log"
}

# Reuse OpenCode Go credentials for the verified free provider.
$openCodePathFile = Join-Path $logs 'opencode-path.txt'
if (!$env:PPT_OPENCODE_BIN -and (Test-Path -LiteralPath $openCodePathFile)) {
    $env:PPT_OPENCODE_BIN = (Get-Content -LiteralPath $openCodePathFile -Raw).Trim()
}
if (!$env:PPT_OPENCODE_BIN) {
    $openCodeCommand = Get-Command opencode.exe -ErrorAction SilentlyContinue
    if ($openCodeCommand) { $env:PPT_OPENCODE_BIN = $openCodeCommand.Source }
}
if (!$env:PPT_MODEL_URL -and !$env:PPT_MODEL_PROVIDER) {
    $openCodeConfig = Join-Path ([Environment]::GetFolderPath('UserProfile')) '.config/opencode/opencode.json'
    if ($env:OPENCODE_GO_API_KEY -or $env:PPT_MODEL_KEY -or (Test-Path -LiteralPath $openCodeConfig)) {
        $env:PPT_MODEL_PROVIDER = 'opencode-go-free'
    } elseif ($env:PPT_OPENCODE_BIN) {
        $env:PPT_MODEL_PROVIDER = 'opencode'
    }
}

$imageCredential = Join-Path ([Environment]::GetFolderPath('LocalApplicationData')) 'make_ppt3/aipais.credential'
if (!$env:AIPAIS_API_KEY -and (Test-Path -LiteralPath $imageCredential)) {
    $imageSecret = (Get-Content -Raw -LiteralPath $imageCredential) | ConvertTo-SecureString
    $env:AIPAIS_API_KEY = [System.Net.NetworkCredential]::new('', $imageSecret).Password
}
if (!$env:PPT_AVATAR_URL) {
    $env:PPT_AVATAR_URL = 'http://192.168.1.229:8600'
}

Start-LocalService 'ppt-api' 8010 @('-m', 'uvicorn', 'ppt_backend.main:app', '--host', '127.0.0.1', '--port', '8010') 'health' 'outline_engine'
Start-LocalService 'portal' 8080 @('-u', 'replay_har.py') 'replay/coverage.json' 'routes'
Write-Output 'http://127.0.0.1:8080/'
