# Tạo model "meow-tools-v2" (cách D, fine-tune gọi công cụ) trong Ollama trên MÁY NÀY từ file GGUF của notebook Colab.
#
#   .\scripts\setup_tools_model.ps1                     # GGUF mặc định D:\mq\DACN2\models\meow-tools-v2-q4_k_m.gguf
#   .\scripts\setup_tools_model.ps1 -Gguf D:\mq\DACN2\models\meow-tools-q4_k_m.gguf -Name meow-tools   # bản cũ
#
# File GGUF (~2,5 GB) để NGOÀI repo — tải từ Google Drive MyDrive/meow-tools-v2/out/.
# Xong script tự so khuôn chat (scripts\check_template_v5.py): lệch khuôn → model trả lời sai mà không báo lỗi.
# Không đổi .env: muốn backend dùng model này thì tự ghi LOCAL_LLM_MODEL=meow-tools-v2.
param(
    [string]$Gguf = 'D:\mq\DACN2\models\meow-tools-v2-q4_k_m.gguf',
    [string]$Name = 'meow-tools-v2'
)
$ErrorActionPreference = 'Stop'
$backend = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$repo = (Resolve-Path (Join-Path $backend '..')).Path

if (-not (Get-Command ollama -ErrorAction SilentlyContinue)) {
    throw 'Chưa cài Ollama: tải ở https://ollama.com/download, cài xong mở lại PowerShell.'
}
if (-not (Test-Path -LiteralPath $Gguf -PathType Leaf)) {
    throw "Không thấy file GGUF: $Gguf — tải từ Google Drive MyDrive/meow-tools-v2/out/ rồi đặt vào đó (hoặc truyền -Gguf)."
}
$gguf = (Resolve-Path -LiteralPath $Gguf).Path
if ($gguf.StartsWith($repo + '\', [StringComparison]::OrdinalIgnoreCase)) {
    throw "File GGUF đang nằm trong repo ($gguf) — chuyển ra ngoài, ví dụ D:\mq\DACN2\models\."
}

# Chép Modelfile.tools cạnh file GGUF: FROM trỏ đúng tên file, xuống dòng LF, không BOM.
$text = [IO.File]::ReadAllText((Join-Path $backend 'local\Modelfile.tools'))
$text = $text -replace "`r`n", "`n"
$text = $text -replace '(?m)^FROM .*$', ('FROM ./' + (Split-Path $gguf -Leaf))
$modelfile = Join-Path (Split-Path $gguf) 'Modelfile.tools'
[IO.File]::WriteAllText($modelfile, $text, (New-Object Text.UTF8Encoding $false))
Write-Host "Modelfile: $modelfile"

# ollama ghi tiến trình ra stderr: PowerShell 5.1 coi đó là lỗi khi bị chuyển hướng → chỉ xét mã thoát.
$ErrorActionPreference = 'Continue'
& ollama create $Name -f $modelfile
if ($LASTEXITCODE -ne 0) { throw "ollama create lỗi (mã $LASTEXITCODE)" }
& ollama list

$py = Join-Path $backend '.venv\Scripts\python.exe'
& $py (Join-Path $backend 'scripts\check_template_v5.py') --model $Name --per-group 3
if ($LASTEXITCODE -ne 0) { throw "Khuôn chat của $Name KHÁC lúc train — đừng dùng model này, xem lại ô 9 của notebook." }
Write-Host ''
Write-Host "Xong. Chấm val: .venv\Scripts\python.exe scripts\eval_val_v5.py --model $Name"
