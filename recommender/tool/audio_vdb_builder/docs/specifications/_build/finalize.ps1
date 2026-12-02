# Opens the generated .docx in Word, fills in the table of contents (docx-js
# only writes a placeholder field) and saves it. With -Pdf, also exports a PDF
# for checking the layout.
param(
    [string]$Docx = (Join-Path $PSScriptRoot "..\TAN_audio_VDBBuilder_software_spec_ja_v1.0.docx"),
    [string]$Pdf = ""
)
$Docx = (Resolve-Path $Docx).Path
$word = New-Object -ComObject Word.Application
$word.Visible = $false
$word.DisplayAlerts = 0
try {
    $doc = $word.Documents.Open($Docx)
    foreach ($t in $doc.TablesOfContents) { $t.Update() }
    $doc.Save()
    if ($Pdf) { $doc.ExportAsFixedFormat([System.IO.Path]::GetFullPath($Pdf), 17) }
    $doc.Close()
} finally {
    $word.Quit()
}
"done: $Docx"
