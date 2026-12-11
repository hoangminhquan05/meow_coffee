# Tạo model "meow-intent" trong Ollama trên MÁY NÀY từ file GGUF (để dùng LLM_MODE=local).
#
#   .\scripts\setup_local_model.ps1                       # GGUF mặc định D:\mq\DACN2\models\meow-intent-q4_k_m.gguf
#   .\scripts\setup_local_model.ps1 -Gguf D:\path\x.gguf -Name meow-intent
#
# Cần: đã cài Ollama (https://ollama.com/download) và đang chạy (biểu tượng Ollama ở khay hệ thống).
# File GGUF (~2,5 GB) để NGOÀI repo — tải từ Google Drive MyDrive/meow-intent-v3/gguf_final/.
# Ollama chỉ nghe 127.0.0.1 (mặc định). KHÔNG đặt OLLAMA_HOST=0.0.0.0.
param(
    [string]$Gguf = 'D:\mq\DACN2\models\meow-intent-q4_k_m.gguf',
    [string]$Name = 'meow-intent'
)
$ErrorActionPreference = 'Stop'
$backend = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$repo = (Resolve-Path (Join-Path $backend '..')).Path

if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) {
    throw 'Chưa cài Ollama: tải ở https://ollama.com/download, cài xong mở lại PowerShell.'
}
if (-not (Test-Path -LiteralPath $Gguf -PathType Leaf)) {
    throw "Không thấy file GGUF: $Gguf — tải từ Google Drive MyDrive/meow-intent-v3/gguf_final/ rồi đặt vào đó (hoặc truyền -Gguf)."
}
$gguf = (Resolve-Path -LiteralPath $Gguf).Path
if ($gguf.StartsWith($repo + '\', [StringComparison]::OrdinalIgnoreCase)) {
    throw "File GGUF đang nằm trong repo ($gguf) — chuyển ra ngoài, ví dụ D:\mq\DACN2\models\."
}

# Chép Modelfile của repo cạnh file GGUF: FROM trỏ đúng tên file, xuống dòng LF, không BOM.
$text = [IO.File]::ReadAllText((Join-Path $backend 'local\Modelfile'))
$text = $text -replace "`r`n", "`n"
$text = $text -replace '(?m)^FROM .*$', ('FROM ./' + (Split-Path $gguf -Leaf))
$modelfile = Join-Path (Split-Path $gguf) 'Modelfile'
[IO.File]::WriteAllText($modelfile, $text, (New-Object Text.UTF8Encoding $false))
Write-Host "Modelfile: $modelfile"

# ollama ghi tiến trình ra stderr: PowerShell 5.1 coi đó là lỗi khi bị chuyển hướng → chỉ xét mã thoát.
$ErrorActionPreference = 'Continue'
& ollama create $Name -f $modelfile
if ($LASTEXITCODE -ne 0) { throw "ollama create lỗi (mã $LASTEXITCODE)" }
& ollama list

# Gọi thử đúng như backend (LLM_MODE=local, chỉ trong cửa sổ này).
$env:LLM_MODE = 'local'
$env:LOCAL_LLM_MODEL = $Name
& (Join-Path $backend '.venv\Scripts\python.exe') (Join-Path $backend 'scripts\llm_ping.py')
Remove-Item Env:LLM_MODE, Env:LOCAL_LLM_MODEL -ErrorAction SilentlyContinue
Write-Host ''
Write-Host "Xong. Để backend dùng model này: ghi LLM_MODE=local vào chatbot_backend\.env rồi khởi động lại backend."
