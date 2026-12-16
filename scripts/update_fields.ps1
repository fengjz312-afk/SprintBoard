# Open .docx files with WPS (or Word): update TOC and all fields, save, optionally export PDF.
# Usage (inside PowerShell):  & scripts\update_fields.ps1 -Files (Get-ChildItem *.docx).FullName -Pdf
param([string[]]$Files, [switch]$Pdf)
foreach ($f in $Files) {
    $full = (Resolve-Path -LiteralPath $f).Path
    $app = $null
    foreach ($prog in "Kwps.Application", "Word.Application") {
        try { $app = New-Object -ComObject $prog; break } catch { }
    }
    if (-not $app) { Write-Error "Neither WPS nor Word is available"; return }
    try {
        $app.Visible = $false
        $app.DisplayAlerts = 0
        $doc = $app.Documents.Open($full)
        foreach ($toc in $doc.TablesOfContents) { $toc.Update() }
        [void]$doc.Fields.Update()
        foreach ($toc in $doc.TablesOfContents) { $toc.Update() }
        $doc.Save()
        if ($Pdf) {
            $pdfPath = [System.IO.Path]::ChangeExtension($full, ".pdf")
            $doc.SaveAs2($pdfPath, 17)
            "PDF  : $pdfPath"
        }
        $doc.Close(0)
        "OK   : $full"
    } catch {
        "FAIL : $full  $_"
    } finally {
        $app.Quit()
        [void][System.Runtime.InteropServices.Marshal]::ReleaseComObject($app)
    }
}

