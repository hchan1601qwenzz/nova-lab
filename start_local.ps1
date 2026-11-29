param([switch]$Prepare, [switch]$NoBrowser)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$venvPython = Join-Path $PSScriptRoot '.venv/Scripts/python.exe'
if ($Prepare) {
    if (-not (Test-Path -LiteralPath $venvPython)) {
        if (Get-Command py -ErrorAction SilentlyContinue) {
            try { py -3.12 -m venv .venv }
            catch { Write-Verbose 'Python Launcher unavailable. Trying python on PATH.' }
        }
        if (-not (Test-Path -LiteralPath $venvPython)) { python -m venv .venv }
        if (-not (Test-Path -LiteralPath $venvPython)) { throw 'Không khởi tạo được môi trường Python.' }
    }
    & $venvPython -m pip install --disable-pip-version-check -r requirements.txt
    if ($LASTEXITCODE -ne 0) { throw 'Không cài được thư viện. Kiểm tra kết nối Internet hoặc kho wheel cục bộ.' }
    Write-Host 'Đã chuẩn bị xong. Chạy start_local.bat để mở ứng dụng, kể cả khi mất mạng.'
    exit 0
}
if (-not (Test-Path -LiteralPath $venvPython)) {
    throw 'Chạy start_local.bat -Prepare trước buổi thuyết trình, khi máy còn kết nối Internet.'
}
$url = 'http://localhost:8501'
$headless = if ($NoBrowser) { 'true' } else { 'false' }
Write-Host "NOVA LAB: $url"
& $venvPython -m streamlit run app.py --server.address localhost --server.port 8501 --server.headless $headless
exit $LASTEXITCODE
