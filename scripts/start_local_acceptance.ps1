$ErrorActionPreference = 'Stop'

$root = (Resolve-Path (Join-Path $PSScriptRoot '..')).Path
$envFile = Join-Path $root '.env'
$dbContainer = 'dndr-manual-acceptance-db'
$dbVolume = 'dndr-manual-acceptance-pgdata'
$mockContainer = 'dndr-manual-acceptance-mock'
$mockImage = 'dndr-manual-acceptance-mock:local'

$dockerVersion = docker info --format '{{.ServerVersion}}' 2>$null
if ($LASTEXITCODE -ne 0 -or -not $dockerVersion) {
    throw 'Docker Desktop must be running before local acceptance services can start.'
}

$dbLine = Get-Content -LiteralPath $envFile |
    Where-Object { $_ -match '^DATABASE_URL=' } |
    Select-Object -First 1
if (-not $dbLine) {
    throw 'DATABASE_URL is missing; the existing configuration was not changed.'
}

$configuredUrl = $dbLine.Substring($dbLine.IndexOf('=') + 1).Trim().Trim('"')
$configuredUri = [Uri]$configuredUrl
if (
    $configuredUri.Host -notin @('127.0.0.1', 'localhost', '::1') -or
    $configuredUri.Port -ne 5433
) {
    throw 'The configured database is not the expected local loopback URL; refusing to continue.'
}

$userInfo = [Uri]::UnescapeDataString($configuredUri.UserInfo)
$separator = $userInfo.IndexOf(':')
if ($separator -lt 1) {
    throw 'Local database credentials are incomplete; refusing to create the acceptance DB.'
}

$dbUser = $userInfo.Substring(0, $separator)
$dbPassword = $userInfo.Substring($separator + 1)
$dbName = $configuredUri.AbsolutePath.TrimStart('/')
if (-not $dbPassword -or -not $dbName) {
    throw 'Local database settings are incomplete; refusing to create the acceptance DB.'
}

$dbState = docker inspect --format '{{.State.Running}}' $dbContainer 2>$null
if ($LASTEXITCODE -eq 0) {
    $mountsJson = docker inspect --format '{{json .Mounts}}' $dbContainer
    if ($LASTEXITCODE -ne 0) {
        throw 'Could not verify the acceptance DB container mounts.'
    }
    $dataMount = $mountsJson | ConvertFrom-Json |
        Where-Object { $_.Destination -eq '/var/lib/postgresql/data' } |
        Select-Object -First 1
    if (-not $dataMount -or $dataMount.Type -ne 'volume' -or $dataMount.Name -ne $dbVolume) {
        throw 'The named acceptance DB container has an unexpected volume; refusing to start it.'
    }
    if ($dbState -ne 'true') {
        $null = docker start $dbContainer
        if ($LASTEXITCODE -ne 0) {
            throw 'Could not start the isolated acceptance DB container.'
        }
    }
} else {
    $dbArgs = @(
        'run', '--detach',
        '--name', $dbContainer,
        '--publish', '127.0.0.1:55433:5432',
        '--mount', "type=volume,source=$dbVolume,target=/var/lib/postgresql/data",
        '--env', "POSTGRES_USER=$dbUser",
        '--env', "POSTGRES_PASSWORD=$dbPassword",
        '--env', "POSTGRES_DB=$dbName",
        'postgres:16'
    )
    & docker @dbArgs
    if ($LASTEXITCODE -ne 0) {
        throw 'Could not create the isolated acceptance DB container.'
    }
}

$dbReady = $false
for ($attempt = 0; $attempt -lt 30; $attempt++) {
    & docker exec $dbContainer pg_isready -q -U $dbUser -d $dbName
    if ($LASTEXITCODE -eq 0) {
        $dbReady = $true
        break
    }
    Start-Sleep -Seconds 2
}
if (-not $dbReady) {
    throw 'The isolated acceptance DB did not become ready.'
}

$mockState = docker inspect --format '{{.State.Running}}' $mockContainer 2>$null
if ($LASTEXITCODE -eq 0) {
    if ($mockState -ne 'true') {
        $null = docker start $mockContainer
        if ($LASTEXITCODE -ne 0) {
            throw 'Could not start the isolated synthetic mock container.'
        }
    }
} else {
    $imageExists = docker image inspect --format '{{.Id}}' $mockImage 2>$null
    if ($LASTEXITCODE -ne 0 -or -not $imageExists) {
        Push-Location $root
        try {
            & docker build --tag $mockImage --file mock_tms/Dockerfile .
            if ($LASTEXITCODE -ne 0) {
                throw 'Could not build the synthetic-only mock image.'
            }
        }
        finally {
            Pop-Location
        }
    }
    & docker run --detach `
        --name $mockContainer `
        --publish 127.0.0.1:8001:8001 `
        --env MOCK_FAILURE_RATE=0.0 `
        --env MOCK_LOST_RESPONSE_RATE=0.0 `
        $mockImage
    if ($LASTEXITCODE -ne 0) {
        throw 'Could not create the isolated synthetic mock container.'
    }
}

$mockReady = $false
for ($attempt = 0; $attempt -lt 30; $attempt++) {
    try {
        $mockHealth = Invoke-RestMethod -Uri 'http://127.0.0.1:8001/health' -TimeoutSec 3
        if (
            $mockHealth.provider -eq 'mock' -and
            $mockHealth.seed_shipments -eq 40 -and
            $mockHealth.simulated
        ) {
            $mockReady = $true
            break
        }
        Start-Sleep -Seconds 2
    }
    catch {
        Start-Sleep -Seconds 2
    }
}
if (-not $mockReady) {
    throw 'The mock did not report the expected 40 generated synthetic shipments.'
}

$listener = Get-NetTCPConnection -State Listen -LocalPort 8000 -ErrorAction SilentlyContinue
if ($listener) {
    throw 'Port 8000 is already in use; stop the existing local backend before restarting this script.'
}

$oldAuthority = "@$($configuredUri.Host):$($configuredUri.Port)/"
$testAuthority = "@$($configuredUri.Host):55433/"
$env:DATABASE_URL = $configuredUrl.Replace($oldAuthority, $testAuthority)
$env:DATABASE_URL_UNPOOLED = $env:DATABASE_URL
$env:TMS_USE_MOCK = 'true'
$env:TMS_MOCK_URL = 'http://127.0.0.1:8001'
$env:ENABLE_LIVE_LLM_IN_CHAT = 'false'

Push-Location (Join-Path $root 'backend')
try {
    $tenantMatch = uv run --locked python -c "from app.core.config import settings; from app.core.credentials import tenant_fingerprint; print(tenant_fingerprint(settings.demo_tms_api_key) in settings.operations_tenant_keys)"
    if ($LASTEXITCODE -ne 0 -or $tenantMatch -notcontains 'True') {
        throw 'The configured demo and operations credentials do not share a tenant; review local settings before testing.'
    }

    uv run --locked alembic upgrade head
    if ($LASTEXITCODE -ne 0) {
        throw 'Could not migrate the isolated acceptance database.'
    }

    Write-Output 'Local acceptance backend starting at http://127.0.0.1:8000'
    uv run --locked uvicorn app.main:app --host 127.0.0.1 --port 8000 --no-access-log
}
finally {
    Pop-Location
    Remove-Item Env:DATABASE_URL -ErrorAction SilentlyContinue
    Remove-Item Env:DATABASE_URL_UNPOOLED -ErrorAction SilentlyContinue
    Remove-Item Env:TMS_USE_MOCK -ErrorAction SilentlyContinue
    Remove-Item Env:TMS_MOCK_URL -ErrorAction SilentlyContinue
    Remove-Item Env:ENABLE_LIVE_LLM_IN_CHAT -ErrorAction SilentlyContinue
}
