<#
.SYNOPSIS
    Writes the LIVE stack's env file, with fresh secrets, outside the repository.

.DESCRIPTION
    Creates `.env.live` for docker-compose.live.yml (ADR 035):

      - new random secrets, generated on this machine and never shown:
        SURREAL_USER, SURREAL_PASSWORD, OPEN_NOTEBOOK_PASSWORD,
        OPEN_NOTEBOOK_ENCRYPTION_KEY and ESCHOOLING_EDGE_SECRET;
      - the LIVE values of the stage 2 contract (sign-up closed, API docs off,
        secure cookie, the public URL, the upload cap, same-origin UI);
      - ESCHOOLING_LIVE_BACKUPS_DIR, a folder next to the file, created here;
      - CLOUDFLARE_TUNNEL_TOKEN left empty, for the owner to paste.

    It refuses to overwrite an existing file, and refuses a path inside a git
    repository. The file is UTF-8 without a byte order mark, with LF line endings
    and a final newline, because Docker cannot read UTF-16 and a missing final
    newline glues the next appended variable onto the last one (document 20).

.PARAMETER Path
    Where to write the file. Default: %USERPROFILE%\Documents\eschooling-live\.env.live

.PARAMETER BackupsDir
    The LIVE backups folder. Default: a `backups` folder next to the env file.

.EXAMPLE
    pwsh -File scripts\new-live-env.ps1
#>
# After the help block: before it, #Requires hides the help from Get-Help.
#Requires -Version 7.2
[CmdletBinding()]
param(
    [string] $Path = (Join-Path $env:USERPROFILE 'Documents\eschooling-live\.env.live'),
    [string] $BackupsDir
)

Set-StrictMode -Version Latest
$ErrorActionPreference = 'Stop'

$PublicUrl = 'https://eschooling.eschooling-edge.workers.dev'

function New-Secret {
    param([int] $Bytes)
    # URL-safe base64 without padding: no `$`, quote, `#` or space, so neither
    # the env file parser nor compose interpolation can misread a value.
    $raw = [System.Security.Cryptography.RandomNumberGenerator]::GetBytes($Bytes)
    return [Convert]::ToBase64String($raw).TrimEnd('=').Replace('+', '-').Replace('/', '_')
}

function Get-EnclosingRepository {
    param([string] $Folder)
    $current = [System.IO.DirectoryInfo]::new($Folder)
    while ($null -ne $current) {
        if (Test-Path -LiteralPath (Join-Path $current.FullName '.git')) {
            return $current.FullName
        }
        $current = $current.Parent
    }
    return $null
}

$Path = [System.IO.Path]::GetFullPath($Path)
$folder = Split-Path -Parent $Path
if (-not $BackupsDir) {
    $BackupsDir = Join-Path $folder 'backups'
}
$BackupsDir = [System.IO.Path]::GetFullPath($BackupsDir)

if (Test-Path -LiteralPath $Path) {
    Write-Error "$Path already exists. Nothing was changed. LIVE's secrets are generated once: to start over, move that file away yourself, knowing that a new OPEN_NOTEBOOK_ENCRYPTION_KEY cannot decrypt credentials stored with the old one."
}
foreach ($candidate in $folder, $BackupsDir) {
    $repository = Get-EnclosingRepository $candidate
    if ($repository) {
        Write-Error "$candidate is inside the git repository $repository. The LIVE env file and backups live outside every checkout, so no commit, image or worktree can pick them up."
    }
}
if ($env:OneDrive -and $Path.StartsWith($env:OneDrive, [System.StringComparison]::OrdinalIgnoreCase)) {
    Write-Warning "$Path is inside OneDrive: the secrets would be copied to the cloud. Consider a folder outside OneDrive."
}

New-Item -ItemType Directory -Force -Path $folder | Out-Null
New-Item -ItemType Directory -Force -Path $BackupsDir | Out-Null

$user = 'live_' + [Convert]::ToHexString([System.Security.Cryptography.RandomNumberGenerator]::GetBytes(5)).ToLowerInvariant()
$created = (Get-Date).ToString('yyyy-MM-dd HH:mm')

$lines = @(
    "# eSchooling LIVE environment, for docker-compose.live.yml. Written by"
    "# scripts/new-live-env.ps1 on $created."
    "#"
    "# Keep a copy of the secrets in a password manager. Without"
    "# OPEN_NOTEBOOK_ENCRYPTION_KEY, the credentials in LIVE's database and in its"
    "# backups cannot be decrypted. Never reuse these values in DEV, never commit"
    "# this file, and edit it in Notepad: a value typed into PowerShell stays in its"
    "# history."
    "#"
    "# Remove a line rather than leaving its value empty: an empty value reaches the"
    "# container as empty, not as unset. Only the variables docker-compose.live.yml"
    "# lists reach a container."
    ""
    "# --- Secrets, generated on this machine --------------------------------------"
    "SURREAL_USER=$user"
    "SURREAL_PASSWORD=$(New-Secret 32)"
    "OPEN_NOTEBOOK_PASSWORD=$(New-Secret 32)"
    "OPEN_NOTEBOOK_ENCRYPTION_KEY=$(New-Secret 32)"
    "# The same value goes into the Worker secret EDGE_SHARED_SECRET (edge/README.md)."
    "ESCHOOLING_EDGE_SECRET=$(New-Secret 48)"
    ""
    "# --- Cloudflare Tunnel --------------------------------------------------------"
    "# Paste the token of the tunnel eschooling-live after the = sign."
    "CLOUDFLARE_TUNNEL_TOKEN="
    ""
    "# --- LIVE settings (stage 2 contract) -----------------------------------------"
    "ESCHOOLING_PUBLIC_URL=$PublicUrl"
    "ESCHOOLING_CORS_ORIGINS=$PublicUrl"
    "ESCHOOLING_COOKIE_SECURE=true"
    "ESCHOOLING_SIGNUP_OPEN=false"
    "ESCHOOLING_API_DOCS=false"
    "ESCHOOLING_LOGIN_ATTEMPTS=5"
    "ESCHOOLING_LOGIN_WINDOW_SECONDS=900"
    "ESCHOOLING_MAX_UPLOAD_MB=95"
    "ESCHOOLING_API_PUBLIC_URL=same-origin"
    "ESCHOOLING_LIVE_BACKUPS_DIR=$BackupsDir"
    ""
    "# --- Models (optional; see .env.example) --------------------------------------"
    "# Unset, the BFF uses the local provider: Ollama on this PC."
    "# ESCHOOLING_LLM_PROVIDER=hosted"
    "# GROQ_API_KEY="
)
$content = ($lines -join "`n") + "`n"

# `CreateNew` fails if the file appeared in the meantime, so nothing is ever
# overwritten, even by a race.
$stream = [System.IO.File]::Open($Path, [System.IO.FileMode]::CreateNew, [System.IO.FileAccess]::Write)
try {
    $bytes = [System.Text.UTF8Encoding]::new($false).GetBytes($content)
    $stream.Write($bytes, 0, $bytes.Length)
}
finally {
    $stream.Dispose()
}

$names = $lines | Where-Object { $_ -match '^[A-Z0-9_]+=' } | ForEach-Object { ($_ -split '=', 2)[0] }
Write-Host "Wrote $Path"
Write-Host "  variables: $($names -join ', ')"
Write-Host "  backups folder: $BackupsDir"
Write-Host "  no secret value was printed."
Write-Host ""
Write-Host "Next steps (e-schooling/22-hosting-on-this-pc.md, section 3.7):"
Write-Host "  1. Store the five secrets in your password manager: notepad `"$Path`""
Write-Host "  2. In edge\ of the LIVE worktree: create the tunnel, the VPC services, the Worker and its Access protection (edge\README.md, 'The LIVE Worker')."
Write-Host "  3. Still in edge\, give the Worker the same edge secret, piped from this file so it is never shown:"
Write-Host "       (Get-Content `"$Path`" | Where-Object { `$_ -like 'ESCHOOLING_EDGE_SECRET=*' }).Split('=', 2)[1] | npx wrangler secret put EDGE_SHARED_SECRET --config wrangler.live.jsonc"
Write-Host "  4. Paste the tunnel token after CLOUDFLARE_TUNNEL_TOKEN= in Notepad, and save."
Write-Host "  5. Check, then deploy:"
Write-Host "       pwsh -File scripts\deploy-live.ps1 -EnvFile `"$Path`" -DryRun"
Write-Host "       pwsh -File scripts\deploy-live.ps1 -EnvFile `"$Path`""
