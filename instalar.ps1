# Instala Reels Studio en Windows 10 u 11. Se puede repetir: solo hace lo que falta y no toca tus videos ni tus proyectos.
#   -Si           no pregunta (para los programas; las animaciones solo con -Animaciones)
#   -Animaciones  instala también HyperFrames, para rótulos animados
#   -SinModelos   no descarga los modelos (cerca de 2 GB); luego: ./reel diagnostico --completar
param([switch]$Si, [switch]$Animaciones, [switch]$SinModelos)
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot
$env:PYTHONUTF8 = '1'
$env:HYPERFRAMES_NO_TELEMETRY = '1'
$env:DO_NOT_TRACK = '1'

function Titulo($texto) { Write-Host ''; Write-Host "== $texto" -ForegroundColor Yellow }

function Parar($texto) { Write-Host ''; Write-Host "NO TERMINÓ: $texto" -ForegroundColor Red; exit 1 }

trap { Parar "$($_.Exception.Message) (línea $($_.InvocationInfo.ScriptLineNumber))" }

function Preguntar($texto, $siempre) {
    if ($Si) { return $siempre }
    $r = Read-Host "$texto $(if ($siempre) { '[S/n]' } else { '[s/N]' })"
    if (-not $r.Trim()) { return $siempre }
    return $r.Trim() -match '^[sSyY]'
}

# Lo que imprime un programa, o nada si no está o falla.
function Leer($programa, $argumentos) {
    $ErrorActionPreference = 'Continue'  # PowerShell 5 toma por error cualquier aviso del programa
    if (-not (Get-Command $programa -ErrorAction SilentlyContinue)) { return '' }
    try { $sale = (& $programa @argumentos 2>$null | Out-String).Trim() } catch { return '' }
    if ($LASTEXITCODE -ne 0) { return '' }
    return $sale
}

# La ruta de un Python de 64 bits con paquetes ya compilados (3.12 a 3.14).
function Buscar-Python {
    $mira = "import sys;print(sys.version_info[0]*100+sys.version_info[1],sys.maxsize>2**32,sys.executable,sep='|')"
    $sitios = @(@('py', '-3.13'), @('py', '-3.12'), @('py', '-3.14'), @('python', '-B'), @('python3', '-B'))
    if ($env:LOCALAPPDATA) { $sitios += , @((Join-Path $env:LOCALAPPDATA 'Programs\Python\Python313\python.exe'), '-B') }
    foreach ($s in $sitios) {
        if ((Leer $s[0] @($s[1], '-c', $mira)) -match '^(\d+)\|True\|(.+)$') {
            if ([int]$Matches[1] -ge 312 -and [int]$Matches[1] -le 314) { return $Matches[2].Trim() }
        }
    }
    return ''
}

function Hay-FFmpeg { return ((Leer 'ffmpeg' @('-hide_banner', '-filters')) -match '\szscale\s') -and [bool](Leer 'ffprobe' @('-version')) }

function Hay-Node {
    if ((Leer 'node' @('--version')) -notmatch '^v(\d+)\.(\d+)') { return $false }
    return [int]$Matches[1] -gt 22 -or ([int]$Matches[1] -eq 22 -and [int]$Matches[2] -ge 19)
}

# Los programas recién instalados cambian el PATH, pero esta ventana no se entera sola.
function Actualizar-Path {
    $partes = @([Environment]::GetEnvironmentVariable('Path', 'Machine'), [Environment]::GetEnvironmentVariable('Path', 'User'), $env:PATH) | Where-Object { $_ }
    $env:PATH = $partes -join [IO.Path]::PathSeparator
}

function Que-Falta {
    $lista = @()
    if (-not (Leer 'git' @('--version'))) { $lista += [pscustomobject]@{ Id = 'Git.Git'; Nombre = 'Git (con él vienen las órdenes ./reel)' } }
    if (-not (Buscar-Python)) { $lista += [pscustomobject]@{ Id = 'Python.Python.3.13'; Nombre = 'Python 3.13' } }
    if (-not (Hay-FFmpeg)) { $lista += [pscustomobject]@{ Id = 'Gyan.FFmpeg'; Nombre = 'FFmpeg, versión completa' } }
    if ($script:conAnimaciones -and -not (Hay-Node)) { $lista += [pscustomobject]@{ Id = 'OpenJS.NodeJS.LTS'; Nombre = 'Node.js' } }
    return , $lista
}

Write-Host 'Instalación de Reels Studio. Todo es gratuito y queda en esta computadora.'
$libre = [math]::Round((Get-Item -LiteralPath $PSScriptRoot).PSDrive.Free / 1GB, 1)
if ($libre -lt 8) { Write-Host "AVISO: quedan $libre GB libres. La instalación ocupa unos 4 GB, y tus videos necesitan más." -ForegroundColor Yellow }
if ($PSScriptRoot -match 'OneDrive|Dropbox|Google Drive|Mi unidad|My Drive') {
    Write-Host "AVISO: esta carpeta se sincroniza con la nube y subiría cada video. Conviene moverla, por ejemplo a C:\reels-studio" -ForegroundColor Yellow
    if (-not (Preguntar '¿Seguir aquí de todos modos?' $false)) { Parar 'mueve la carpeta y vuelve a ejecutar instalar.cmd' }
}

$conAnimaciones = [bool]$Animaciones
if (-not $conAnimaciones -and -not $Si -and -not (Test-Path 'node_modules/hyperframes')) {
    $conAnimaciones = Preguntar '¿Instalar también las animaciones de rótulos? No hacen falta para editar.' $false
}

Titulo '1 de 4: programas'
$faltan = Que-Falta
if ($faltan.Count) {
    Write-Host 'Faltan estos programas gratuitos:'
    $faltan | ForEach-Object { Write-Host "  - $($_.Nombre)" }
    if (-not (Get-Command 'winget' -ErrorAction SilentlyContinue)) {
        Parar 'falta winget, el instalador de Windows. En Microsoft Store instala «Instalador de aplicación» y vuelve a ejecutar instalar.cmd'
    }
    if (-not (Preguntar 'Se instalan con winget, de Microsoft, y aceptas la licencia de cada uno. ¿Continuar?' $true)) { Parar 'no se instaló nada' }
    foreach ($f in $faltan) {
        Write-Host "Instalando $($f.Nombre)..."
        & winget install --id $f.Id -e --source winget --accept-package-agreements --accept-source-agreements
    }
    Actualizar-Path
    $faltan = Que-Falta  # se comprueba el programa, no lo que diga winget
    if ($faltan.Count) { Parar "no encuentro: $(($faltan | ForEach-Object { $_.Nombre }) -join ', '). Reinicia la computadora y vuelve a ejecutar instalar.cmd" }
}
Write-Host 'Programas listos'

Titulo '2 de 4: paquetes de Python'
$python = Join-Path $PSScriptRoot '.venv/Scripts/python.exe'
if (-not (Leer $python @('-c', 'print(1)'))) {
    & (Buscar-Python) -m venv --clear .venv
    if ($LASTEXITCODE -ne 0) { Parar 'no se pudo crear la carpeta .venv' }
}
& $python -m pip install --disable-pip-version-check --only-binary=:all: -r requirements.txt
if ($LASTEXITCODE -ne 0) { Parar 'no se instalaron los paquetes. Revisa tu conexión y vuelve a ejecutar instalar.cmd' }

Titulo '3 de 4: animaciones'
if ($conAnimaciones) {
    $npm = if (Get-Command 'npm.cmd' -ErrorAction SilentlyContinue) { 'npm.cmd' } else { 'npm' }
    & $npm ci --ignore-scripts --no-audit --no-fund
    if ($LASTEXITCODE -ne 0) { Parar 'no se instalaron las animaciones. Revisa tu conexión y vuelve a ejecutar instalar.cmd' }
    & node node_modules/hyperframes/bin/hyperframes.mjs browser ensure
    if ($LASTEXITCODE -ne 0) { Write-Host 'AVISO: no se pudo preparar el navegador de las animaciones. Lo demás funciona igual.' -ForegroundColor Yellow }
} else { Write-Host 'Se omiten. Puedes agregarlas después con instalar.cmd' }

Titulo '4 de 4: modelos y revisión'
if ($SinModelos) {
    & $python scripts/reel.py diagnostico
    Write-Host 'Omitiste los modelos. Para descargarlos: ./reel diagnostico --completar'
    exit 0
}
& $python scripts/reel.py diagnostico --completar
if ($LASTEXITCODE -ne 0) { Parar 'corrige lo que dice FALTA y vuelve a ejecutar instalar.cmd' }
& $python scripts/reel.py icono
$abrir = if ($LASTEXITCODE -eq 0) { 'con el icono de tu escritorio' } else { 'escribiendo aquí .\reel inicio (no se pudo poner el icono en el escritorio)' }
Write-Host ''
Write-Host "LISTO. Abre Reels Studio $abrir. Para editar con Claude, cierra y abre Claude Code en esta carpeta." -ForegroundColor Green
exit 0
