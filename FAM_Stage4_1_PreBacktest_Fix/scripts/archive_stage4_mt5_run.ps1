<#
.SYNOPSIS
    FAM Stage 4.1 — Per-Run FILE_COMMON Archival & Contamination Guard (Item #11)
.DESCRIPTION
    Run this script IMMEDIATELY AFTER EACH SINGLE MT5 Strategy Tester run
    (R0_CONTROL, R1_M14, R2_M14_NO_DBPS, R3_S01, R4_M15_ADX_ONLY).

    Why this is mandatory:
      - Phase5_SignalGate_<RunID>.csv has a unique name per build, BUT core
        unmodified exporter outputs in Common\Files share fixed filenames:
          * RX_XAUUSD_Features.csv
          * RX_XAUUSD_Labels.csv
          * RX_XAUUSD_Manifest.json
          * RX_XAUUSD_SetupLifecycleEvents.csv
          * FAM_R33_XAUUSD.csv
          * FAM_R34B_*.csv / FAM_R35*.csv / FAM_R36*.csv / MarketEdge_*.csv
      - Running Build N+1 before archiving Build N WILL OVERWRITE those shared
        FILE_COMMON files and contaminate your validation!

    What this script does (fail-closed):
      1. Verifies the target archive directory does NOT already exist (refuses silent overwrite).
      2. Verifies EXACTLY ONE Phase5_SignalGate_*<BuildName>*.csv exists in Common\Files
         and ZERO SignalGate CSVs belonging to other builds exist in Common\Files.
      3. Verifies mandatory RX_XAUUSD_Features.csv and RX_XAUUSD_Labels.csv exist and are non-empty.
      4. MOVES all FAM/RX/Phase5/MarketEdge/Step* files from Common\Files into
         <ArchiveRoot>\<BuildName>\common_files\ so Common\Files is 100% clean for the next run.
      5. Copies the official MT5 Strategy Tester HTML/XML Report and Tester Journal log (if provided).
      6. Generates <ArchiveRoot>\<BuildName>\ARCHIVE_SHA256_MANIFEST.csv and metadata JSON.

.EXAMPLE
    .\archive_stage4_mt5_run.ps1 `
        -BuildName R0_CONTROL `
        -ArchiveRoot "D:\FAM_Stage4_MT5_Archives" `
        -Mt5ReportPath "D:\MT5\Reports\FAM_Stage4\R0_CONTROL\R0_CONTROL.htm" `
        -TesterLogPath "D:\MT5\Tester\logs\20261215.log"
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet("R0_CONTROL", "R1_M14", "R2_M14_NO_DBPS", "R3_S01", "R4_M15_ADX_ONLY")]
    [string]$BuildName,

    [Parameter(Mandatory = $true)]
    [string]$ArchiveRoot,

    [Parameter(Mandatory = $false)]
    [string]$CommonFilesDir = (Join-Path $env:APPDATA "MetaQuotes\Terminal\Common\Files"),

    [Parameter(Mandatory = $false)]
    [string]$Mt5ReportPath = "",

    [Parameter(Mandatory = $false)]
    [string]$Mt5ReportXmlPath = "",

    [Parameter(Mandatory = $false)]
    [string]$TesterLogPath = "",

    [switch]$AllowOverwrite
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

Write-Host "=== FAM Stage 4.1 Per-Run Archival Guard: $BuildName ===" -ForegroundColor Cyan

if (-not (Test-Path -LiteralPath $CommonFilesDir)) {
    throw "CommonFilesDir does not exist: $CommonFilesDir"
}

$BuildDir = Join-Path $ArchiveRoot $BuildName
$DestCommon = Join-Path $BuildDir "common_files"
$DestReports = Join-Path $BuildDir "mt5_reports"

if ((Test-Path -LiteralPath $BuildDir) -and (-not $AllowOverwrite)) {
    throw "FAIL-CLOSED: Archive folder already exists: $BuildDir (pass -AllowOverwrite only if re-running intentionally)."
}

# 1. Verify SignalGate uniqueness and zero cross-run contamination in Common\Files
$AllGateCsvs = @(Get-ChildItem -LiteralPath $CommonFilesDir -Filter "Phase5_SignalGate_*.csv" -File -ErrorAction SilentlyContinue)
if ($AllGateCsvs.Count -ne 1) {
    throw "FAIL-CLOSED: Expected EXACTLY 1 Phase5_SignalGate_*.csv in Common\Files, found $($AllGateCsvs.Count): $($AllGateCsvs.Name -join ', '). Clean Common\Files before running!"
}
if ($AllGateCsvs[0].Name -notlike "*$BuildName*") {
    throw "FAIL-CLOSED: SignalGate file '$($AllGateCsvs[0].Name)' does NOT match BuildName '$BuildName'!"
}

# 2. Verify mandatory core RX files exist and are non-empty
$MandatoryFiles = @("RX_XAUUSD_Features.csv", "RX_XAUUSD_Labels.csv")
foreach ($mf in $MandatoryFiles) {
    $fp = Join-Path $CommonFilesDir $mf
    if (-not (Test-Path -LiteralPath $fp)) {
        throw "FAIL-CLOSED: Mandatory FILE_COMMON output missing: $fp"
    }
    if ((Get-Item -LiteralPath $fp).Length -le 0) {
        throw "FAIL-CLOSED: Mandatory FILE_COMMON output is empty (0 bytes): $fp"
    }
}

# 3. Create isolated archive folders
New-Item -ItemType Directory -Path $DestCommon -Force | Out-Null
New-Item -ItemType Directory -Path $DestReports -Force | Out-Null

# 4. Move all FAM/RX/Phase5/MarketEdge/Step/Profile/PositionOpen artifacts out of Common\Files
$Patterns = @(
    "Phase5_SignalGate_*.csv",
    "RX_*",
    "FAM_*",
    "Limits_FAM_*",
    "MarketEdge_*",
    "Step1_*",
    "StepPlacement*",
    "PositionOpen*",
    "ProfileStats*",
    "DivergenceCandidates*"
)

$MovedCount = 0
foreach ($pat in $Patterns) {
    $Items = @(Get-ChildItem -LiteralPath $CommonFilesDir -Filter $pat -File -ErrorAction SilentlyContinue)
    foreach ($it in $Items) {
        $Target = Join-Path $DestCommon $it.Name
        Move-Item -LiteralPath $it.FullName -Destination $Target -Force
        $MovedCount++
    }
}

if ($MovedCount -lt 3) {
    throw "FAIL-CLOSED: Expected at least 3 moved FILE_COMMON artifacts (SignalGate + Features + Labels), moved only $MovedCount."
}

# 5. Copy official MT5 reports & tester log (if provided)
if ($Mt5ReportPath -ne "") {
    if (-not (Test-Path -LiteralPath $Mt5ReportPath)) { throw "FAIL-CLOSED: Mt5ReportPath not found: $Mt5ReportPath" }
    Copy-Item -LiteralPath $Mt5ReportPath -Destination (Join-Path $DestReports (Split-Path $Mt5ReportPath -Leaf)) -Force
}
if ($Mt5ReportXmlPath -ne "") {
    if (-not (Test-Path -LiteralPath $Mt5ReportXmlPath)) { throw "FAIL-CLOSED: Mt5ReportXmlPath not found: $Mt5ReportXmlPath" }
    Copy-Item -LiteralPath $Mt5ReportXmlPath -Destination (Join-Path $DestReports (Split-Path $Mt5ReportXmlPath -Leaf)) -Force
}
if ($TesterLogPath -ne "") {
    if (-not (Test-Path -LiteralPath $TesterLogPath)) { throw "FAIL-CLOSED: TesterLogPath not found: $TesterLogPath" }
    Copy-Item -LiteralPath $TesterLogPath -Destination (Join-Path $DestReports (Split-Path $TesterLogPath -Leaf)) -Force
}

# 6. Verify Common\Files now has ZERO leftover Phase5/RX files
$Leftover = @(Get-ChildItem -LiteralPath $CommonFilesDir -Filter "Phase5_SignalGate_*.csv" -File -ErrorAction SilentlyContinue) +
            @(Get-ChildItem -LiteralPath $CommonFilesDir -Filter "RX_XAUUSD_*" -File -ErrorAction SilentlyContinue)
if ($Leftover.Count -gt 0) {
    throw "FAIL-CLOSED: Leftover files remain in Common\Files after archival: $($Leftover.Name -join ', ')"
}

# 7. Write SHA-256 manifest for the archived build
$ArchivedFiles = Get-ChildItem -LiteralPath $BuildDir -Recurse -File | Sort-Object FullName
$ManifestRows = foreach ($f in $ArchivedFiles) {
    $hash = (Get-FileHash -LiteralPath $f.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
    $rel  = $f.FullName.Substring($BuildDir.Length + 1).Replace("\", "/")
    [PSCustomObject]@{
        BuildName    = $BuildName
        RelativePath = $rel
        SizeBytes    = $f.Length
        SHA256       = $hash
    }
}
$ManifestPath = Join-Path $BuildDir "ARCHIVE_SHA256_MANIFEST.csv"
$ManifestRows | Export-Csv -LiteralPath $ManifestPath -NoTypeInformation -Encoding UTF8

# 8. Write archive metadata JSON
$Meta = [ordered]@{
    build_name           = $BuildName
    archived_utc         = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
    common_files_cleaned = $true
    moved_file_count     = $MovedCount
    mt5_report_copied    = ($Mt5ReportPath -ne "")
    mt5_xml_copied       = ($Mt5ReportXmlPath -ne "")
    tester_log_copied    = ($TesterLogPath -ne "")
    signal_gate_file     = $AllGateCsvs[0].Name
}
$Meta | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath (Join-Path $BuildDir "archive_metadata.json") -Encoding UTF8

Write-Host "OK: Archived $MovedCount FILE_COMMON artifacts for $BuildName -> $BuildDir" -ForegroundColor Green
Write-Host "OK: Common\Files is 100% CLEAN and ready for the next build." -ForegroundColor Green
