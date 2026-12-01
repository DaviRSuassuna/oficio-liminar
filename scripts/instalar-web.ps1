# Instalador pela internet. Baixa o ALO.zip da ultima release e roda o scripts\instalar.ps1.
# O zip baixado aqui nao recebe a marca de arquivo da internet, entao o Controle Inteligente
# de Aplicativos do Windows 11 nao bloqueia a instalacao, como faz com o Instalar.cmd.
# Uso no PowerShell:
#   irm https://github.com/DaviRSuassuna/oficio-liminar/releases/latest/download/instalar-web.ps1 | iex
& {
    $ErrorActionPreference = 'Stop'
    $ProgressPreference = 'SilentlyContinue'
    [Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor [Net.SecurityProtocolType]::Tls12

    $url = 'https://github.com/DaviRSuassuna/oficio-liminar/releases/latest/download/ALO.zip'
    $temp = Join-Path $env:TEMP "ALO-instalacao-$(Get-Random)"
    New-Item -ItemType Directory -Force $temp | Out-Null
    try {
        Write-Host 'Baixando o ALO...'
        $zip = Join-Path $temp 'ALO.zip'
        Invoke-WebRequest $url -OutFile $zip -UseBasicParsing
        Expand-Archive $zip -DestinationPath $temp -Force
        powershell.exe -NoProfile -ExecutionPolicy Bypass -File (Join-Path $temp 'ALO\scripts\instalar.ps1')
        if ($LASTEXITCODE -ne 0) { Write-Host 'A instalacao nao foi concluida. Veja a mensagem acima.' }
    } catch {
        Write-Host "Erro ao baixar o ALO: $($_.Exception.Message)"
    } finally {
        Remove-Item $temp -Recurse -Force -ErrorAction SilentlyContinue
    }
}
