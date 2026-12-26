<#
.SYNOPSIS
    FAM Stage 7 — Per-Run FILE_COMMON Archival & Contamination Guard (11 Builds, Timestamp-Aware)
.DESCRIPTION
    Run this script IMMEDIATELY AFTER EACH SINGLE MT5 Strategy Tester run across the
    11 Stage 7 builds:
      Core (7):       S7_R0_CONTROL, S7_R1_REFERENCE, S7_HC1, S7_HC4, S7_HB1, S7_HB5, S7_HHR2
      Research (3):   S7_HB4_STEAM, S7_HC6_STEAM, S7_HB1_NO_DBPS
      Exploratory(1): S7_HB5_T01_SOFT

    Upgrades over Stage 4.1 archival guard:
      1. Supports BOTH plain AND timestamped FAM/RX filenames (e.g., RX_XAUUSD_Features_*.csv,
         Phase5_SignalGate_<RunID>_*.csv, GannSignal*.csv, FAM_R34B_*.csv, FAM_R35D_*.csv).
      2. Exact RunID boundary verification so prefix-similar builds (`S7_HB1` vs `S7_HB1_NO_DBPS`,
         `S7_HB5` vs `S7_HB5_T01_SOFT`) can NEVER collide or cross-contaminate.
      3. Enforces presence of Official MT5 Strategy Tester HTML/XML Report (required by Stage 7
         Validator v4.2 for Official MT5 Equity Drawdown vs CSV Observed Equity Drawdown audit)
         and preserves UTF-16LE/UTF-8 MT5 Tester Journal logs untouched.
      4. Moves ALL exported artifacts out of Common\Files into `<ArchiveRoot>\<BuildName>\common_files\`
         and verifies Common\Files is 100% clean before the next run begins.

.EXAMPLE
    .\archive_stage7_mt5_run.ps1 `
        -BuildName S7_HB5 `
        -ArchiveRoot "D:\FAM_Stage7_MT5_Archives" `
        -Mt5ReportPath "D:\MT5\Reports\FAM_Stage7\S7_HB5\S7_HB5.htm" `
        -TesterLogPath "D:\MT5\Tester\logs\20261215.log"
#>
[CmdletBinding()]
param(
    [Parameter(Mandatory = $true)]
    [ValidateSet(
        "S7_R0_CONTROL", "S7_R1_REFERENCE",
        "S7_HC1", "S7_HC4", "S7_HB1", "S7_HB5", "S7_HHR2",
        "S7_HB4_STEAM", "S7_HC6_STEAM", "S7_HB1_NO_DBPS",
        "S7_HB5_T01_SOFT"
    )]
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

    [switch]$AllowMissingReport,
    [switch]$AllowOverwrite
)

Set-StrictMode -Version Latest
$ErrorActionPreference = "Stop"

Write-Host "=== FAM Stage 7 Per-Run Archival Guard: $BuildName ===" -ForegroundColor Cyan

if (-not (Test-Path -LiteralPath $CommonFilesDir)) {
    throw "CommonFilesDir does not exist: $CommonFilesDir"
}

if (($Mt5ReportPath -eq "") -and ($Mt5ReportXmlPath -eq "") -and (-not $AllowMissingReport)) {
    throw "FAIL-CLOSED: Stage 7 requires Official MT5 Strategy Tester HTML/XML report (-Mt5ReportPath or -Mt5ReportXmlPath) for Official EqDD auditing. Pass -AllowMissingReport ONLY for interim smoke tests."
}

$BuildDir    = Join-Path $ArchiveRoot $BuildName
$DestCommon  = Join-Path $BuildDir "common_files"
$DestReports = Join-Path $BuildDir "mt5_reports"

if ((Test-Path -LiteralPath $BuildDir) -and (-not $AllowOverwrite)) {
    throw "FAIL-CLOSED: Archive folder already exists: $BuildDir (pass -AllowOverwrite only if re-running intentionally)."
}

# 1. Verify SignalGate uniqueness and EXACT BuildName boundary (prevents S7_HB1 matching S7_HB1_NO_DBPS!)
$AllGateCsvs = @(Get-ChildItem -LiteralPath $CommonFilesDir -Filter "Phase5_SignalGate_*.csv" -File -ErrorAction SilentlyContinue)
if ($AllGateCsvs.Count -ne 1) {
    throw "FAIL-CLOSED: Expected EXACTLY 1 Phase5_SignalGate_*.csv in Common\Files, found $($AllGateCsvs.Count): $($AllGateCsvs.Name -join ', '). Clean Common\Files before running!"
}
$GateName = $AllGateCsvs[0].Name
$ExpectedRegex = "^Phase5_SignalGate_" + [regex]::Escape($BuildName) + "(\.|_[0-9]{8})"
if ($GateName -notmatch $ExpectedRegex) {
    throw "FAIL-CLOSED: SignalGate file '$GateName' does NOT strictly match BuildName '$BuildName' (regex: $ExpectedRegex)!"
}

# 2. Verify mandatory core RX files exist (plain OR timestamped, exactly 1 each, non-empty)
$MandatoryPatterns = @(
    @{ Label = "RX_Features"; Pattern = "RX_*Features*.csv" },
    @{ Label = "RX_Labels";   Pattern = "RX_*Labels*.csv" }
)
foreach ($mp in $MandatoryPatterns) {
    $MatchesFound = @(Get-ChildItem -LiteralPath $CommonFilesDir -Filter $mp.Pattern -File -ErrorAction SilentlyContinue)
    if ($MatchesFound.Count -ne 1) {
        throw "FAIL-CLOSED: Expected EXACTLY 1 $($mp.Label) matching '$($mp.Pattern)' in Common\Files, found $($MatchesFound.Count): $($MatchesFound.Name -join ', ')"
    }
    if ($MatchesFound[0].Length -le 0) {
        throw "FAIL-CLOSED: Mandatory output is empty (0 bytes): $($MatchesFound[0].FullName)"
    }
}

# 3. Create isolated archive folders
New-Item -ItemType Directory -Path $DestCommon -Force | Out-Null
New-Item -ItemType Directory -Path $DestReports -Force | Out-Null

# 4. Move all FAM/RX/Phase5/Gann/MarketEdge/Step/Profile/PositionOpen/Divergence artifacts out of Common\Files
$Patterns = @(
    "Phase5_SignalGate_*.csv",
    "RX_*",
    "FAM_*",
    "Gann*",
    "Limits_FAM_*",
    "MarketEdge_*",
    "Step1_*",
    "StepPlacement*",
    "PositionOpen*",
    "ProfileStats*",
    "DivergenceCandidates*",
    "FullSetup*"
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

# 5. Copy official MT5 reports & tester journal log (UTF-16LE / UTF-8 preserved byte-for-byte)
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

# 6. Verify Common\Files now has ZERO leftover Phase5/RX/FAM/Gann files
$Leftover = @(Get-ChildItem -LiteralPath $CommonFilesDir -Filter "Phase5_SignalGate_*.csv" -File -ErrorAction SilentlyContinue) +
            @(Get-ChildItem -LiteralPath $CommonFilesDir -Filter "RX_*" -File -ErrorAction SilentlyContinue) +
            @(Get-ChildItem -LiteralPath $CommonFilesDir -Filter "FAM_*" -File -ErrorAction SilentlyContinue)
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
    stage                = "Stage7_Adaptive_Hybrid"
    build_name           = $BuildName
    archived_utc         = (Get-Date).ToUniversalTime().ToString("yyyy-MM-ddTHH:mm:ssZ")
    common_files_cleaned = $true
    moved_file_count     = $MovedCount
    mt5_report_copied    = ($Mt5ReportPath -ne "")
    mt5_xml_copied       = ($Mt5ReportXmlPath -ne "")
    tester_log_copied    = ($TesterLogPath -ne "")
    signal_gate_file     = $GateName
}
$Meta | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath (Join-Path $BuildDir "archive_metadata.json") -Encoding UTF8

Write-Host "OK: Archived $MovedCount FILE_COMMON artifacts for $BuildName -> $BuildDir" -ForegroundColor Green
Write-Host "OK: Common\Files is 100% CLEAN and ready for the next build." -ForegroundColor Green
