# Test Windows OCR on page 0 and page 89 of the PDF
import subprocess
from pathlib import Path
import fitz

PDF = 'screencapture-nasscom-in-members-listing-2026-08-06-09_57_01.pdf'
doc = fitz.open(PDF)

ps_script = r'''
param([string]$imgPath)
Add-Type -AssemblyName System.Runtime.WindowsRuntime
$asTaskGeneric = ([System.WindowsRuntimeSystemExtensions].GetMethods() | Where-Object {
    $_.Name -eq 'AsTask' -and $_.GetParameters().Count -eq 1 -and
    $_.GetParameters()[0].ParameterType.Name -eq 'IAsyncOperation`1'
})[0]
Function Await($WinRtTask, $ResultType) {
    $asTask = $asTaskGeneric.MakeGenericMethod($ResultType)
    $netTask = $asTask.Invoke($null, @($WinRtTask))
    $netTask.Wait(-1) | Out-Null
    $netTask.Result
}
[Windows.Storage.StorageFile,Windows.Storage,ContentType=WindowsRuntime] | Out-Null
[Windows.Graphics.Imaging.BitmapDecoder,Windows.Graphics,ContentType=WindowsRuntime] | Out-Null
$engine = [Windows.Media.Ocr.OcrEngine]::TryCreateFromUserProfileLanguages()
$file = Await ([Windows.Storage.StorageFile]::GetFileFromPathAsync($imgPath)) ([Windows.Storage.StorageFile])
$stream = Await ($file.OpenAsync([Windows.Storage.FileAccessMode]::Read)) ([Windows.Storage.Streams.IRandomAccessStream])
$decoder = Await ([Windows.Graphics.Imaging.BitmapDecoder]::CreateAsync($stream)) ([Windows.Graphics.Imaging.BitmapDecoder])
$bitmap = Await ($decoder.GetSoftwareBitmapAsync()) ([Windows.Graphics.Imaging.SoftwareBitmap])
$result = Await ($engine.RecognizeAsync($bitmap)) ([Windows.Media.Ocr.OcrResult])
$result.Text
'''

Path('_ocr_helper.ps1').write_text(ps_script, encoding='utf-8')

for idx in [0, 89]:
    out = f'_ocr_page{idx}.png'
    page = doc[idx]
    # Higher zoom for better OCR
    pix = page.get_pixmap(matrix=fitz.Matrix(2, 2))
    pix.save(out)
    abs_out = str(Path(out).resolve())
    print(f'=== OCR page {idx} ===')
    r = subprocess.run(
        ['powershell', '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', '_ocr_helper.ps1', abs_out],
        capture_output=True, text=True, encoding='utf-8', errors='replace'
    )
    print('rc', r.returncode)
    if r.stderr:
        print('stderr:', r.stderr[:500])
    print(r.stdout[:2000] if r.stdout else '(empty)')
    print('...')
