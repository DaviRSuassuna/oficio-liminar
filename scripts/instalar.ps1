# Instala o programa a partir do código-fonte. Roda pelo Python oficial (assinado), porque o
# Controle Inteligente de Aplicativos do Windows 11 bloqueia executáveis sem assinatura.
# Se o ALO já estiver instalado, atualiza na mesma pasta. Modelos e configurações ficam em
# %APPDATA%\Repetitivo e não são alterados.
# -Pasta com -Silencioso instala sem janelas, atalhos nem registro (usado para testar).
# Só -Silencioso atualiza a instalação encontrada.
param([string]$Pasta, [switch]$Silencioso)
$ErrorActionPreference = 'Stop'
Add-Type -AssemblyName System.Windows.Forms, System.Drawing

$origem = Split-Path -Parent $PSScriptRoot
$nome = 'ALO'
$versaoPython = '3.14'
$registro = 'HKCU:\Software\ALO'

function Ler-Versao($raiz) {
    $texto = Get-Content (Join-Path $raiz 'repetitivo\__init__.py') -Raw -ErrorAction SilentlyContinue
    if ($texto -match '__version__ = "([^"]+)"') { return $Matches[1] }
    return $null
}

function Testar-Instalacao($raiz) {
    # Com .git é a pasta do código-fonte: atualizar ali apagaria mudanças em andamento.
    return $raiz -and (Test-Path -LiteralPath $raiz) -and
        (Test-Path -LiteralPath (Join-Path $raiz 'repetitivo\app.py')) -and
        (Test-Path -LiteralPath (Join-Path $raiz '.venv\Scripts\pythonw.exe')) -and
        -not (Test-Path -LiteralPath (Join-Path $raiz '.git'))
}

function Localizar-Instalacao {
    # A 0.1.0 não gravava o registro, por isso também olha os atalhos e a pasta padrão.
    $candidatos = @((Get-ItemProperty $registro -ErrorAction SilentlyContinue).Pasta)
    $shell = New-Object -ComObject WScript.Shell
    foreach ($local in 'DesktopDirectory', 'Programs') {
        $atalho = Join-Path ([Environment]::GetFolderPath($local)) "$nome.lnk"
        if (Test-Path -LiteralPath $atalho) { $candidatos += $shell.CreateShortcut($atalho).WorkingDirectory }
    }
    $candidatos += Join-Path $env:LOCALAPPDATA 'Programs\ALO'
    foreach ($caminho in $candidatos) { if (Testar-Instalacao $caminho) { return $caminho } }
    return $null
}

function Confirmar-Atualizacao($instalada) {
    $atual = Ler-Versao $instalada
    $acao = if ($atual -eq $versaoNova) { "Instalar de novo a versão $versaoNova" } else { "Atualizar para a versão $versaoNova" }
    if (-not $atual) { $atual = 'anterior à 0.2.0' }
    $texto = "O $nome já está instalado em:`n$instalada`n`nVersão instalada: $atual`n`n$acao`?`n" +
        "Os modelos e as configurações continuam salvos.`n`nClique em Não para instalar em outra pasta."
    return [string][Windows.Forms.MessageBox]::Show($texto, "Atualizar $nome", 'YesNoCancel', 'Question')
}

function Esperar-Fechar($raiz) {
    $prefixo = (Join-Path $raiz '.venv') + '\'
    while (Get-Process | Where-Object { $_.Path -and $_.Path.StartsWith($prefixo, 'OrdinalIgnoreCase') }) {
        if ($Silencioso) { throw "O $nome está aberto. Feche o programa e rode de novo." }
        $resposta = [Windows.Forms.MessageBox]::Show(
            "O $nome está aberto. Feche o programa e clique em Repetir.", "Atualizar $nome", 'RetryCancel', 'Warning')
        if ($resposta -ne 'Retry') { exit 1 }
    }
}

function Mostrar-Opcoes {
    $janela = New-Object Windows.Forms.Form -Property @{
        Text = "Instalar $nome"; Width = 520; Height = 250; FormBorderStyle = 'FixedDialog'
        MaximizeBox = $false; StartPosition = 'CenterScreen'
        Icon = New-Object Drawing.Icon (Join-Path $origem 'repetitivo\recursos\icone.ico')
    }
    $janela.Controls.Add((New-Object Windows.Forms.Label -Property @{
        Text = 'Pasta de instalação:'; Left = 15; Top = 15; Width = 470 }))
    $pasta = New-Object Windows.Forms.TextBox -Property @{
        Left = 15; Top = 38; Width = 380; Text = (Join-Path $env:LOCALAPPDATA 'Programs\ALO') }
    $procurar = New-Object Windows.Forms.Button -Property @{ Text = 'Procurar...'; Left = 405; Top = 36; Width = 85 }
    $procurar.Add_Click({
        $dialogo = New-Object Windows.Forms.FolderBrowserDialog
        if ($dialogo.ShowDialog() -eq 'OK') { $pasta.Text = Join-Path $dialogo.SelectedPath 'ALO' }
    })
    $area = New-Object Windows.Forms.CheckBox -Property @{
        Text = 'Criar atalho na Área de Trabalho'; Left = 15; Top = 80; Width = 470; Checked = $true }
    $menu = New-Object Windows.Forms.CheckBox -Property @{
        Text = 'Criar atalho no Menu Iniciar'; Left = 15; Top = 108; Width = 470; Checked = $true }
    $instalar = New-Object Windows.Forms.Button -Property @{
        Text = 'Instalar'; Left = 305; Top = 160; Width = 90; DialogResult = 'OK' }
    $cancelar = New-Object Windows.Forms.Button -Property @{
        Text = 'Cancelar'; Left = 400; Top = 160; Width = 90; DialogResult = 'Cancel' }
    $janela.Controls.AddRange(@($pasta, $procurar, $area, $menu, $instalar, $cancelar))
    $janela.AcceptButton = $instalar; $janela.CancelButton = $cancelar
    if ($janela.ShowDialog() -ne 'OK') { exit 1 }
    return @{ Pasta = $pasta.Text; Area = $area.Checked; Menu = $menu.Checked }
}

function Localizar-Python {
    $candidatos = @(
        (Join-Path $env:LOCALAPPDATA "Programs\Python\Python$($versaoPython -replace '\.')\python.exe"),
        (Join-Path $env:ProgramFiles "Python$($versaoPython -replace '\.')\python.exe")
    )
    foreach ($caminho in $candidatos) { if (Test-Path $caminho) { return $caminho } }
    $lancador = Get-Command py.exe -ErrorAction SilentlyContinue
    if ($lancador) {
        $caminho = & $lancador.Source "-$versaoPython" -c 'import sys; print(sys.executable)' 2>$null
        if ($LASTEXITCODE -eq 0 -and $caminho) { return $caminho.Trim() }
    }
    return $null
}

function Criar-Atalho($destino, $instalacao) {
    $atalho = (New-Object -ComObject WScript.Shell).CreateShortcut((Join-Path $destino "$nome.lnk"))
    $atalho.TargetPath = Join-Path $instalacao '.venv\Scripts\pythonw.exe'
    $atalho.Arguments = '-m repetitivo.app'
    $atalho.WorkingDirectory = $instalacao
    $atalho.IconLocation = (Join-Path $instalacao 'repetitivo\recursos\icone.ico') + ',0'
    $atalho.Save()
}

$versaoNova = Ler-Versao $origem
$instalada = if ($Pasta) { $null } else { Localizar-Instalacao }
if ($Silencioso) {
    if (-not $Pasta -and -not $instalada) { throw "O $nome não está instalado. Informe -Pasta." }
    $opcoes = @{ Pasta = $(if ($Pasta) { $Pasta } else { $instalada }); Area = $false; Menu = $false }
} else {
    $resposta = if ($instalada) { Confirmar-Atualizacao $instalada } else { 'No' }
    if ($resposta -eq 'Cancel') { exit 1 }
    # Na atualização os atalhos que já existem continuam valendo.
    $opcoes = if ($resposta -eq 'Yes') { @{ Pasta = $instalada; Area = $false; Menu = $false } } else { Mostrar-Opcoes }
}
$destino = $opcoes.Pasta
$atualizacao = Testar-Instalacao $destino
Esperar-Fechar $destino

Write-Host "1/4 Procurando o Python $versaoPython..."
$python = Localizar-Python
if (-not $python) {
    Write-Host "    Instalando o Python $versaoPython (oficial, pelo winget)..."
    winget install --id "Python.Python.$versaoPython" -e --scope user --silent `
        --accept-package-agreements --accept-source-agreements
    $python = Localizar-Python
    if (-not $python) { throw "Não foi possível instalar o Python $versaoPython. Instale pelo python.org e rode de novo." }
}

# As bibliotecas vêm antes da cópia: sem internet, a versão instalada continua funcionando.
Write-Host '2/4 Preparando o ambiente do programa (precisa de internet, leva alguns minutos)...'
& $python -m venv (Join-Path $destino '.venv')
if ($LASTEXITCODE -ne 0) { throw 'Falha ao criar o ambiente Python.' }
# pytest e PyInstaller só servem para desenvolver; o programa instalado não precisa deles.
$pacotes = Get-Content (Join-Path $origem 'requirements.txt') | Where-Object { $_ -and $_ -notmatch '^(pytest|pyinstaller)\b' }
& (Join-Path $destino '.venv\Scripts\python.exe') -m pip install --disable-pip-version-check -q @pacotes
if ($LASTEXITCODE -ne 0) { throw 'Falha ao instalar as bibliotecas do programa.' }

Write-Host "3/4 Copiando programa, código-fonte e documentação para $destino..."
New-Item -ItemType Directory -Force $destino | Out-Null
Get-ChildItem $origem -Force | Where-Object { $_.Name -notin '.venv', '.git' } |
    Copy-Item -Destination $destino -Recurse -Force

Write-Host '4/4 Concluindo...'
if (-not $Silencioso) {
    New-Item $registro -Force | Out-Null
    Set-ItemProperty $registro -Name Pasta -Value $destino
}
if ($opcoes.Area) { Criar-Atalho ([Environment]::GetFolderPath('DesktopDirectory')) $destino }
if ($opcoes.Menu) { Criar-Atalho ([Environment]::GetFolderPath('Programs')) $destino }

$resultado = if ($atualizacao) { 'atualizado' } else { 'instalado' }
$mensagem = "$nome $versaoNova $resultado em:`n$destino"
if (-not $Silencioso) { [Windows.Forms.MessageBox]::Show($mensagem, "Instalar $nome") | Out-Null }
Write-Host $mensagem
