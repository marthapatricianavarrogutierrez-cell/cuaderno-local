# Descarga Qwen3-VL-2B-Instruct y lo convierte a OpenVINO IR con pesos INT4 (NNCF via optimum-cli).
# Se corre UNA sola vez, en un entorno de conversion aparte (PyTorch no hace falta para ejecutar el agente).
#
#   powershell -ExecutionPolicy Bypass -File scripts\convertir_modelo.ps1
#
param(
    [string]$Conversor = "$env:USERPROFILE\.cl5",   # entorno con torch + optimum-intel (ruta corta: Windows limita a 260 caracteres)
    [string]$Original  = "modelos\original\Qwen3-VL-2B-Instruct",
    [string]$Salida    = "modelos\qwen3-vl-2b-int4-ov"
)
$ErrorActionPreference = "Stop"

function Tamano($ruta) { "{0:N2} GB" -f ((Get-ChildItem $ruta -Recurse -File | Measure-Object Length -Sum).Sum / 1GB) }

if (-not (Test-Path "$Conversor\Scripts\optimum-cli.exe")) {
    Write-Host "0) Creando el entorno de conversion en $Conversor (torch CPU + optimum-intel, ~1.5 GB) ..."
    python -m venv $Conversor
    & "$Conversor\Scripts\python.exe" -m pip install -r requirements-conversion.txt
    if ($LASTEXITCODE -ne 0) { throw "Fallo la instalacion del entorno de conversion" }
}

if (-not (Test-Path "$Original\config.json")) {
    Write-Host "1) Descargando el modelo original desde https://huggingface.co/Qwen/Qwen3-VL-2B-Instruct ..."
    & "$Conversor\Scripts\hf.exe" download Qwen/Qwen3-VL-2B-Instruct --local-dir $Original
    if ($LASTEXITCODE -ne 0) { throw "Fallo la descarga" }
}
Write-Host "ANTES   (BF16, safetensors): $(Tamano $Original)"

Write-Host "2) Convirtiendo a OpenVINO IR con pesos INT4 (asimetrico, grupos de 128, 100% de las capas) ..."
$inicio = Get-Date
& "$Conversor\Scripts\optimum-cli.exe" export openvino `
    --model $Original --task image-text-to-text `
    --weight-format int4 --group-size 128 --ratio 1.0 `
    $Salida
if ($LASTEXITCODE -ne 0) { throw "Fallo la conversion (codigo $LASTEXITCODE)" }
Write-Host ("Conversion terminada en {0:N1} min" -f ((Get-Date) - $inicio).TotalMinutes)
Write-Host "DESPUES (INT4, OpenVINO IR): $(Tamano $Salida)"
Get-ChildItem $Salida -Filter *.bin | Sort-Object Length -Descending |
    Select-Object Name, @{n="MB";e={[math]::Round($_.Length/1MB)}} | Format-Table -AutoSize
