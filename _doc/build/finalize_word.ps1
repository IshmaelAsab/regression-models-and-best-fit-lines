# Update all fields (contents, list of figures, list of tables, SEQ captions, page numbers) in Word and save the .docx.
# PDF: export manually in Word (File > Export > Create PDF/XPS, Options: bookmarks from headings) - automated export
# hangs in this environment.
# Run: powershell -NoProfile -ExecutionPolicy Bypass -File finalize_word.ps1 [docx name]
param([string]$Name = "BestFitLine_Solution_Documentation")
$ErrorActionPreference = "Stop"
$doc_dir = Resolve-Path (Join-Path $PSScriptRoot "..")
$docx = Join-Path $doc_dir "$Name.docx"

$word = New-Object -ComObject Word.Application   # a separate, hidden instance
$word.Visible = $false
$word.DisplayAlerts = 0
try {
    function Log($m) { "{0:HH:mm:ss} {1}" -f (Get-Date), $m }
    $d = $word.Documents.Open($docx, $false, $false, $false)
    Log "opened"
    $word.Options.Pagination = $false
    $d.Fields.Update() | Out-Null
    Log "fields updated"
    $word.Options.Pagination = $true
    foreach ($toc in $d.TablesOfContents) { $toc.Update() }
    foreach ($tof in $d.TablesOfFigures) { $tof.Update() }
    Log "lists updated"
    foreach ($toc in $d.TablesOfContents) { $toc.UpdatePageNumbers() }
    foreach ($tof in $d.TablesOfFigures) { $tof.UpdatePageNumbers() }
    $d.Save()
    Log "saved"
    "pages: " + $d.ComputeStatistics(2)
    "tocs: " + $d.TablesOfContents.Count + "  figure/table lists: " + $d.TablesOfFigures.Count
    $d.Close($false)
}
finally {
    $word.Quit()
    [System.Runtime.InteropServices.Marshal]::ReleaseComObject($word) | Out-Null
}
"saved: $docx"
"next:  export the PDF manually in Word"
