# Export every slide to PNG through PowerPoint to check text overflow and layout.
# Requires Microsoft PowerPoint. Keep this file ASCII: Windows PowerShell 5.1 reads
# UTF-8 without a BOM as the ANSI code page.
param(
    [string]$Deck = (Join-Path $PSScriptRoot "..\audio-vdb-overview.pptx"),
    [string]$OutDir = (Join-Path $PSScriptRoot "preview")
)
$Deck = (Resolve-Path $Deck).Path
New-Item -ItemType Directory -Force $OutDir | Out-Null
$app = New-Object -ComObject PowerPoint.Application
try {
    $p = $app.Presentations.Open($Deck, $true, $false, $false)
    $i = 1
    foreach ($slide in $p.Slides) {
        $slide.Export((Join-Path $OutDir ("slide{0:D2}.png" -f $i)), "PNG", 1600, 900)
        $i++
    }
    $p.Close()
} finally {
    # Leave PowerPoint running when other presentations are open, so the user's work is not closed.
    if ($app.Presentations.Count -eq 0) { $app.Quit() }
}
Write-Output "exported $($i - 1) slides to $OutDir"
