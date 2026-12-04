<#
.SYNOPSIS
    Deploys the LIVE stack from `main`, or rolls it back to an earlier deploy.

.DESCRIPTION
    Every change to LIVE goes through this script (ADR 035). In order:

      1. Preflight   Docker; the env file, by variable name only; DEV and LIVE
                     sharing no volume or folder, in either direction; LIVE's
                     secrets differing from DEV's; a LIVE database whose bff is
                     not running (it could not be backed up); the git remote and
                     GitHub account; the worktree. It warns, by name, about
                     shell variables compose would read, and about Ollama
                     listening on every interface.
      2. Worktree    Fetch, then check out -Ref, detached, in -LiveDir: a git
                     worktree of this repository, created the first time.
      3. Build       eschooling-python and eschooling-plataforma, both tagged
                     with the commit's 12-character SHA. LIVE keeps serving.
      4. Tunnel      A running cloudflared is stopped. From here until the
                     checks pass, visitors get the Worker's offline page, never
                     code whose schema has not been migrated or checked.
      5. Backup      A verified backup of the running LIVE into
                     <backups>\pre-deploy, the newest 5 kept apart from the
                     automatic backups. A LIVE database with no running bff
                     stops the deploy, unless -SkipBackup.
      6. Up          docker compose -p eschooling-live -f docker-compose.live.yml
                     --env-file <env> up -d surrealdb api worker bff plataforma
                     (a commit from before the worker existed has no worker
                     service, and gets the other four)
      7. Health      Those services healthy and running the new tag.
      8. Schema      e-schooling/tools/migrate.py (blocking), then
                     transformations.py, which syncs this commit's prompts
                     (reported, not blocking).
      9. Doctor      doctor.py in the LIVE bff (blocking: a nonzero result
                     leaves the tunnel closed).
     10. Smoke       From the edge network, the way cloudflared sees the stack:
                     bff /health and plataforma / answer, api and surrealdb do
                     not even resolve.
     11. Tunnel      Started again if it was running, or created on a first
                     deploy, then waited for until it is connected. A tunnel
                     that was stopped before the deploy (the kill switch, or an
                     earlier failed deploy) stays stopped, unless -OpenTunnel,
                     and the command that opens it is printed.
     12. Summary     The tag, the previous tag and the command that rolls back.

    A failure in steps 2 and 3 leaves LIVE exactly as it was. A failure in steps
    4 to 10 leaves the tunnel stopped and prints what to do next. A failure in
    step 11 means the new version is deployed and verified and only the tunnel
    did not connect: the script says so, and says not to roll back.

    -Rollback <tag> skips the fetch and the build: it checks out that commit and
    starts the images already built for it. Everything else is the same.

    -DryRun runs the read-only checks and prints the plan with the commands. It
    changes nothing: no fetch, no worktree, no build, no container, no file.

    No secret value is ever printed. Compose prefers a variable set in the shell
    over the same variable in --env-file, and it also fills `${NAME:-default}`
    and valueless environment keys from the shell. So while compose runs, this
    script removes from its own environment, and restores afterwards: every
    variable the compose files reference, every key of the env file, and every
    name the hiding rule below matches.

.PARAMETER LiveDir
    The LIVE worktree. Default: %USERPROFILE%\Documents\GitHub\e-schooling-live

.PARAMETER EnvFile
    The LIVE env file written by scripts\new-live-env.ps1.
    Default: %USERPROFILE%\Documents\eschooling-live\.env.live

.PARAMETER Ref
    What to deploy. Default: origin/main

.PARAMETER Rollback
    A tag from an earlier deploy (the 12-character SHA it printed). Its images
    must still be on this PC.

.PARAMETER DryRun
    Check and print the plan; change nothing.

.PARAMETER SkipBackup
    Deploy without the pre-deploy backup, for when LIVE is too broken to back
    up. The newest automatic backup is then the newest copy.

.PARAMETER OpenTunnel
    Start the tunnel at the end even if it was stopped before the deploy. Only
    when every check passes; a failure still leaves it stopped. Without it, a
    stopped tunnel stays stopped, because the script cannot tell the kill switch
    from an earlier failed deploy.

.EXAMPLE
    pwsh -File scripts\deploy-live.ps1 -DryRun

.EXAMPLE
    pwsh -File scripts\deploy-live.ps1

.EXAMPLE
    pwsh -File scripts\deploy-live.ps1 -Rollback 1a2b3c4d5e6f -OpenTunnel
#>
# After the help block: before it, #Requires hides the help from Get-Help.
#Requires -Version 7.2
[CmdletBinding()]
param(
    [string] $LiveDir = (Join-Path $env:USERPROFILE 'Documents\GitHub\e-schooling-live'),
    [string] $EnvFile = (Join-Path $env:USERPROFILE 'Documents\eschooling-live\.env.live'),
    [string] $Ref = 'origin/main',
    [string] $Rollback,
    [switch] $DryRun,
    [switch] $SkipBackup,
    [switch] $OpenTunnel
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'
# Native commands report through $LASTEXITCODE, checked by hand below.
$PSNativeCommandUseErrorActionPreference = $false

# --------------------------------------------------------------------- settings

$Project = 'eschooling-live'
$DevProject = 'eschooling'
$ComposeName = 'docker-compose.live.yml'
# Every LIVE service but the tunnel, which starts only once the checks pass.
# tests/eschooling/test_live_stack.py checks this list against the compose file.
$AppServices = @('surrealdb', 'api', 'worker', 'bff', 'plataforma')
# The only one a deployed commit may lack: commits from before the worker existed
# have none, and naming a service the compose file does not define stops compose,
# so a rollback to one of them starts the other four.
$OptionalServices = @('worker')
$Bff = "$Project-bff-1"
$Tunnel = "$Project-cloudflared-1"
$LiveDatabaseVolume = "${Project}_live-surreal"
$EdgeNetwork = "${Project}_edge"
$PythonImage = 'eschooling-python'
$WebImage = 'eschooling-plataforma'
$ExpectedRemote = 'github\.com[:/]alvarovaqueroserantes/e-schooling(\.git)?$'
$ExpectedAccount = 'alvarovaqueroserantes'
$HealthTimeout = [TimeSpan]::FromMinutes(10)
$TunnelTimeout = [TimeSpan]::FromMinutes(3)
$PreDeployFolder = '/backups/pre-deploy'
$PreDeployKeep = 5

# The hiding rule (ADR 035). Besides what the compose files and the env file
# name, every variable this prefix matches, and every name listed, is removed
# from the environment while compose runs. tests/eschooling/test_live_stack.py
# reads these two lines and checks that they alone cover every variable the
# LIVE compose files reference, so a parsing slip below cannot open a leak.
$HidePrefix = '^(ESCHOOLING|SURREAL|OPEN_NOTEBOOK|OLLAMA|GROQ|DEEPINFRA|CLOUDFLARE|TUNNEL)_'  # hiding rule: prefix
$HideNames = @('COMPOSE_PROFILES')  # hiding rule: names
# Never removed, whatever a compose file names: docker itself needs them.
$NeverHide = '^(PATH|PATHEXT|SYSTEMROOT|WINDIR|COMSPEC|TEMP|TMP|USERPROFILE|HOME|HOMEDRIVE|HOMEPATH|APPDATA|LOCALAPPDATA|PROGRAMDATA|PROGRAMFILES|DOCKER_[A-Z0-9_]*)$'

# Required and non-empty. The compose file refuses to start without them too;
# checking here fails before a ten-minute build instead of after it.
$RequiredKeys = @(
    'SURREAL_USER', 'SURREAL_PASSWORD', 'OPEN_NOTEBOOK_PASSWORD',
    'OPEN_NOTEBOOK_ENCRYPTION_KEY', 'ESCHOOLING_EDGE_SECRET', 'ESCHOOLING_PUBLIC_URL',
    'ESCHOOLING_CORS_ORIGINS', 'ESCHOOLING_LIVE_BACKUPS_DIR', 'CLOUDFLARE_TUNNEL_TOKEN'
)
# Values LIVE must never share with DEV's `.env`.
$SecretKeys = @('SURREAL_PASSWORD', 'OPEN_NOTEBOOK_PASSWORD', 'OPEN_NOTEBOOK_ENCRYPTION_KEY', 'ESCHOOLING_EDGE_SECRET')

# ---------------------------------------------------------------------- output

function Write-Step([string] $Title) {
    Write-Host ''
    Write-Host "== $Title" -ForegroundColor Cyan
}
function Write-Ok([string] $Text) { Write-Host "  ok    $Text" }
function Write-Note([string] $Text) { Write-Host "  note  $Text" -ForegroundColor Yellow }
function Write-Fail([string] $Text) { Write-Host "  FAIL  $Text" -ForegroundColor Red }
function Write-Command([string] $Text) { Write-Host "  run:  $Text" -ForegroundColor DarkGray }

# ------------------------------------------------------------------- utilities

function Invoke-Captured {
    # A native command whose output is needed, not shown. Never used for a
    # command that could print a secret.
    param([string] $File, [string[]] $Arguments)
    $lines = @(& $File @Arguments 2>$null)
    return [pscustomobject]@{ Code = $LASTEXITCODE; Lines = @($lines | ForEach-Object { "$_" }) }
}

function Get-FirstLine([string] $File, [string[]] $Arguments) {
    $result = Invoke-Captured $File $Arguments
    if ($result.Code -ne 0) { return $null }
    return $result.Lines | Select-Object -First 1
}

function Invoke-Shown {
    # A native command whose output streams to the console. Throws on failure.
    param([string] $File, [string[]] $Arguments)
    Write-Command "$File $($Arguments -join ' ')"
    & $File @Arguments | Out-Host
    if ($LASTEXITCODE -ne 0) {
        throw "$File $($Arguments -join ' ') failed with exit code $LASTEXITCODE."
    }
}

function Get-FullPath([string] $Path) {
    # A relative path is resolved against PowerShell's location, not .NET's
    # current directory. No trailing separator, except for a drive root.
    $base = (Get-Location -PSProvider FileSystem).ProviderPath
    $full = [System.IO.Path]::GetFullPath($Path, $base)
    if ($full.Length -gt [System.IO.Path]::GetPathRoot($full).Length) {
        $full = $full.TrimEnd('\', '/')
    }
    return $full
}

function Test-Inside([string] $Child, [string] $Parent) {
    # True when $Child is $Parent or anything below it.
    $c = Get-FullPath $Child
    $p = Get-FullPath $Parent
    if (-not $c.EndsWith('\')) { $c += '\' }
    if (-not $p.EndsWith('\')) { $p += '\' }
    return $c.StartsWith($p, [System.StringComparison]::OrdinalIgnoreCase)
}

function Test-Overlap([string] $A, [string] $B) {
    return (Test-Inside $A $B) -or (Test-Inside $B $A)
}

function Test-SamePath([string] $A, [string] $B) {
    return (Get-FullPath $A).Equals((Get-FullPath $B), [System.StringComparison]::OrdinalIgnoreCase)
}

function ConvertTo-HostPath([string] $Source) {
    # A bind mount's source as a Windows path, or $null when it is not a folder
    # of this PC. `docker inspect` reports `C:\...` on this PC, but Docker Desktop
    # also uses `/run/desktop/mnt/host/c/...`, and older versions `/host_mnt/c/...`.
    if (-not $Source) { return $null }
    if ($Source -match '^/(?:run/desktop/mnt/host|host_mnt|mnt/host|mnt)/([A-Za-z])(?:/(.*))?$') {
        $rest = if ($Matches[2]) { $Matches[2].Replace('/', '\') } else { '' }
        return Get-FullPath "$($Matches[1].ToUpperInvariant()):\$rest"
    }
    if ([System.IO.Path]::IsPathFullyQualified($Source)) { return Get-FullPath $Source }
    return $null
}

function Test-Truthy([string] $Value) {
    return @('1', 'true', 'yes', 'on') -contains "$Value".Trim().ToLowerInvariant()
}

function Read-EnvFile {
    # Parses NAME=value lines. The values are for checks; callers print names only.
    param([string] $Path)
    $parsed = [pscustomobject]@{
        Values   = [ordered]@{}
        Problems = [System.Collections.Generic.List[string]]::new()
    }
    $bytes = [System.IO.File]::ReadAllBytes($Path)
    if ($bytes.Length -ge 3 -and $bytes[0] -eq 0xEF -and $bytes[1] -eq 0xBB -and $bytes[2] -eq 0xBF) {
        $parsed.Problems.Add("$Path starts with a byte order mark, which turns the first name into another name. Save it as UTF-8 without BOM.")
    }
    if ($bytes -contains [byte] 0) {
        $parsed.Problems.Add("$Path contains NUL bytes: it is UTF-16, which Docker cannot read. Save it as UTF-8.")
    }
    if ($bytes.Length -gt 0 -and $bytes[-1] -ne 10) {
        $parsed.Problems.Add("$Path does not end with a newline: the next variable added to it would be glued onto the last one.")
    }
    $number = 0
    foreach ($line in ([System.Text.Encoding]::UTF8.GetString($bytes) -split "`r?`n")) {
        $number++
        $trimmed = $line.Trim()
        if (-not $trimmed -or $trimmed.StartsWith('#')) { continue }
        if ($trimmed -notmatch '^([A-Za-z_][A-Za-z0-9_]*)=(.*)$') {
            $parsed.Problems.Add("line $number of $Path is not NAME=value.")
            continue
        }
        $name = $Matches[1]
        $value = $Matches[2].Trim()
        if ($value.Length -ge 2 -and (($value[0] -eq '"' -and $value[-1] -eq '"') -or ($value[0] -eq "'" -and $value[-1] -eq "'"))) {
            $value = $value.Substring(1, $value.Length - 2)
        }
        if ($parsed.Values.Contains($name)) {
            $parsed.Problems.Add("$name is set twice in $Path (again on line $number).")
        }
        # `...=hostedESCHOOLING_EMBED_URL=...`: a line appended to a file with no
        # final newline. The second variable silently does not exist.
        if ($value -cmatch '(ESCHOOLING|OPEN_NOTEBOOK|SURREAL|CLOUDFLARE|GROQ|DEEPINFRA)_[A-Z0-9_]*=') {
            $parsed.Problems.Add("the value of $name (line $number) contains another NAME=: two lines were glued together.")
        }
        $parsed.Values[$name] = $value
    }
    return $parsed
}

function Get-ComposeReferences([string[]] $Files) {
    # The variables compose can take from the environment it runs in: every
    # `${NAME...}` or `$NAME` (not `$$NAME`, a literal dollar), and every
    # environment key without a value, which compose passes through.
    $found = [System.Collections.Generic.HashSet[string]]::new([System.StringComparer]::OrdinalIgnoreCase)
    foreach ($file in $Files) {
        if (-not (Test-Path -LiteralPath $file -PathType Leaf)) { continue }
        $environmentIndent = -1
        foreach ($line in [System.IO.File]::ReadAllLines($file)) {
            if ($line -match '^\s*(#|$)') { continue }
            $indent = $line.Length - $line.TrimStart().Length
            if ($environmentIndent -ge 0 -and $indent -le $environmentIndent) { $environmentIndent = -1 }
            foreach ($match in [regex]::Matches($line, '(?<!\$)\$\{?([A-Za-z_][A-Za-z0-9_]*)')) {
                [void] $found.Add($match.Groups[1].Value)
            }
            # `environment:` itself, or a block meant to be merged into one, such
            # as `x-database-environment: &database-environment`.
            if ($line -match '^(\s*)[A-Za-z0-9_.-]*environment:\s*(&\S+\s*)?$') {
                $environmentIndent = $Matches[1].Length
                continue
            }
            if ($environmentIndent -ge 0) {
                if ($line -match '^\s*-\s*([A-Za-z_][A-Za-z0-9_]*)\s*$') { [void] $found.Add($Matches[1]) }
                elseif ($line -match '^\s*([A-Za-z_][A-Za-z0-9_]*):\s*$') { [void] $found.Add($Matches[1]) }
            }
        }
    }
    return , $found
}

$script:EnvKeys = @()

function Get-HiddenNames([string[]] $ComposeFiles) {
    $names = [System.Collections.Generic.HashSet[string]]::new([System.StringComparer]::OrdinalIgnoreCase)
    foreach ($name in (Get-ComposeReferences $ComposeFiles)) { [void] $names.Add($name) }
    foreach ($name in $script:EnvKeys) { [void] $names.Add($name) }
    foreach ($name in $HideNames) { [void] $names.Add($name) }
    foreach ($name in [Environment]::GetEnvironmentVariables('Process').Keys) {
        if ("$name" -match $HidePrefix) { [void] $names.Add("$name") }
    }
    [void] $names.Add('ESCHOOLING_LIVE_TAG')
    return @($names | Where-Object { $_ -notmatch $NeverHide } | Sort-Object)
}

function Invoke-Compose {
    # docker compose for the LIVE project. While it runs, every name
    # Get-HiddenNames returns is removed from this process's environment (removed,
    # not emptied: compose would take an empty shell variable over the env file's
    # value), ESCHOOLING_LIVE_TAG is set, and afterwards everything is restored.
    param([string[]] $ComposeFiles, [string] $Tag, [string[]] $Arguments, [switch] $Capture)
    $saved = @{}
    foreach ($name in Get-HiddenNames $ComposeFiles) {
        $saved[$name] = [Environment]::GetEnvironmentVariable($name, 'Process')
        Remove-Item -LiteralPath "Env:$name" -ErrorAction SilentlyContinue
    }
    if ($Tag) { Set-Item -LiteralPath 'Env:ESCHOOLING_LIVE_TAG' -Value $Tag }
    try {
        $all = @('compose', '-p', $Project)
        foreach ($file in $ComposeFiles) { $all += @('-f', $file) }
        $all += @('--env-file', $EnvFile) + $Arguments
        Write-Command "ESCHOOLING_LIVE_TAG=$Tag docker $($all -join ' ')"
        if ($Capture) {
            $output = @(& docker @all)
        }
        else {
            & docker @all | Out-Host
            $output = @()
        }
        if ($LASTEXITCODE -ne 0) {
            throw "docker compose $($Arguments -join ' ') failed with exit code $LASTEXITCODE."
        }
        # Compose writes one service or hash per line. Emit each line separately
        # so membership checks and filters do not receive a nested string array.
        return $output
    }
    finally {
        foreach ($name in $saved.Keys) {
            Remove-Item -LiteralPath "Env:$name" -ErrorAction SilentlyContinue
            if ($null -ne $saved[$name]) { Set-Item -LiteralPath "Env:$name" -Value $saved[$name] }
        }
    }
}

function Get-Worktrees([string] $RepoRoot) {
    $result = Invoke-Captured git @('-C', $RepoRoot, 'worktree', 'list', '--porcelain')
    if ($result.Code -ne 0) { throw "git worktree list failed in $RepoRoot." }
    $entries = [System.Collections.Generic.List[object]]::new()
    $current = $null
    foreach ($line in $result.Lines) {
        if ($line -like 'worktree *') {
            $current = [pscustomobject]@{ Path = (Get-FullPath $line.Substring(9)); Detached = $false; Branch = $null }
            $entries.Add($current)
        }
        elseif ($line -eq 'detached' -and $current) { $current.Detached = $true }
        elseif ($line -like 'branch *' -and $current) { $current.Branch = $line.Substring(7) }
    }
    return , $entries.ToArray()
}

function Get-ContainerImage([string] $Name) {
    return Get-FirstLine docker @('inspect', '--format', '{{.Config.Image}}', $Name)
}

function Test-ContainerRunning([string] $Name) {
    return (Get-FirstLine docker @('inspect', '--format', '{{.State.Running}}', $Name)) -eq 'true'
}

function Get-ContainerState([string] $Name) {
    # running, stopped or missing. A container that keeps restarting counts as
    # running: stopping it is still what closes the tunnel.
    $status = Get-FirstLine docker @('inspect', '--format', '{{.State.Status}}', $Name)
    if (-not $status) { return 'missing' }
    if ($status -in @('running', 'restarting')) { return 'running' }
    return 'stopped'
}

function Test-ImageExists([string] $Image) {
    return (Invoke-Captured docker @('image', 'inspect', '--format', '{{.Id}}', $Image)).Code -eq 0
}

function Test-VolumeExists([string] $Name) {
    return (Invoke-Captured docker @('volume', 'inspect', '--format', '{{.Name}}', $Name)).Code -eq 0
}

function Get-Mounts([string] $Container) {
    $format = '{{range .Mounts}}{{.Type}}|{{.Name}}|{{.Source}}{{println}}{{end}}'
    $result = Invoke-Captured docker @('inspect', '--format', $format, $Container)
    if ($result.Code -ne 0) { return @() }
    return @($result.Lines | Where-Object { $_ } | ForEach-Object {
            $type, $name, $source = $_ -split '\|', 3
            [pscustomobject]@{ Type = $type; Name = $name; Source = $source }
        })
}

function Get-ProjectContainers([string] $Name) {
    $result = Invoke-Captured docker @('ps', '-a', '--filter', "label=com.docker.compose.project=$Name", '--format', '{{.Names}}')
    return @($result.Lines | Where-Object { $_ })
}

function Select-AppServices([string[]] $Defined) {
    # The app services to start, for a compose file that defines $Defined. Only an
    # optional service is left out when it is missing: any other stays named, so
    # compose stops with its own error instead of a deploy that skips it.
    return @($AppServices | Where-Object { $OptionalServices -notcontains $_ -or $Defined -contains $_ })
}

function Get-WorkerNote([string[]] $Services, [string] $Tag) {
    if ($Services -contains 'worker') { return $null }
    return "the compose file of $Tag has no worker service, so that version runs without one, and adding material from the product fails after five minutes."
}

function Wait-Healthy {
    param([string[]] $Names, [string] $Tag, [TimeSpan] $Timeout)
    $deadline = (Get-Date) + $Timeout
    $seen = @{}
    while ($true) {
        $pending = @()
        foreach ($service in $Names) {
            $format = '{{.State.Status}} {{if .State.Health}}{{.State.Health.Status}}{{else}}no-healthcheck{{end}}'
            $state = Get-FirstLine docker @('inspect', '--format', $format, "$Project-$service-1")
            if (-not $state) { $state = 'missing' }
            if (-not $seen.ContainsKey($service) -or $seen[$service] -ne $state) {
                Write-Host ("  {0,-12} {1}" -f $service, $state)
                $seen[$service] = $state
            }
            if ($state -ne 'running healthy') { $pending += $service }
        }
        if (-not $pending) { break }
        if ((Get-Date) -gt $deadline) {
            throw "Not healthy after $($Timeout.TotalMinutes) minutes: $($pending -join ', '). Read the logs: docker logs --tail 80 $Project-<service>-1"
        }
        Start-Sleep -Seconds 5
    }
    if ($Tag) {
        $expected = @{ api = "${PythonImage}:$Tag"; worker = "${PythonImage}:$Tag"; bff = "${PythonImage}:$Tag"; plataforma = "${WebImage}:$Tag" }
        foreach ($service in @($Names | Where-Object { $expected.ContainsKey($_) })) {
            $image = Get-ContainerImage "$Project-$service-1"
            if ($image -ne $expected[$service]) {
                throw "$Project-$service-1 runs $image, not $($expected[$service])."
            }
        }
    }
    Write-Ok "healthy: $($Names -join ', ')$(if ($Tag) { ", on tag $Tag" })"
}

function Test-EdgeNetwork([string] $Tag) {
    # A throwaway container on the edge network sees the stack the way
    # cloudflared does. curl exits 6 when a name does not resolve.
    $checks = @(
        @{ Url = 'http://bff:5056/health'; Reachable = $true },
        @{ Url = 'http://plataforma:3001/'; Reachable = $true },
        @{ Url = 'http://api:5055/health'; Reachable = $false },
        @{ Url = 'http://surrealdb:8000/health'; Reachable = $false }
    )
    $failures = @()
    foreach ($check in $checks) {
        $arguments = @('run', '--rm', '--pull', 'never', '--network', $EdgeNetwork, '--entrypoint', 'curl',
            "${PythonImage}:$Tag", '-sS', '-o', '/dev/null', '-w', '%{http_code}', '--max-time', '10', $check.Url)
        $result = Invoke-Captured docker $arguments
        $code = $result.Lines | Select-Object -Last 1
        if ($check.Reachable) {
            if ($result.Code -eq 0 -and $code -eq '200') { Write-Ok "$($check.Url) answers 200 from $EdgeNetwork" }
            else { $failures += "$($check.Url) did not answer 200 from $EdgeNetwork (curl exit $($result.Code), HTTP $code)" }
        }
        elseif ($result.Code -eq 6) { Write-Ok "$($check.Url) does not resolve from $EdgeNetwork" }
        else { $failures += "$($check.Url) is visible from $EdgeNetwork (curl exit $($result.Code), HTTP $code), and the edge network must not reach it" }
    }
    if ($failures) { throw "Smoke check failed:`n  $($failures -join "`n  ")" }
}

# ------------------------------------------------------------------- preflight

$mode = if ($Rollback) { "rollback to $Rollback" } else { "deploy of $Ref" }
Write-Host "eSchooling LIVE: $mode$(if ($DryRun) { ' (dry run: nothing will be changed)' })"

$problems = [System.Collections.Generic.List[string]]::new()
function Add-Problem([string] $Text) {
    $problems.Add($Text)
    Write-Fail $Text
}

$LiveDir = Get-FullPath $LiveDir
$EnvFile = Get-FullPath $EnvFile
$DeployLog = Join-Path (Split-Path -Parent $EnvFile) 'deploys.log'

Write-Step '1. Preflight'

# Docker.
$dockerVersion = Get-FirstLine docker @('info', '--format', '{{.ServerVersion}}')
if (-not $dockerVersion) {
    Add-Problem 'Docker is not answering. Start Docker Desktop and try again.'
}
else {
    Write-Ok "Docker $dockerVersion, context $(Get-FirstLine docker @('context', 'show'))"
}

# The repository this script belongs to, its worktrees and its remote.
$RepoRoot = Get-FirstLine git @('-C', $PSScriptRoot, 'rev-parse', '--show-toplevel')
if (-not $RepoRoot) { throw "$PSScriptRoot is not inside a git checkout." }
$RepoRoot = Get-FullPath $RepoRoot
$worktrees = Get-Worktrees $RepoRoot
$MainCheckout = $worktrees[0].Path
Write-Ok "repository $RepoRoot (main checkout $MainCheckout)"

$remote = Get-FirstLine git @('-C', $RepoRoot, 'remote', 'get-url', 'origin')
if ("$remote" -notmatch $ExpectedRemote) {
    Add-Problem "origin is '$remote', not the alvarovaqueroserantes/e-schooling repository."
}
else {
    Write-Ok "origin is $remote"
}

if (-not $Rollback) {
    if (Get-Command gh -ErrorAction SilentlyContinue) {
        $account = Get-FirstLine gh @('api', 'user', '--jq', '.login')
        if ($account -ne $ExpectedAccount) {
            Add-Problem "the active GitHub account is '$account', not $ExpectedAccount, and git fetches with it. Switch with: ghuse arx"
        }
        else {
            Write-Ok "GitHub account $account"
        }
    }
    else {
        Write-Note 'gh is not installed; the fetch uses whatever credentials git has.'
    }
}

# The LIVE worktree.
$liveEntry = $worktrees | Where-Object { Test-SamePath $_.Path $LiveDir } | Select-Object -First 1
if (Test-SamePath $LiveDir $MainCheckout) {
    Add-Problem "$LiveDir is the main checkout, where DEV runs. LIVE needs its own worktree."
}
elseif (Test-Path -LiteralPath $LiveDir) {
    if (-not $liveEntry) {
        Add-Problem "$LiveDir exists but is not a worktree of $RepoRoot."
    }
    elseif (-not $liveEntry.Detached) {
        Add-Problem "$LiveDir has the branch $($liveEntry.Branch) checked out. The LIVE worktree is always detached; this looks like another lane's worktree."
    }
    else {
        $dirty = @((Invoke-Captured git @('-C', $LiveDir, 'status', '--porcelain')).Lines | Where-Object { $_ })
        if ($dirty.Count) {
            Add-Problem "$LiveDir has $($dirty.Count) changed or untracked path(s). LIVE is built only from commits: merge them through a PR, or discard them."
        }
        else {
            Write-Ok "LIVE worktree $LiveDir, clean, at $(Get-FirstLine git @('-C', $LiveDir, 'rev-parse', '--short=12', 'HEAD'))"
        }
    }
}
else {
    Write-Ok "LIVE worktree $LiveDir does not exist yet; step 2 creates it"
}

# What will be deployed.
$target = if ($Rollback) { $Rollback } else { $Ref }
$Commit = Get-FirstLine git @('-C', $RepoRoot, 'rev-parse', '--verify', '--quiet', "$target^{commit}")
$Tag = $null
$subject = $null
if (-not $Commit) {
    Add-Problem "$target does not resolve to a commit in $RepoRoot$(if (-not $Rollback) { ' (before fetching)' })."
}
else {
    $Tag = Get-FirstLine git @('-C', $RepoRoot, 'rev-parse', '--short=12', $Commit)
    $subject = Get-FirstLine git @('-C', $RepoRoot, 'log', '-1', '--format=%s', $Commit)
    Write-Ok "$target is $Tag `"$subject`"$(if (-not $Rollback) { ' (before fetching)' })"
}
if ($Rollback -and $Tag) {
    foreach ($image in "${PythonImage}:$Tag", "${WebImage}:$Tag") {
        if (Test-ImageExists $image) { Write-Ok "image $image is on this PC" }
        else { Add-Problem "image $image is not on this PC, so $Tag cannot be started without a build. Deploy it as a ref instead: -Ref $Tag" }
    }
}

# The env file: names and shapes, never values.
$envValues = [ordered]@{}
if (-not (Test-Path -LiteralPath $EnvFile -PathType Leaf)) {
    Add-Problem "$EnvFile does not exist. Create it with: pwsh -File scripts\new-live-env.ps1"
}
else {
    if ((Test-Inside $EnvFile $LiveDir) -or @($worktrees | Where-Object { Test-Inside $EnvFile $_.Path }).Count) {
        Add-Problem "$EnvFile is inside a checkout. LIVE's env file lives outside every repository."
    }
    $parsed = Read-EnvFile $EnvFile
    foreach ($problem in $parsed.Problems) { Add-Problem $problem }
    $envValues = $parsed.Values
    $script:EnvKeys = @($envValues.Keys)
    $missing = @($RequiredKeys | Where-Object { -not $envValues.Contains($_) -or -not $envValues[$_] })
    foreach ($name in $missing) {
        $hint = if ($name -eq 'CLOUDFLARE_TUNNEL_TOKEN') { ': paste the token of the tunnel eschooling-live (edge/README.md)' } else { '' }
        Add-Problem "$name is missing or empty in $EnvFile$hint"
    }
    if (-not $missing.Count) { Write-Ok "$EnvFile has the $($RequiredKeys.Count) required variables" }

    function Get-EnvValue([string] $Name) {
        if ($envValues.Contains($Name)) { return $envValues[$Name] }
        return $null
    }
    $password = Get-EnvValue 'OPEN_NOTEBOOK_PASSWORD'
    if ($password -and $password.Length -lt 16) {
        Add-Problem 'OPEN_NOTEBOOK_PASSWORD is shorter than 16 characters.'
    }
    $publicUrl = Get-EnvValue 'ESCHOOLING_PUBLIC_URL'
    if ($publicUrl -and -not $publicUrl.StartsWith('https://')) {
        Add-Problem 'ESCHOOLING_PUBLIC_URL does not start with https://.'
    }
    $secure = Get-EnvValue 'ESCHOOLING_COOKIE_SECURE'
    if ($null -ne $secure -and -not (Test-Truthy $secure)) {
        Add-Problem 'ESCHOOLING_COOKIE_SECURE is not true, and LIVE is served over HTTPS only.'
    }
    $apiUrl = Get-EnvValue 'ESCHOOLING_API_PUBLIC_URL'
    if ($null -ne $apiUrl -and $apiUrl -ne 'same-origin') {
        Add-Problem 'ESCHOOLING_API_PUBLIC_URL is not same-origin: the LIVE UI would call an address the edge does not serve.'
    }
    if (Test-Truthy (Get-EnvValue 'ESCHOOLING_SIGNUP_OPEN')) {
        Write-Note 'ESCHOOLING_SIGNUP_OPEN is true: anyone who passes Access can create an account.'
    }
    if (Test-Truthy (Get-EnvValue 'ESCHOOLING_API_DOCS')) {
        Write-Note 'ESCHOOLING_API_DOCS is true: the BFF serves /docs.'
    }
    foreach ($name in $envValues.Keys) {
        if (-not $envValues[$name] -and $RequiredKeys -notcontains $name) {
            Write-Note "$name is empty. An empty value reaches the container as empty, not unset (an empty ESCHOOLING_BACKUP_DAYS turns backups off): remove the line instead."
        }
    }

    # LIVE never shares DEV's secrets. Compared in memory; nothing is printed.
    $devEnv = Join-Path $MainCheckout '.env'
    if (Test-Path -LiteralPath $devEnv -PathType Leaf) {
        $devValues = (Read-EnvFile $devEnv).Values
        $shared = @($SecretKeys | Where-Object {
                $envValues.Contains($_) -and $envValues[$_] -and $devValues.Contains($_) -and ($envValues[$_] -ceq $devValues[$_])
            })
        if ($shared.Count) { Add-Problem "LIVE reuses DEV's value for $($shared -join ', '). Generate new ones: LIVE never shares DEV's secrets." }
        else { Write-Ok "no secret is shared with DEV's $devEnv" }
    }
}

# Shell variables compose would read. Names only.
$composeFilesHere = @(Join-Path $RepoRoot $ComposeName)
$readByLive = Get-ComposeReferences $composeFilesHere
foreach ($name in @($script:EnvKeys) + $HideNames + 'ESCHOOLING_LIVE_TAG') { [void] $readByLive.Add($name) }
$inShell = @(Get-HiddenNames $composeFilesHere | Where-Object { $null -ne [Environment]::GetEnvironmentVariable($_, 'Process') })
$wouldLeak = @($inShell | Where-Object { $readByLive.Contains($_) })
$unused = @($inShell | Where-Object { -not $readByLive.Contains($_) })
if ($wouldLeak.Count) {
    Write-Note "set in this shell, and hidden from compose while it runs, so LIVE takes the env file's value or its default instead: $($wouldLeak -join ', ')"
}
if ($unused.Count) {
    Write-Ok "also hidden while compose runs, though LIVE does not read them: $($unused -join ', ')"
}

# Ollama on every interface is a LAN exposure, not a LIVE failure (runbook 22, 3.1).
try {
    $ollama = @(Get-NetTCPConnection -LocalPort 11434 -State Listen -ErrorAction Stop | Where-Object { $_.LocalAddress -in @('0.0.0.0', '::') })
    if ($ollama.Count) {
        Write-Note "Ollama listens on every interface ($(@($ollama | ForEach-Object { $_.LocalAddress } | Sort-Object -Unique) -join ', ')): other devices on this network can use it. Not a LIVE failure; see runbook 22, section 3.1."
    }
}
catch {
    Write-Verbose 'Nothing listens on port 11434.'
}

# The backups folder: LIVE's own, a full path, outside every checkout.
$BackupsDir = if ($envValues.Contains('ESCHOOLING_LIVE_BACKUPS_DIR')) { $envValues['ESCHOOLING_LIVE_BACKUPS_DIR'] } else { $null }
if ($BackupsDir) {
    if (-not [System.IO.Path]::IsPathFullyQualified($BackupsDir)) {
        Add-Problem "ESCHOOLING_LIVE_BACKUPS_DIR ($BackupsDir) is not a full path. Write it whole, like C:\path\to\eschooling-live\backups."
        $BackupsDir = $null
    }
    else {
        $BackupsDir = Get-FullPath $BackupsDir
        $holders = @(@($worktrees | ForEach-Object { $_.Path }) + $LiveDir | Where-Object { Test-Inside $BackupsDir $_ })
        if ($holders.Count) {
            Add-Problem "ESCHOOLING_LIVE_BACKUPS_DIR ($BackupsDir) is inside $($holders[0]). LIVE's backups live outside every checkout, and never in DEV's backups folder."
        }
        elseif (-not (Test-Path -LiteralPath $BackupsDir -PathType Container)) {
            Add-Problem "ESCHOOLING_LIVE_BACKUPS_DIR ($BackupsDir) does not exist. Check the path and create the folder: Docker Desktop would silently create an empty one, and LIVE's backups would land where nobody looks."
        }
        else {
            Write-Ok "backups folder $BackupsDir"
        }
    }
}

# DEV and LIVE share nothing, in either direction: no LIVE volume in a DEV
# container; no LIVE folder (the configured backups folder, or any folder a LIVE
# container binds) equal to, inside or around a folder a DEV container binds; and
# no LIVE folder inside a checkout or worktree.
$liveRunning = $false
$tunnelState = 'missing'
$hasDatabase = $false
if ($dockerVersion) {
    $crossed = [System.Collections.Generic.List[string]]::new()
    $devFolders = [System.Collections.Generic.List[object]]::new()
    foreach ($container in Get-ProjectContainers $DevProject) {
        foreach ($mount in Get-Mounts $container) {
            if ($mount.Name -like "${Project}_*") { $crossed.Add("$container mounts LIVE's volume $($mount.Name)") }
            if ($mount.Type -eq 'bind') {
                $folder = ConvertTo-HostPath $mount.Source
                if ($folder) { $devFolders.Add([pscustomobject]@{ Owner = $container; Path = $folder }) }
            }
        }
    }
    $liveFolders = [System.Collections.Generic.List[object]]::new()
    if ($BackupsDir) { $liveFolders.Add([pscustomobject]@{ Owner = 'ESCHOOLING_LIVE_BACKUPS_DIR'; Path = $BackupsDir }) }
    foreach ($container in Get-ProjectContainers $Project) {
        foreach ($mount in Get-Mounts $container) {
            if ($mount.Type -ne 'bind') { continue }
            $folder = ConvertTo-HostPath $mount.Source
            if ($folder) { $liveFolders.Add([pscustomobject]@{ Owner = $container; Path = $folder }) }
            else { Write-Note "$container binds $($mount.Source), which is not a folder of this PC the checks can compare." }
        }
    }
    $checkouts = @(@($worktrees | ForEach-Object { $_.Path }) + $LiveDir | Sort-Object -Unique)
    foreach ($live in $liveFolders) {
        foreach ($dev in $devFolders) {
            if (Test-Overlap $live.Path $dev.Path) { $crossed.Add("$($live.Owner) ($($live.Path)) overlaps $($dev.Owner)'s $($dev.Path)") }
        }
        foreach ($checkout in $checkouts) {
            if (Test-Inside $live.Path $checkout) { $crossed.Add("$($live.Owner) ($($live.Path)) is inside the checkout $checkout") }
        }
    }
    $crossed = @($crossed | Sort-Object -Unique)
    if ($crossed.Count) {
        Add-Problem "DEV and LIVE share storage, which must never happen: $($crossed -join '; ')"
    }
    else {
        Write-Ok "DEV ($DevProject) and LIVE ($Project) share no volume or folder"
    }

    $liveRunning = Test-ContainerRunning $Bff
    $tunnelState = Get-ContainerState $Tunnel
    $hasDatabase = Test-VolumeExists $LiveDatabaseVolume
    if ($hasDatabase -and -not $liveRunning) {
        if ($SkipBackup) {
            Write-Note "LIVE has a database ($LiveDatabaseVolume) and $Bff is not running: with -SkipBackup, the newest automatic backup is the newest copy of it."
        }
        else {
            Add-Problem "LIVE has a database ($LiveDatabaseVolume) but $Bff is not running, so no pre-deploy backup can be made, and the deploy would replace the containers with no copy of what that database holds now. Start LIVE so it can be backed up (docker start $Project-surrealdb-1 $Project-api-1 $Bff), or pass -SkipBackup to rely on the newest automatic backup."
        }
    }
}

# The compose file and the env file together, the way compose will read them.
# `--quiet` prints nothing on success, and never the resolved values.
if ($problems.Count -eq 0) {
    try {
        [void] (Invoke-Compose -ComposeFiles $composeFilesHere -Tag $Tag -Arguments @('config', '--quiet'))
        Write-Ok "$ComposeName resolves with $EnvFile"
    }
    catch {
        Add-Problem "$ComposeName does not resolve with ${EnvFile}: $($_.Exception.Message)"
    }
}

$previousImage = Get-ContainerImage $Bff
$PreviousTag = if ($previousImage -and $previousImage -like "${PythonImage}:*") { $previousImage.Substring($PythonImage.Length + 1) } else { $null }
if ($PreviousTag) {
    Write-Ok "LIVE runs tag $PreviousTag ($(if ($liveRunning) { 'bff running' } else { 'bff not running' })); tunnel $tunnelState"
}
else {
    Write-Ok "LIVE has not been deployed on this PC yet; tunnel $tunnelState"
}

$composeFile = Join-Path $LiveDir $ComposeName
$compose = "docker compose -p $Project -f $composeFile --env-file $EnvFile"

# --------------------------------------------------------------------- dry run

if ($DryRun) {
    Write-Step 'Plan'
    # The services that commit's compose file defines, read through git, since a
    # dry run checks nothing out. For a deploy, the commit before the fetch.
    $planServices = $AppServices
    $planNote = $null
    if ($Commit) {
        $defined = @((Invoke-Captured git @('-C', $RepoRoot, 'show', "${Commit}:$ComposeName")).Lines |
                ForEach-Object { if ($_ -match '^  ([A-Za-z0-9_.-]+):\s*(#.*)?$') { $Matches[1] } })
        $planServices = Select-AppServices $defined
        $planNote = Get-WorkerNote $planServices $Tag
    }
    if ($Rollback) {
        Write-Host "  2. Worktree: git -C $LiveDir checkout --detach $Commit"
        Write-Host "  3. Build:    none, the images for $Tag are already on this PC"
    }
    else {
        $checkout = if ($liveEntry) { "git -C $LiveDir checkout --detach <commit>" } else { "git -C $RepoRoot worktree add --detach $LiveDir <commit>" }
        Write-Host "  2. Worktree: git -C $RepoRoot fetch origin --prune; then <commit> = $Ref; $checkout"
        Write-Host "  3. Build:    ESCHOOLING_LIVE_TAG=<commit, 12 characters; $Tag before the fetch> $compose build api plataforma"
    }
    switch ($tunnelState) {
        'running' { Write-Host "  4. Tunnel:   docker stop $Tunnel (visitors get the offline page until step 11)" }
        'missing' { Write-Host '  4. Tunnel:   nothing to stop, no tunnel container yet' }
        default { Write-Host '  4. Tunnel:   already stopped (the kill switch, or an earlier failed deploy)' }
    }
    if ($SkipBackup) { Write-Host '  5. Backup:   skipped (-SkipBackup)' }
    elseif ($liveRunning) { Write-Host "  5. Backup:   docker exec $Bff python e-schooling/tools/backup.py --to $PreDeployFolder, then keep the newest $PreDeployKeep there" }
    elseif ($hasDatabase) { Write-Host "  5. Backup:   refused, LIVE has a database and $Bff is not running (see preflight)" }
    else { Write-Host '  5. Backup:   none, LIVE has no database yet' }
    Write-Host "  6. Up:       $compose up -d --no-build --remove-orphans $($planServices -join ' ')"
    if ($planNote) { Write-Note $planNote }
    Write-Host "  7. Health:   up to $($HealthTimeout.TotalMinutes) minutes for $($planServices -join ', ') to be healthy on the new tag"
    Write-Host "  8. Schema:   docker exec $Bff python e-schooling/tools/migrate.py, then e-schooling/tools/transformations.py"
    Write-Host "  9. Doctor:   docker exec $Bff python e-schooling/tools/doctor.py (blocking)"
    Write-Host " 10. Smoke:    from $EdgeNetwork, bff /health and plataforma / answer 200; api and surrealdb do not resolve"
    if ($tunnelState -eq 'stopped' -and -not $OpenTunnel) {
        Write-Host ' 11. Tunnel:   left stopped; the summary prints the command that opens it (or run with -OpenTunnel)'
    }
    else {
        $why = if ($tunnelState -eq 'stopped') { ' (-OpenTunnel)' } else { '' }
        Write-Host " 11. Tunnel:   $compose up -d --no-build cloudflared$why, then up to $($TunnelTimeout.TotalMinutes) minutes until it is connected"
    }
    Write-Host " 12. Summary:  the tag, the tunnel's state and the rollback command$(if ($PreviousTag) { " (LIVE runs $PreviousTag now)" })"
    Write-Host '     A failure in steps 2 or 3 leaves LIVE as it was; in steps 4 to 10 it leaves the tunnel stopped; in step 11 the new version stays deployed.'
    Write-Host ''
    if ($problems.Count) {
        Write-Host "Dry run: $($problems.Count) problem(s). A real run would stop here, before changing anything." -ForegroundColor Red
        exit 1
    }
    Write-Host 'Dry run: preflight passed. Nothing was changed.' -ForegroundColor Green
    exit 0
}

if ($problems.Count) {
    throw "Preflight found $($problems.Count) problem(s). Nothing was changed."
}

# ---------------------------------------------------------------------- deploy

function Write-DeployLog([string] $TunnelNote) {
    $kind = if ($Rollback) { 'rollback' } else { 'deploy' }
    # UTC, as the Z says: `ToString('u')` only formats, it does not convert, and
    # local time with a Z put the first rehearsal's entries two hours ahead.
    $when = (Get-Date).ToUniversalTime().ToString('u')
    $entry = '{0}  {1}  tag={2}  previous={3}  commit={4}  tunnel={5}' -f $when, $kind, $Tag, $(if ($PreviousTag) { $PreviousTag } else { '-' }), $Commit, $TunnelNote
    Add-Content -LiteralPath $DeployLog -Value $entry -Encoding utf8NoBOM
}

$started = Get-Date
$tunnelPhase = $false
$replaced = $false
$verified = $false
$backupNote = 'none'
$promptsNote = 'not run'
$doctorNote = 'not run'
$tunnelNote = 'unchanged'
$openCommand = "docker start $Tunnel"
try {
    Write-Step '2. Worktree'
    if (-not $Rollback) {
        Invoke-Shown git @('-C', $RepoRoot, 'fetch', 'origin', '--prune')
        $Commit = Get-FirstLine git @('-C', $RepoRoot, 'rev-parse', '--verify', '--quiet', "$Ref^{commit}")
        if (-not $Commit) { throw "$Ref does not resolve to a commit after the fetch." }
    }
    if (Test-Path -LiteralPath $LiveDir) {
        Invoke-Shown git @('-C', $LiveDir, 'checkout', '--detach', $Commit)
    }
    else {
        Invoke-Shown git @('-C', $RepoRoot, 'worktree', 'add', '--detach', $LiveDir, $Commit)
    }
    $Tag = Get-FirstLine git @('-C', $LiveDir, 'rev-parse', '--short=12', 'HEAD')
    $subject = Get-FirstLine git @('-C', $LiveDir, 'log', '-1', '--format=%s', 'HEAD')
    Write-Ok "$LiveDir at $Tag `"$subject`""
    # The compose file of the commit being deployed, which may differ from the
    # one in this script's checkout.
    [void] (Invoke-Compose -ComposeFiles @($composeFile) -Tag $Tag -Arguments @('config', '--quiet'))
    # And the services it defines: a rollback to a commit from before the worker
    # starts the four that commit has.
    $defined = @(Invoke-Compose -ComposeFiles @($composeFile) -Tag $Tag -Arguments @('config', '--services') -Capture)
    $StartServices = Select-AppServices $defined
    $workerNote = Get-WorkerNote $StartServices $Tag
    if ($workerNote) { Write-Note $workerNote }

    Write-Step '3. Build'
    if ($Rollback) {
        Write-Ok "no build: the images for $Tag are on this PC"
    }
    else {
        [void] (Invoke-Compose -ComposeFiles @($composeFile) -Tag $Tag -Arguments @('build', 'api', 'plataforma'))
        Write-Ok "built ${PythonImage}:$Tag and ${WebImage}:$Tag"
    }

    Write-Step '4. Tunnel closed for the switch'
    $tunnelPhase = $true
    $tunnelState = Get-ContainerState $Tunnel
    switch ($tunnelState) {
        'running' {
            Invoke-Shown docker @('stop', $Tunnel)
            Write-Ok 'visitors get the offline page until the checks pass'
        }
        'missing' { Write-Ok 'no tunnel container yet; it is created once the checks pass' }
        default {
            if ($OpenTunnel) { Write-Ok 'the tunnel was already stopped; -OpenTunnel starts it once the checks pass' }
            else { Write-Ok 'the tunnel was already stopped (the kill switch, or an earlier failed deploy), and it stays stopped' }
        }
    }

    Write-Step '5. Backup'
    if ($SkipBackup) {
        $backupNote = 'skipped (-SkipBackup)'
        Write-Note 'skipped with -SkipBackup; the newest automatic backup is the newest copy'
    }
    elseif (Test-ContainerRunning $Bff) {
        Write-Command "docker exec $Bff python e-schooling/tools/backup.py --to $PreDeployFolder"
        & docker exec $Bff python e-schooling/tools/backup.py --to $PreDeployFolder | Tee-Object -Variable backupOutput | Out-Host
        if ($LASTEXITCODE -ne 0) {
            throw "The pre-deploy backup failed or could not be verified (exit $LASTEXITCODE). Fix LIVE first, or deploy with -SkipBackup if it is too broken to back up."
        }
        $made = @($backupOutput) | ForEach-Object { if ("$_" -match 'backing up into (\S+)') { $Matches[1] } } | Select-Object -First 1
        $backupNote = if ($made) { "$made (verified)" } else { 'made and verified' }
        $prune = "import keeping; from pathlib import Path; keeping.prune(Path('$PreDeployFolder'), keep=$PreDeployKeep)"
        Invoke-Shown docker @('exec', $Bff, 'python', '-c', $prune)
        Write-Ok "backup $backupNote"
    }
    elseif (Test-VolumeExists $LiveDatabaseVolume) {
        throw "LIVE has a database ($LiveDatabaseVolume) but $Bff is not running, so it cannot be backed up. Start LIVE so it can be (docker start $Project-surrealdb-1 $Project-api-1 $Bff), or deploy with -SkipBackup to rely on the newest automatic backup."
    }
    else {
        $backupNote = 'none, LIVE had no database yet'
        Write-Ok 'LIVE has no database yet, so there is nothing to back up'
    }

    Write-Step '6. Up'
    $replaced = $true
    [void] (Invoke-Compose -ComposeFiles @($composeFile) -Tag $Tag -Arguments (@('up', '-d', '--no-build', '--remove-orphans') + $StartServices))

    Write-Step '7. Health'
    Wait-Healthy -Names $StartServices -Tag $Tag -Timeout $HealthTimeout

    Write-Step '8. Schema and prompts'
    Invoke-Shown docker @('exec', $Bff, 'python', 'e-schooling/tools/migrate.py')
    Write-Command "docker exec $Bff python e-schooling/tools/transformations.py"
    & docker exec $Bff python e-schooling/tools/transformations.py | Out-Host
    $promptsNote = if ($LASTEXITCODE -eq 0) { 'synced' } else { "transformations.py exited $LASTEXITCODE, see above" }
    if ($promptsNote -ne 'synced') { Write-Note $promptsNote }

    Write-Step '9. Doctor'
    Write-Command "docker exec $Bff python e-schooling/tools/doctor.py"
    & docker exec $Bff python e-schooling/tools/doctor.py | Out-Host
    $doctorExitCode = $LASTEXITCODE
    $doctorNote = if ($doctorExitCode -eq 0) { 'passed' } else { "failed (exit $doctorExitCode)" }
    if ($doctorExitCode -ne 0) {
        throw "doctor $doctorNote. The tunnel remains stopped; fix the reported checks or roll back."
    }

    Write-Step '10. Smoke, from the edge network'
    Test-EdgeNetwork $Tag
    # From here on the new version is deployed and verified. A failure after this
    # point is the tunnel's alone, and a rollback would not help.
    $verified = $true

    Write-Step '11. Tunnel'
    # Starting this very version again, with the tunnel opened once its checks pass.
    $startAgain = "pwsh -File scripts\deploy-live.ps1 -Rollback $Tag -OpenTunnel"
    if ($tunnelState -eq 'stopped' -and -not $OpenTunnel) {
        $tunnelNote = 'left stopped'
        # `docker start` reuses the container as it is. If this deploy changed the
        # tunnel's settings, only a container compose recreates carries them.
        $openCommand = "$startAgain (it applies the tunnel's new settings, which docker start would not)"
        try {
            $wanted = @(Invoke-Compose -ComposeFiles @($composeFile) -Tag $Tag -Arguments @('config', '--hash', 'cloudflared') -Capture) |
                Where-Object { "$_" -like 'cloudflared *' } | ForEach-Object { ("$_" -split '\s+')[1] } | Select-Object -First 1
            $labels = Get-FirstLine docker @('inspect', '--format', '{{json .Config.Labels}}', $Tunnel)
            $current = if ($labels) { ($labels | ConvertFrom-Json -AsHashtable)['com.docker.compose.config-hash'] } else { $null }
            if ($wanted -and $current -eq $wanted) {
                $openCommand = "docker start $Tunnel"
            }
        }
        catch {
            $openCommand = "$startAgain (whether this deploy changed the tunnel's settings could not be checked)"
        }
        Write-Note "the tunnel stays stopped, as it was before the deploy. To open it: $openCommand"
    }
    else {
        [void] (Invoke-Compose -ComposeFiles @($composeFile) -Tag $Tag -Arguments @('up', '-d', '--no-build', 'cloudflared'))
        Wait-Healthy -Names @('cloudflared') -Timeout $TunnelTimeout
        $tunnelNote = switch ($tunnelState) {
            'missing' { 'created and connected' }
            'stopped' { 'opened with -OpenTunnel and connected' }
            default { 'reopened and connected' }
        }
        Write-Ok "tunnel $tunnelNote"
    }
}
catch {
    Write-Host ''
    Write-Fail "Stopped: $($_.Exception.Message)"
    if (-not $tunnelPhase) {
        Write-Host '  Nothing was stopped or replaced: LIVE, tunnel included, runs what it ran before.'
    }
    else {
        if ((Get-ContainerState $Tunnel) -eq 'running') {
            & docker stop $Tunnel | Out-Null
        }
        $tunnelNow = Get-ContainerState $Tunnel
        if ($verified) {
            Write-Host "  $Tag is deployed and verified: health, migrations and the smoke check passed."
            Write-Host "  Only the tunnel failed: it did not connect within $($TunnelTimeout.TotalMinutes) minutes, for example because Cloudflare is not reachable from this network right now."
            Write-Host '  Do not roll back: the database is already migrated for this version.'
            if ($tunnelNow -eq 'missing') {
                Write-Host '  The tunnel container was not created. Once Cloudflare and Docker Hub are reachable, start this version again with the tunnel:'
                Write-Host "    pwsh -File scripts\deploy-live.ps1 -Rollback $Tag -OpenTunnel"
            }
            else {
                Write-Host '  The tunnel is stopped. Once Cloudflare is reachable, open it:'
                Write-Host "    docker start $Tunnel"
            }
            Write-DeployLog 'did not connect, stopped'
            Write-Host "  logged in $DeployLog"
        }
        else {
            # A tunnel that was stopped before the deploy stays that way, so the
            # advice only reopens one this deploy closed or was told to open. A
            # tunnel that does not exist yet is created by the next run anyway.
            $reopen = if ($tunnelState -eq 'running' -or ($OpenTunnel -and $tunnelState -eq 'stopped')) { ' -OpenTunnel' } else { '' }
            Write-Host "  The tunnel is $($tunnelNow), so visitors get the offline page."
            if (-not $replaced) {
                Write-Host '  No container was replaced: LIVE runs what it ran before.'
                if ($reopen) { Write-Host "  When LIVE looks right, open the tunnel again: docker start $Tunnel" }
            }
            elseif ($Rollback) {
                Write-Host "  The rollback to $Tag did not pass its checks, and LIVE may be half-updated."
                if ($PreviousTag -and $PreviousTag -ne $Tag) {
                    Write-Host "  Before this rollback started, LIVE ran $PreviousTag. To go back to that version:"
                    Write-Host "    pwsh -File scripts\deploy-live.ps1 -Rollback $PreviousTag$reopen"
                }
                Write-Host "  Other deployed tags are in $DeployLog."
            }
            elseif ($PreviousTag -and $PreviousTag -ne $Tag) {
                Write-Host "  LIVE may be half-updated. Roll back to $PreviousTag, which LIVE ran before this deploy:"
                Write-Host "    pwsh -File scripts\deploy-live.ps1 -Rollback $PreviousTag$reopen"
            }
            else {
                Write-Host "  There is no earlier deploy to roll back to (see $DeployLog). Fix the cause and deploy again$(if ($reopen) { ' with -OpenTunnel' })."
            }
        }
    }
    throw
}

Write-Step '12. Summary'
$minutes = [math]::Round(((Get-Date) - $started).TotalMinutes, 1)
$liveTags = @((Invoke-Captured docker @('image', 'ls', $PythonImage, '--format', '{{.Tag}}')).Lines | Where-Object { $_ -and $_ -ne 'dev' -and $_ -ne '<none>' })
Write-Host "  LIVE runs $Tag `"$subject`" ($minutes min)"
Write-Host "  images:      ${PythonImage}:$Tag, ${WebImage}:$Tag"
Write-Host "  previous:    $(if ($PreviousTag) { $PreviousTag } else { 'none, first deploy' })"
Write-Host "  backup:      $backupNote"
Write-Host "  prompts:     $promptsNote"
Write-Host "  doctor:      $doctorNote"
Write-Host '  smoke:       bff and plataforma answer on the edge network; api and surrealdb are not on it'
Write-Host "  tunnel:      $tunnelNote"
if ($tunnelNote -eq 'left stopped') {
    Write-Host "  open it:     $openCommand"
}
if ($PreviousTag -and $PreviousTag -ne $Tag) {
    if ($Rollback) {
        Write-Host "  undo:        LIVE ran $PreviousTag before this rollback: pwsh -File scripts\deploy-live.ps1 -Rollback $PreviousTag"
    }
    else {
        Write-Host "  roll back:   pwsh -File scripts\deploy-live.ps1 -Rollback $PreviousTag"
    }
}
Write-Host "  kill switch: docker stop $Tunnel"
Write-Host "  LIVE tags on this PC: $($liveTags -join ', ')"
Write-Host "  to remove an old pair: docker image rm ${PythonImage}:<tag> ${WebImage}:<tag>"

Write-DeployLog $tunnelNote
Write-Host "  logged in $DeployLog"
