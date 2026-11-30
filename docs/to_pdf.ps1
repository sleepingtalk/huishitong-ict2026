param(
    [string]$Dir = $PSScriptRoot
)

$ErrorActionPreference = "Stop"
$docxFile = Get-ChildItem -Path $Dir -Filter *.docx |
    Where-Object { $_.Name -notlike '~$*' } |
    Sort-Object LastWriteTime -Descending |
    Select-Object -First 1
if (-not $docxFile) { throw "no docx in $Dir" }
$Pdf = [System.IO.Path]::ChangeExtension($docxFile.FullName, ".pdf")

$word = New-Object -ComObject Word.Application
$word.Visible = $false
$word.DisplayAlerts = 0
try {
    $doc = $word.Documents.Open($docxFile.FullName, $false, $false)

    # compact TOC styles so the table of contents fits one page
    foreach ($st in $doc.Styles) {
        if ($st.Name -match '^TOC') {
            $st.Font.Size = 10.5
            $st.ParagraphFormat.SpaceBefore = 0
            $st.ParagraphFormat.SpaceAfter = 2
            $st.ParagraphFormat.LineSpacingRule = 0
        }
    }

    $doc.Fields.Update() | Out-Null
    if ($doc.TablesOfContents.Count -gt 0) {
        $toc = $doc.TablesOfContents.Item(1)
        $toc.Update()
        $toc.Range.Font.Size = 10.5
        $toc.Range.ParagraphFormat.SpaceBefore = 0
        $toc.Range.ParagraphFormat.SpaceAfter = 3
        $toc.Range.ParagraphFormat.LineSpacingRule = 0
    }
    $doc.Repaginate()
    $pages = $doc.ComputeStatistics(2)
    $body = $doc.ComputeStatistics(2)
    $doc.Save()

    for ($i = 0; $i -lt 12; $i++) {
        try {
            if (Test-Path $Pdf) { Remove-Item $Pdf -Force -ErrorAction Stop }
            break
        }
        catch { Start-Sleep -Milliseconds 500 }
    }
    $doc.ExportAsFixedFormat($Pdf, 17, $false, 0, 0, 1, 0, $false, $true, 0, $false, $true, $false)
    $doc.Close(0)
    "PAGES=$pages"
    "DOCX=" + $docxFile.FullName
    "PDF=$Pdf"
}
finally {
    $word.Quit()
    [System.Runtime.InteropServices.Marshal]::ReleaseComObject($word) | Out-Null
}
