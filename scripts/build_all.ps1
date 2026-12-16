# Rebuild every deliverable: tests -> demo data -> figures -> screenshots -> agile docs -> paper -> PDFs.
# Usage (PowerShell, from the SprintBoard folder):
#   & scripts\build_all.ps1 -Name "Zhang San" -StudentId 2023000000 -Major "CS 2023" -Teacher "Teacher"
#   add -Benchmark to re-run the performance experiments (3-5 minutes)
param([string]$Name = "", [string]$StudentId = "", [string]$Major = "", [string]$Teacher = "", [switch]$Benchmark)
$ErrorActionPreference = "Stop"
$sb = Split-Path -Parent $PSScriptRoot
$ws = Split-Path -Parent $sb
Push-Location $sb
try {
    python -m pytest -q -p no:cacheprovider --cov=sprintboard --cov-branch `
        --cov-report=json:experiments/results/coverage.json --junitxml=experiments/results/junit.xml
    python scripts/seed_demo.py --today 2026-12-10
    if ($Benchmark) { python scripts/benchmark.py }
    $server = Start-Process python -ArgumentList "run.py", "--port", "5058" -PassThru -WindowStyle Hidden
    Start-Sleep 3
    try { python scripts/screenshots.py --base http://127.0.0.1:5058 } finally { Stop-Process -Id $server.Id -Force }
    python scripts/make_figures.py
    $author = if ($Name) { $Name } else { "（姓名）" }
    python scripts/build_agile_docs.py --templates "$ws\素材\课程模板" --out "$ws\敏捷报告" --author $author
    & "$PSScriptRoot\update_fields.ps1" -Files (Get-ChildItem "$ws\敏捷报告\*.docx").FullName -Pdf
    Push-Location "$ws\论文"
    $args2 = @()
    if ($Name) { $args2 += @("--name", $Name) }
    if ($StudentId) { $args2 += @("--student-id", $StudentId) }
    if ($Major) { $args2 += @("--major", $Major) }
    if ($Teacher) { $args2 += @("--teacher", $Teacher) }
    python build_paper.py @args2
    & "$PSScriptRoot\update_fields.ps1" -Files (Resolve-Path ".\论文.docx").Path -Pdf
    Pop-Location
} finally {
    Pop-Location
}

