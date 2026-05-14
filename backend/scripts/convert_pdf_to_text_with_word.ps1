param(
    [Parameter(Mandatory = $true)]
    [string]$PdfPath,
    [Parameter(Mandatory = $true)]
    [string]$OutputPath
)

$word = $null
$doc = $null

try {
    $outDir = Split-Path -Parent $OutputPath
    if (!(Test-Path $outDir)) {
        New-Item -ItemType Directory -Force -Path $outDir | Out-Null
    }

    $word = New-Object -ComObject Word.Application
    $word.Visible = $false
    $word.DisplayAlerts = 0
    $doc = $word.Documents.Open($PdfPath, $false, $true)
    $formatUnicodeText = 7
    $doc.SaveAs([ref]$OutputPath, [ref]$formatUnicodeText)
}
finally {
    if ($doc -ne $null) {
        try { $doc.Close() } catch {}
    }
    if ($word -ne $null) {
        try { $word.Quit() } catch {}
    }
}
