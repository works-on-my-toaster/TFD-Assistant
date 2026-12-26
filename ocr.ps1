# Texterkennung von Windows: liest je Zeile ein Bild (Base64), antwortet je Zeile mit JSON.
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false
Add-Type -AssemblyName System.Runtime.WindowsRuntime
[void][Windows.Media.Ocr.OcrEngine, Windows.Foundation, ContentType = WindowsRuntime]
[void][Windows.Graphics.Imaging.BitmapDecoder, Windows.Graphics, ContentType = WindowsRuntime]
$asTask = [System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and
    $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1' } | Select-Object -First 1
function Wait-Ergebnis($vorgang, $typ) {
    $asTask.MakeGenericMethod($typ).Invoke($null, @($vorgang)).GetAwaiter().GetResult()
}
$leser = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
if (-not $leser) { exit 3 }  # Windows hat keine Sprache mit Texterkennung installiert
# Ohne Größenangabe bricht ReadLine der Konsole lange Zeilen ab.
$eingabe = New-Object System.IO.StreamReader ([Console]::OpenStandardInput()), ([Text.Encoding]::ASCII), $false, 65536
while ($null -ne ($zeile = $eingabe.ReadLine())) {
    $speicher = New-Object System.IO.MemoryStream (, [Convert]::FromBase64String($zeile))
    $strom = [System.IO.WindowsRuntimeStreamExtensions]::AsRandomAccessStream($speicher)
    $decoder = Wait-Ergebnis ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($strom)) ([Windows.Graphics.Imaging.BitmapDecoder])
    $bild = Wait-Ergebnis ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
    $text = Wait-Ergebnis ($leser.RecognizeAsync($bild)) ([Windows.Media.Ocr.OcrResult])
    $zeilen = @(foreach ($z in $text.Lines) {
        $r = @($z.Words | ForEach-Object { $_.BoundingRect })
        $links = ($r | Measure-Object Left -Minimum).Minimum
        $oben = ($r | Measure-Object Top -Minimum).Minimum
        @{ text = $z.Text; links = $links; oben = $oben
           rechts = ($r | Measure-Object Right -Maximum).Maximum
           unten = ($r | Measure-Object Bottom -Maximum).Maximum }
    })
    [Console]::Out.WriteLine((ConvertTo-Json -Compress -InputObject $zeilen))
    [Console]::Out.Flush()
    $bild.Dispose(); $strom.Dispose()
}
