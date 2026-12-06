# Verifica el paquete contra SHA256SUMS.txt. Con -Limpia, ademas lo instala en una carpeta limpia y corre las pruebas.
#
#   powershell -ExecutionPolicy Bypass -File scripts\verificar_paquete.ps1
#   powershell -ExecutionPolicy Bypass -File scripts\verificar_paquete.ps1 -Limpia
#
param([switch]$Limpia, [string]$Zip = "dist\cuaderno-local-v1.0.0.zip")
$ErrorActionPreference = "Stop"

function Revisar-Sumas($carpeta) {
    $malos = 0; $n = 0
    foreach ($linea in Get-Content (Join-Path $carpeta "SHA256SUMS.txt")) {
        if (-not $linea.Trim()) { continue }
        $hash, $ruta = $linea -split "  ", 2
        $archivo = Join-Path $carpeta $ruta
        $n++
        if (-not (Test-Path -LiteralPath $archivo)) { Write-Host "FALTA   $ruta" -ForegroundColor Red; $malos++; continue }
        if ((Get-FileHash -LiteralPath $archivo -Algorithm SHA256).Hash.ToLower() -ne $hash) {
            Write-Host "ALTERADO $ruta" -ForegroundColor Red; $malos++
        }
    }
    if ($malos) { throw "$malos de $n archivos no coinciden con SHA256SUMS.txt" }
    Write-Host "OK: $n archivos coinciden con SHA256SUMS.txt" -ForegroundColor Green
}

if (-not $Limpia) { Revisar-Sumas (Get-Location).Path; exit 0 }

$esperado = (Get-Content "$Zip.sha256").Split(" ")[0]
$real = (Get-FileHash $Zip -Algorithm SHA256).Hash.ToLower()
if ($esperado -ne $real) { throw "El zip no coincide con $Zip.sha256" }
Write-Host "OK: SHA-256 del zip = $real" -ForegroundColor Green

$destino = Join-Path $env:TEMP ("cuaderno-limpio-" + (Get-Date -Format "yyyyMMdd-HHmmss"))
Expand-Archive $Zip $destino
$raiz = Join-Path $destino "cuaderno-local"
Write-Host "Carpeta limpia: $raiz"
Revisar-Sumas $raiz
Push-Location $raiz
try {
    python -m venv .venv
    & .venv\Scripts\python.exe -m pip install --quiet -r requirements.txt
    if ($LASTEXITCODE -ne 0) { throw "Fallo pip install" }
    & .venv\Scripts\opt_in_out.exe --opt_out | Out-Null
    & .venv\Scripts\python.exe -m pruebas.prueba_sin_modelo
    if ($LASTEXITCODE -ne 0) { throw "Fallaron las pruebas en la carpeta limpia" }
    Write-Host "OK: instalado desde el README en una carpeta limpia y 18/18 pruebas" -ForegroundColor Green
} finally { Pop-Location }
