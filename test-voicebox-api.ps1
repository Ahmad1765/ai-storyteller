# Voicebox API smoke test (v0.5.0, async generation flow)
# Requires the Voicebox desktop app to be running (API on http://127.0.0.1:17493)

$base = "http://127.0.0.1:17493"
$outDir = Join-Path $PSScriptRoot "test-output"
if (-not (Test-Path $outDir)) { New-Item -ItemType Directory $outDir | Out-Null }

Write-Host "=== 1. Health check ===" -ForegroundColor Cyan
try {
    $health = Invoke-RestMethod "$base/health" -TimeoutSec 5
} catch {
    Write-Host "Cannot reach $base - is the Voicebox app running? Start it and re-run this script." -ForegroundColor Red
    exit 1
}
$health | ConvertTo-Json -Depth 4

Write-Host "`n=== 2. List voice profiles ===" -ForegroundColor Cyan
$profiles = @(Invoke-RestMethod "$base/profiles")
$profiles | ForEach-Object { "{0}  {1}  ({2}/{3})" -f $_.id, $_.name, $_.preset_engine, $_.preset_voice_id }

if ($profiles.Count -eq 0) {
    Write-Host "`nNo voice profiles. Create one, e.g.:" -ForegroundColor Yellow
    Write-Host '  POST /profiles {"name":"Narrator","voice_type":"preset","preset_engine":"kokoro","preset_voice_id":"am_adam","default_engine":"kokoro"}'
    exit 1
}

$profile = $profiles[0]
Write-Host "`n=== 3. Generate speech with profile '$($profile.name)' ===" -ForegroundColor Cyan
$body = @{
    profile_id = $profile.id
    text       = "The old lighthouse keeper lowered his voice. Something is moving out there on the water, he whispered."
    language   = "en"
    engine     = $profile.default_engine
} | ConvertTo-Json

$sw = [System.Diagnostics.Stopwatch]::StartNew()
$gen = Invoke-RestMethod -Method Post "$base/generate" -ContentType "application/json" -Body $body -TimeoutSec 60
Write-Host "Job accepted: $($gen.id) (status: $($gen.status))"

# /generate is async - poll the status endpoint (SSE-style body) until it completes
$status = $gen.status
while ($status -in @("generating", "pending", "queued")) {
    Start-Sleep -Seconds 2
    $raw = Invoke-RestMethod "$base/generate/$($gen.id)/status" -TimeoutSec 15
    $json = ($raw -split "`n" | Where-Object { $_ -like "data:*" } | Select-Object -Last 1) -replace "^data:\s*", ""
    $s = $json | ConvertFrom-Json
    $status = $s.status
    if ($sw.Elapsed.TotalSeconds -gt 600) { Write-Host "Timed out waiting for generation." -ForegroundColor Red; exit 1 }
}
$sw.Stop()

if ($status -ne "completed") {
    Write-Host "Generation ended with status '$status': $($s.error)" -ForegroundColor Red
    exit 1
}
Write-Host ("Generation took {0:N1}s for {1:N2}s of audio" -f $sw.Elapsed.TotalSeconds, $s.duration)

Write-Host "`n=== 4. Download generated audio ===" -ForegroundColor Cyan
$wav = Join-Path $outDir "test-generation.wav"
Invoke-WebRequest "$base/audio/$($gen.id)" -OutFile $wav
Write-Host "Saved: $wav ($((Get-Item $wav).Length) bytes)"

Write-Host "`nAll API tests passed." -ForegroundColor Green
