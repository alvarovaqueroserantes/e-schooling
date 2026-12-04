# 22 — Hosting eSchooling on this PC

How to serve eSchooling from the owner's Windows laptop. Host facts were read on **13 September 2026**, without changing anything.

**Conventions**

- **(Administrator)** means PowerShell 7 opened with "Run as administrator".
- **(verify in integration)** marks a LIVE step written from the stage 2D build and smoke test that has not yet run against the real tunnel, Worker and Access.
- **The LIVE stack** ([ADR 035](decisions/035-the-live-stack.md)):
  - [`docker-compose.live.yml`](../docker-compose.live.yml), compose project `eschooling-live`, services `surrealdb`, `api`, `worker` (the legacy command worker, which processes added material), `bff`, `plataforma` and `cloudflared`;
  - containers `eschooling-live-<service>-1`, volumes `eschooling-live_live-surreal` and `eschooling-live_live-data`, networks `eschooling-live_backend` and `eschooling-live_edge`;
  - its worktree, `<home>\Documents\GitHub\e-schooling-live`, always detached at the deployed commit;
  - its env file, `<home>\Documents\eschooling-live\.env.live`, and its backups, `<home>\Documents\eschooling-live\backups`, both outside every checkout;
  - images `eschooling-python:<tag>` and `eschooling-plataforma:<tag>`, where the tag is the commit's 12-character SHA.
- **DEV commands** run from the main checkout, `<home>\Documents\GitHub\e-schooling`, never from a worktree. The project name is fixed, so compose would recreate DEV's containers on the worktree's empty folders.
- **LIVE commands** use `docker` with the container name (`docker exec eschooling-live-bff-1 ...`). Only [`scripts/deploy-live.ps1`](../scripts/deploy-live.ps1) runs `docker compose` for LIVE: the compose file refuses to resolve without the env file and the image tag, which the script supplies.
- **Public URL:** `https://eschooling.eschooling-edge.workers.dev`. The Worker name comes from `edge/wrangler.jsonc`; `eschooling-edge` is the subdomain.
- **Git flow:** feature branch from `dev` → PR into `dev` → PR `dev → main`. After merging into `main`, `scripts/deploy-live.ps1` deploys LIVE (§4).

Background: [ADR 032](decisions/032-remote-access-through-a-cloudflare-worker.md), [ADR 035](decisions/035-the-live-stack.md), [edge/README.md](../edge/README.md), and the Docker section of [20-moving-to-another-machine.md](20-moving-to-another-machine.md).

## 1. What runs where

```
evaluator's browser
   │ HTTPS
   ▼
Cloudflare Access ─ team floral-flower-13d8 · One-time PIN · "Emails" policy
   ▼
Worker "eschooling" on eschooling-edge.workers.dev   /api/*, /learn/* → BFF · rest → UI
   ▼
Workers VPC ──▶ Cloudflare Tunnel (dialled out from the PC; the router stays closed)
═══════════════════════════════ this laptop ═══════════════════════════════
Docker Desktop (WSL 2)
  LIVE  eschooling-live   edge network:    cloudflared → plataforma :3001 · bff :5056
                          backend network: bff → api :5055 → surrealdb :8000 ← worker
                          no published ports; named volumes; backups outside the repo
  DEV   eschooling        same services minus cloudflared, ports on 127.0.0.1 only, never tunnelled
        │ http://host.docker.internal:11434 (ESCHOOLING_OLLAMA_URL)
        ▼
Ollama, native on Windows: local models for the free tier
```

| Component | What it is | Starts how |
|---|---|---|
| Access | Email one-time PIN in front of the whole Worker; **Emails** policy; scope **All traffic** | Always on |
| Worker | Router in [`edge/`](../edge/README.md); offline page when the PC is unreachable | Deployed with Wrangler |
| Tunnel | Remotely managed Cloudflare Tunnel `eschooling-live`, reached through Workers VPC | LIVE's `cloudflared` container |
| LIVE stack | What the evaluator uses, built from `main` ([`docker-compose.live.yml`](../docker-compose.live.yml)) | Docker Desktop; `scripts/deploy-live.ps1` (§4) |
| DEV stack | [`docker-compose.eschooling.yml`](../docker-compose.eschooling.yml), branch `dev` | Docker Desktop |
| Ollama | `ollama serve` 0.32.15; `bge-m3` is eSchooling's embedding model | Task "Ollama Server" at sign-in |
| Backups | [`backup.py`](tools/backup.py), run by each stack's BFF every 7 days; 4 verified copies kept per stack, plus LIVE's pre-deploy copies | Automatic; offsite copy by hand (§3.6) |

**Exposed to the internet:** only the Worker's URL, behind Access. The tunnel dials out, and DEV is never behind it.

**Never reachable directly:** no router forwarding, no `0.0.0.0` mapping, no quick tunnel. LIVE's 3001 and 5056 go out only through the Worker.

| Port | Service | Why |
|---|---|---|
| 3001 | Product UI | The app itself |
| 5056 | BFF | Accounts and child links; sign-up is open |
| 5055 | Legacy API | One shared password guards everything |
| 8000 | SurrealDB | The whole database |
| 11434 | Ollama | No authentication: anyone can run, pull or delete models |

**Publish container ports on `127.0.0.1` only.** Docker Desktop's firewall rule admits inbound traffic on Public networks.

## 2. Host state on 13 September 2026

| Area | Found | Status |
|---|---|---|
| Machine | Windows 11 Home, Ryzen AI 9 365, 31 GB RAM, RTX 5070 Laptop (8 GB VRAM), 590 GB free | OK |
| Power on AC | Plan Balanced: sleep never, hibernate never, lid close does nothing | OK |
| Power on battery | Lid close sleeps; Modern Standby is the only sleep state; unclean shutdowns on 16 and 21 August | ACTION NEEDED: keep it plugged in (§3.4) |
| Sign-in | `AutoAdminLogon=0`. On 9 September: update restart at 11:02, sign-in at 16:25, so down 5 h 23 min | ACTION NEEDED (§3.4) |
| Windows Update | Active hours 17:00–10:00; update restarts on 21 August at 12:51 and 9 September at 11:02 | ACTION NEEDED (§3.4) |
| Docker Desktop | 4.48.0. Its Run key entry exists (as do OneDrive, Notion and Teams), but `AutoStart=False` **and** the entry is Disabled in Startup apps; started by hand at 16:31 on 9 September | ACTION NEEDED (§3.3) |
| DEV containers | `restart: unless-stopped`, ports on `127.0.0.1` | OK |
| WSL 2 | No `.wslconfig`, so Docker's VM takes 15.1 GB | ACTION NEEDED after stage 3 (§3.5) |
| Ollama at sign-in | Task "Ollama Server" with a logon trigger started Ollama at the 16:25 sign-in. Its console is a Windows Terminal tab that stops Ollama when closed, and it runs at below-normal priority | ACTION NEEDED (§3.2) |
| Ollama settings | User variables `OLLAMA_HOST=0.0.0.0:11434`, `OLLAMA_CONTEXT_LENGTH=32768`, `OLLAMA_FLASH_ATTENTION=1`, `OLLAMA_KV_CACHE_TYPE=q8_0`, `OLLAMA_KEEP_ALIVE=24h`, `OLLAMA_NUM_PARALLEL=1`; listening on `:::11434` | ACTION NEEDED (§3.1) |
| **Firewall** | Two "ollama.exe" rules allow any port from any address on the **Public** profile; "Ollama LAN" allows 11434 from any address on Private. The network "vodafone94D0 2" is Private, so this Wi-Fi and any public Wi-Fi can use Ollama | **ACTION NEEDED: security (§3.1)** |
| Containers → Ollama | Measured: `bff` → `host.docker.internal:11434` arrives from `127.0.0.1`, through `com.docker.backend` | OK: option A of §3.1 is viable |
| Ollama app | Installed, not running. On 21 August an update started it while another Ollama server held the port, and it failed to bind 11434 | OK: keep it off (§3.2) |
| Backups | DEV: 4 verified copies, 122 MB, on the database's own disk | ACTION NEEDED (§3.6) |
| Not ours | Quick tunnel to 4173, `metabase` on 3000 | See §8 |

## 3. One-time host setup

### 3.1 Close the Ollama exposure

**Why.** Ollama has no authentication. First make sure nothing else on the network uses it; the "Ollama LAN" rule suggests something once did. For the tests, the laptop's address is `(Get-NetIPConfiguration | Where-Object IPv4DefaultGateway).IPv4Address.IPAddress`.

#### Option A: loopback only (preferred, test first)

Docker Desktop connects containers to the host from `127.0.0.1` (measured), and the firewall never filters loopback.

1. Set the variable:

   ```powershell
   [Environment]::SetEnvironmentVariable('OLLAMA_HOST', '127.0.0.1:11434', 'User')
   ```

2. Restart Ollama through its task **(Administrator)**:

   ```powershell
   Stop-ScheduledTask -TaskName 'Ollama Server'
   Get-Process ollama -ErrorAction SilentlyContinue | Stop-Process -Force
   Start-ScheduledTask -TaskName 'Ollama Server'
   ```

3. Check that only `127.0.0.1` is listening. If `::` remains, sign out and back in once.

   ```powershell
   Get-NetTCPConnection -LocalPort 11434 -State Listen | Select-Object LocalAddress, LocalPort
   ```

4. Test from a container (DEV). Expect `{"version":"0.32.15"}`.

   ```powershell
   Set-Location <home>\Documents\GitHub\e-schooling
   docker compose -f docker-compose.eschooling.yml exec bff curl -s http://host.docker.internal:11434/api/version
   ```

5. If step 4 answered, switch the three rules off **(Administrator)**. A week later, run the same line with `Remove-NetFirewallRule`.

   ```powershell
   Get-NetFirewallRule -DisplayName 'ollama.exe', 'Ollama LAN' | Disable-NetFirewallRule
   ```

**Undo:** set `OLLAMA_HOST` back to `0.0.0.0:11434`, repeat step 2, and run `Enable-NetFirewallRule` on the same rules. If step 4 fails, undo and use option B.

#### Option B: keep `0.0.0.0`, narrow the firewall (if A fails)

1. Find the WSL/Docker virtual adapter's subnet. On 13 September it was `192.168.96.1/20`, so `192.168.96.0/20`.

   ```powershell
   Get-NetIPAddress -InterfaceAlias 'vEthernet (WSL*)' -AddressFamily IPv4 | Select-Object InterfaceAlias, IPAddress, PrefixLength
   ```

2. Switch off the Public rules and restrict the LAN rule to that subnet and localhost **(Administrator)**:

   ```powershell
   Get-NetFirewallRule -DisplayName 'ollama.exe' | Disable-NetFirewallRule
   Get-NetFirewallRule -DisplayName 'Ollama LAN' | Set-NetFirewallRule -RemoteAddress '192.168.96.0/20', '127.0.0.1'
   ```

3. Test from a container, as in option A, step 4.

Notes:
- The subnet only matters to WSL distributions such as Ubuntu, and it can change after a reboot.
- If Windows asks to allow `ollama.exe` on a network, choose Cancel.

**Undo:** run `Enable-NetFirewallRule` on "ollama.exe", then `Set-NetFirewallRule -DisplayName 'Ollama LAN' -RemoteAddress Any`.

#### Verify either option from another device

From a phone on the same Wi-Fi, `http://<laptop address>:11434/api/version` must not answer. Testing from the laptop itself proves nothing.

### 3.2 Ollama starts at sign-in

**Why.** If Ollama does not come back after a restart, nothing that needs a model works.

**Already in place.** The task "Ollama Server" runs `ollama.exe serve` at sign-in. It restarts Ollama up to 3 times, runs on battery and has no time limit. Two gaps remain:
- **A console that is easy to close.** Its console is a tab in a Windows Terminal window, which opened in the same second as Ollama. Closing that window stops Ollama.
- **Low priority.** It runs at below-normal priority, the Task Scheduler default.

**Fix (Administrator).** Run it in a windowless console host at normal priority. `--headless` is a switch Windows uses internally for pseudo-consoles. Some security tools flag it, because malware uses it too.

```powershell
$task = Get-ScheduledTask -TaskName 'Ollama Server'
$task.Settings.Priority = 5
$action = New-ScheduledTaskAction -Execute "$env:WINDIR\System32\conhost.exe" -Argument "--headless `"$env:LOCALAPPDATA\Programs\Ollama\ollama.exe`" serve"
Set-ScheduledTask -TaskName 'Ollama Server' -Action $action -Settings $task.Settings
```

Then restart it, as in §3.1 option A, step 2.

**Verify.** `LastTaskResult` 267009 means running, and `PriorityClass` must read `Normal`. Then sign out and in: Ollama must answer, with no terminal window.

```powershell
Get-ScheduledTaskInfo -TaskName 'Ollama Server' | Select-Object LastRunTime, LastTaskResult
Get-Process ollama | Select-Object Id, PriorityClass
Invoke-RestMethod http://127.0.0.1:11434/api/version
```

**Undo (Administrator):** run the fix again with `Priority = 7` and `-Execute "$env:LOCALAPPDATA\Programs\Ollama\ollama.exe" -Argument 'serve'`.

**If the task is ever missing (Administrator).** Pass every setting: the defaults would stop Ollama on battery and after 3 days.

```powershell
$action = New-ScheduledTaskAction -Execute "$env:WINDIR\System32\conhost.exe" -Argument "--headless `"$env:LOCALAPPDATA\Programs\Ollama\ollama.exe`" serve"
$trigger = New-ScheduledTaskTrigger -AtLogOn -User $env:USERNAME
$settings = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) -MultipleInstances IgnoreNew -Priority 5
Register-ScheduledTask -TaskName 'Ollama Server' -Action $action -Trigger $trigger -Settings $settings
```

**Use the Ollama app or the task, never both.** Next to the task, the app's server fails because the port is taken. An Ollama update starts the app, so after an update:
1. Quit the app from the tray.
2. Delete any Ollama shortcut in `shell:startup`.
3. Restart the task.

### 3.3 Docker Desktop starts at sign-in

**Why.** The stack only runs while Docker Desktop runs.

1. In Docker Desktop, go to Settings → General, tick **Start Docker Desktop when you sign in to your computer**, then Apply.
2. In Task Manager → Startup apps, enable **Docker Desktop**. Windows keeps its own switch for this, and it is Disabled today.

**Verify.** Expect `True` and `2` (`3` means disabled). After the next sign-in, `docker ps` must answer without you opening anything.

```powershell
(Get-Content "$env:APPDATA\Docker\settings-store.json" -Raw | ConvertFrom-Json).AutoStart
(Get-ItemProperty 'HKCU:\Software\Microsoft\Windows\CurrentVersion\Explorer\StartupApproved\Run').'Docker Desktop'[0]
```

**Restart policies.** With `restart: unless-stopped`:
- containers that were running come back when Docker Desktop starts;
- a container you stopped stays stopped, the kill switch included;
- `docker compose down` removes containers until the next `up -d` or deploy.

**Resource Saver** (Settings → Resources → Advanced) stops Docker's VM only when no container has run for a while. That never happens while the stack is up, and it never pauses running containers.

**Undo:** untick the setting and disable the Startup apps entry.

### 3.4 Staying up

**Keep it plugged in.** The AC settings are already right. On battery, closing the lid sleeps the laptop, and in Modern Standby the stack stops answering. After big updates, check that the AC value is `0x00000000`. Each output ends with two current values, AC first and battery second.

```powershell
powercfg /q SCHEME_CURRENT SUB_SLEEP STANDBYIDLE
powercfg /q SCHEME_CURRENT SUB_BUTTONS LIDACTION
```

If not, run `powercfg /change standby-timeout-ac 0`, then `powercfg /setacvalueindex SCHEME_CURRENT SUB_BUTTONS LIDACTION 0`, then `powercfg /setactive SCHEME_CURRENT`.

**Windows Update restarts.** Active hours cover at most 18 hours, so a restart window always remains.
- **Get warned.** Turn on Settings → Windows Update → Advanced options → **Notify me when a restart is required to finish updating**.
- **Pick the time.** When a restart is pending, use **Schedule the restart**. This prints `True` while one is pending:

  ```powershell
  Test-Path 'HKLM:\SOFTWARE\Microsoft\Windows\CurrentVersion\WindowsUpdate\Auto Update\RebootRequired'
  ```

- **During an evaluation window**, use **Pause updates** (up to 5 weeks) and resume when it ends. Security fixes wait too.

**Automatic sign-in: the trade-off.**

| | Without (today) | With |
|---|---|---|
| After a restart | Down until someone signs in (5 h 23 min on 9 September) | Back in minutes |
| Laptop lost, or a stranger at the keyboard | Locked | An open desktop: Docker, the database, backups, `.env` secrets |

**Recommendation: no automatic sign-in by default.**

1. Turn on Settings → Accounts → Sign-in options → **Use my sign-in info to automatically finish setting up after an update**. After an update restart, Windows signs in and locks the screen, so Docker Desktop and the Ollama task start.
   - By default, this only happens with device encryption on (Settings → Privacy & security → Device encryption).
   - It does not cover crashes or power cuts.
   - Confirm it after the next update restart (§6, last step).
2. Use the restart notifications and scheduling above.
3. After anything unexpected, sign in soon and follow §6.

**Sysinternals Autologon** is described here but not recommended by default. It stores the password encrypted as an LSA secret, not as plain text in the registry. To use it, run `Autologon64.exe`, type the password in its window (never on a command line) and click Enable; Disable undoes it. Only consider it with device encryption on, plus a logon task that runs `rundll32.exe user32.dll,LockWorkStation` to lock the screen at once.

### 3.5 WSL memory cap

**Why.** Docker's VM may take half the RAM: 15.1 GB today, while the DEV stack uses about 1 GB at rest. A model bigger than the 8 GB of VRAM keeps its remaining layers in system RAM. There it competes with the VM, which also holds on to file cache.

```ini
[wsl2]
memory=12GB
processors=8
swap=4GB
```

- **`memory`:** the final value depends on the model chosen in stage 3. Leave Windows a few GB, plus the part of the model that does not fit in VRAM, and give the VM the rest.
- **`processors=8`:** leaves 12 of the 20 threads to Windows and Ollama.
- **`swap`:** turns a memory spike into slowness instead of a killed container.

**Apply** outside evaluation hours, because this stops every container:
1. Quit Docker Desktop.
2. Run:

   ```powershell
   Set-Content -Path "$env:USERPROFILE\.wslconfig" -Encoding ascii -Value '[wsl2]', 'memory=12GB', 'processors=8', 'swap=4GB'
   wsl --shutdown
   ```

3. Start Docker Desktop.

**Verify:** `docker info --format '{{.MemTotal}} {{.NCPU}}'` shows just under 12 GiB and `8`.

**Undo:** delete the file, run `wsl --shutdown` and start Docker Desktop. The file applies to every WSL 2 distribution.

### 3.6 Offsite copy of backups

**Why.** Each BFF makes a verified backup every 7 days and keeps 4 (`ESCHOOLING_BACKUP_DAYS`, `ESCHOOLING_BACKUP_KEEP`, folder `ESCHOOLING_BACKUPS`). All copies sit on the database's own disk, so they survive a deletion, not a dead disk or a stolen laptop.

**One folder per stack, never shared.** The automatic backup prunes its own folder down to the newest 4 verified copies, so two stacks writing into one folder would delete each other's history.

| Stack | Host folder | In the container |
|---|---|---|
| DEV | `<home>\Documents\GitHub\e-schooling\backups` | `/backups` |
| LIVE | `<home>\Documents\eschooling-live\backups` (`ESCHOOLING_LIVE_BACKUPS_DIR`) | `/backups` |
| LIVE, before each deploy | `<home>\Documents\eschooling-live\backups\pre-deploy`, newest 5 kept by the deploy script | `/backups/pre-deploy` |

The automatic backup only looks at the folder's own subfolders, so the `pre-deploy` copies never count towards its 4, and deploys never push the weekly history out.

**What a backup holds.** The whole database (accounts, children's profiles, sessions, material) and every upload. It does not hold `.env`: keep that in a password manager, because without `OPEN_NOTEBOOK_ENCRYPTION_KEY` restored credentials cannot be decrypted.

**Backups contain family data: only demo data may go to consumer cloud storage unencrypted.** When unsure, treat a backup as family data.

| Option | Fits | Watch out |
|---|---|---|
| OneDrive folder (`<home>\OneDrive`, already installed) | Demo data | Microsoft holds a readable copy; deleted files stay 30 days in the online recycle bin |
| Encrypted archive in OneDrive, for example 7-Zip (not installed today) with `7z a -t7z -mhe=on -p` | Family data | The password lives in a password manager, not beside the archive |
| External disk | Family data, no third party | Only as fresh as the last copy; unplug it afterwards |

Copy the newest verified backup. LIVE's folder is shown; for DEV, use `<home>\Documents\GitHub\e-schooling\backups` and another target folder. `robocopy` exit codes below 8 mean success.

```powershell
$backups = '<home>\Documents\eschooling-live\backups'
$latest = Get-ChildItem $backups -Directory | Sort-Object Name | Where-Object {
    $manifest = Join-Path $_.FullName 'manifest.json'
    (Test-Path $manifest) -and (Get-Content $manifest -Raw | ConvertFrom-Json).checked
} | Select-Object -Last 1
$target = Join-Path $env:OneDrive "eSchooling-live-backups\$($latest.Name)"
robocopy $latest.FullName $target /E /R:1 /W:1
```

LIVE is meant to hold demo data only (ADR 032), but its backups also hold the evaluator's account. When unsure, use the encrypted archive or the external disk rather than the plain OneDrive copy.

**Verify:** `(Get-ChildItem <folder> -Recurse -File | Measure-Object Length -Sum).Sum` gives the same total for source and copy.

**When:** weekly, the day after the automatic backup.

**Undo:** delete the copy, and empty the OneDrive recycle bin if it held more than demo data.

### 3.7 The LIVE stack, first time

**Why.** LIVE runs from `main`, beside DEV, with its own secrets, volumes and backups, and it is reached only through the Worker. The order below is what keeps the app off the internet: the Worker is deployed and behind Access before `cloudflared` ever connects, so until then it can only show its offline page.

**Before you start:** §3.1 to §3.3 are done, Docker Desktop is running, `main` contains stage 2 (this stack and the app hardening its settings rely on), and `ghuse` shows `arx`.

1. **Create the LIVE worktree**, detached at `main`. Deploys keep it up to date from then on.

   ```powershell
   git -C <home>\Documents\GitHub\e-schooling fetch origin
   git -C <home>\Documents\GitHub\e-schooling worktree add --detach <home>\Documents\GitHub\e-schooling-live origin/main
   Set-Location <home>\Documents\GitHub\e-schooling-live
   ```

2. **Generate the LIVE env file.** It writes `<home>\Documents\eschooling-live\.env.live` with new secrets, the LIVE settings and an empty `CLOUDFLARE_TUNNEL_TOKEN`, and creates the `backups` folder next to it. It prints no secret and never overwrites a file.

   ```powershell
   pwsh -File scripts\new-live-env.ps1
   ```

3. **Save the five secrets in your password manager** (`notepad <home>\Documents\eschooling-live\.env.live`). Without `OPEN_NOTEBOOK_ENCRYPTION_KEY`, the credentials in LIVE's database and backups cannot be decrypted.

4. **Set up the edge** from `edge\` in the LIVE worktree: `npm ci`, the Wrangler login from [edge/README.md](../edge/README.md), then its section "The LIVE Worker", steps 1 to 7: the tunnel `eschooling-live`, the two VPC services (only ever `bff` and `plataforma`), `wrangler.live.jsonc` with invocation logs left off, the Worker, Access with the **Emails** policy and scope **All traffic**, the edge secret piped from `.env.live`, and the tunnel token pasted into `.env.live`. Turn on two-factor authentication for the Cloudflare account if it is not on already: whoever can edit the VPC services can point the tunnel anywhere this PC reaches. **(verify in integration)**

5. **Dry run, then deploy.** The dry run must end with `preflight passed`. The first deploy builds both images, which takes a few minutes, starts `surrealdb`, `api`, `worker`, `bff` and `plataforma`, and creates and starts `cloudflared` only after the migrations and the smoke check pass.

   ```powershell
   pwsh -File scripts\deploy-live.ps1 -DryRun
   pwsh -File scripts\deploy-live.ps1
   ```

   On a new database the doctor reports failures (no models, no transformations yet). They are expected at this point and do not stop the deploy. A note that Ollama listens on every interface points at §3.1, and does not stop it either.

6. **Check the public URL** in a private window: the Access login, the PIN, then the app's landing page and not the offline page. The connector log must show `Registered tunnel connection`. **(verify in integration)**

   ```powershell
   docker logs --tail 20 eschooling-live-cloudflared-1
   ```

7. **Set up the app inside LIVE:** your own account (§5, step 2), then the free tier, the prompts and the doctor until it passes. Pull the tier's models on the host first. `provider.py --tier free` does the whole model setup a new database needs: the Ollama credential at `http://host.docker.internal:11434`, the models registered and linked to it with the 32,768-token window, and the default embedding model, which vector search needs ([document 25](25-model-tiers.md) §5). Restart `api` when it asks, so Esperanto reads the credential again, and `worker` with it, which runs the embeddings of added material.

   ```powershell
   ollama pull gemma4:26b-a4b-it-qat
   ollama pull bge-m3
   docker exec eschooling-live-bff-1 python e-schooling/tools/provider.py --tier free
   docker restart eschooling-live-api-1 eschooling-live-worker-1
   docker exec eschooling-live-bff-1 python e-schooling/tools/transformations.py
   docker exec eschooling-live-bff-1 python e-schooling/tools/doctor.py
   ```

   It stops without changing anything if Ollama does not answer, a model is not pulled, or the database already has a different default embedding model, and says which. Its note that there is no `.env` is expected: LIVE's provider setting is in `.env.live`, where an empty `ESCHOOLING_LLM_PROVIDER` means local. A hosted tier on LIVE is document 25 §3.3.

8. **Confirm the isolation** with the check under §7, and add LIVE's folder to the offsite copy (§3.6).

**Undo:** stop the stack, tunnel first. The containers stay stopped across restarts, and the volumes keep LIVE's database until someone removes them on purpose.

```powershell
docker stop eschooling-live-cloudflared-1 eschooling-live-plataforma-1 eschooling-live-bff-1 eschooling-live-worker-1 eschooling-live-api-1 eschooling-live-surrealdb-1
```

To bring LIVE back after that, start everything but the tunnel so the deploy can back up the database, then deploy with `-OpenTunnel`. Without the switch a deploy leaves a stopped tunnel stopped, because it cannot tell this from the kill switch.

```powershell
docker start eschooling-live-surrealdb-1 eschooling-live-api-1 eschooling-live-worker-1 eschooling-live-bff-1 eschooling-live-plataforma-1
pwsh -File scripts\deploy-live.ps1 -OpenTunnel
```

## 4. Daily operation

### Health check

1. **Containers.** Every `eschooling-live-*` container must be `Up`, and `(healthy)` where it has a health check.

   ```powershell
   docker ps --format 'table {{.Names}}\t{{.Status}}'
   ```

2. **Doctor.** Exit code 0 means nothing failed. On 13 September, DEV ran 12 checks: none failed, and one gave an optional warning. With local models, doctor also checks Ollama and the models.

   ```powershell
   # LIVE, from anywhere
   docker exec eschooling-live-bff-1 python e-schooling/tools/doctor.py
   # DEV, from the main checkout
   docker compose -f docker-compose.eschooling.yml exec bff python e-schooling/tools/doctor.py
   ```

3. **Ollama.** `Invoke-RestMethod http://127.0.0.1:11434/api/version` must answer, and `ollama ps` must list only the models eSchooling uses.
4. **Public URL.** In a private browser window it must show the Access login of `floral-flower-13d8`, never the app. From PowerShell, expect `302` and a URL on `floral-flower-13d8.cloudflareaccess.com`. **A `200` means Access is off: use the kill switch.**

   ```powershell
   curl.exe -s -o NUL -w "%{http_code} %{redirect_url}`n" https://eschooling.eschooling-edge.workers.dev/
   ```

5. **Backups.** The newest copy must be under 7 days old and verified.

   ```powershell
   docker exec eschooling-live-bff-1 python e-schooling/tools/backup.py --list
   ```

   A bare `--check` restores the newest copy into a throwaway namespace. Spelled out, that is `--check LATEST`. The pre-deploy copies are listed with `--list --to /backups/pre-deploy`.
6. **Pending restart.** Run the `Test-Path` from §3.4.

### Deploy after merging to `main`

Once CI is green, merge the `dev → main` PR. Then, from the LIVE worktree:

```powershell
Set-Location <home>\Documents\GitHub\e-schooling-live
pwsh -File scripts\deploy-live.ps1 -DryRun
pwsh -File scripts\deploy-live.ps1
```

What [`deploy-live.ps1`](../scripts/deploy-live.ps1) does, and stops at the first failure:

1. **Preflight**, before changing anything:
   - Docker answers;
   - `.env.live` has every required variable (checked by name, never printed), no byte order mark, a final newline and no glued lines, and no secret equal to DEV's;
   - the backups folder is a full path, exists, and is outside every checkout;
   - DEV and LIVE share no storage, in either direction: no DEV container mounts a LIVE volume, and no LIVE folder is equal to, inside or around a folder a DEV container binds, or inside a checkout;
   - LIVE has no database whose bff is not running, which could not be backed up;
   - `origin` is `alvarovaqueroserantes/e-schooling`, `gh` is on `alvarovaqueroserantes`, and the LIVE worktree is detached and clean.

   It also names, as notes, the shell variables it will hide from compose, and warns if Ollama listens on every interface (§3.1).
2. **Worktree:** `git fetch`, then the LIVE worktree moves to `origin/main`, detached. It is created if missing.
3. **Build:** `eschooling-python:<tag>` (production target, no dev dependencies) and `eschooling-plataforma:<tag>` (`same-origin`). LIVE keeps serving meanwhile.
4. **Tunnel closed:** a running `cloudflared` is stopped. From here until step 11, visitors get the offline page.
5. **Backup:** a verified backup of the running LIVE into `backups\pre-deploy`, keeping the newest 5. A failed backup stops the deploy before anything is replaced.
6. **Up:** `docker compose -p eschooling-live -f docker-compose.live.yml --env-file <.env.live> up -d` for `surrealdb`, `api`, `worker`, `bff` and `plataforma`.
7. **Health:** those five healthy within 10 minutes, and running the new tag.
8. **Schema and prompts:** `migrate.py` (must pass), then `transformations.py`.
9. **Doctor**, reported but not blocking.
10. **Smoke** from the `edge` network, the way `cloudflared` sees the stack: `bff` `/health` and `plataforma` `/` answer 200, while `api` and `surrealdb` do not even resolve.
11. **Tunnel:** started again if it was running, or created on a first deploy, and waited for until it is connected. A tunnel that was already stopped (the kill switch, or an earlier failed deploy) stays stopped and the summary says how to open it, unless you pass `-OpenTunnel`.
12. **Summary** with the tag, the previous tag, the tunnel's state and the rollback command, also appended to `<home>\Documents\eschooling-live\deploys.log`.

**If it stops:**
- **In steps 2 and 3**, LIVE is exactly as it was.
- **In steps 4 to 10**, the tunnel stays stopped and the script prints the rollback command, with `-OpenTunnel` when the deploy had closed a running tunnel, so the rollback reopens it only if its own checks pass.
- **In step 11**, the new version is deployed and verified, and only the tunnel failed to connect, for example while Cloudflare is blocked from this network (§7, the "From Spain" row). **Do not roll back**: the database is already migrated for this version. Open the tunnel with `docker start eschooling-live-cloudflared-1` once Cloudflare is reachable. If the tunnel container was never created, the script prints `-Rollback <this tag> -OpenTunnel` instead, which starts the same version again.

**`-OpenTunnel`** starts the tunnel at the end of a deploy or rollback whose checks all pass, even if it was stopped before. Use it after a failed deploy, or to end the kill switch together with a deploy. A failed deploy still leaves the tunnel stopped.

**Your shell cannot change LIVE.** Compose prefers a variable set in the shell over the env file's, and fills `${NAME:-default}` and valueless keys from the shell too. So while compose runs, the script removes from its own environment every variable the compose file references, every key of `.env.live`, and every `ESCHOOLING_`, `SURREAL_`, `OPEN_NOTEBOOK_`, `OLLAMA_`, `GROQ_`, `DEEPINFRA_`, `CLOUDFLARE_` and `TUNNEL_` variable, plus `COMPOSE_PROFILES`, and puts them back afterwards.

Finish with the health check. `-SkipBackup` deploys without step 5, for when LIVE is too broken to back up.

### Rollback

Every deploy leaves its images behind, tagged with its commit, so going back is starting the previous pair again. The summary and `deploys.log` name the previous tag.

```powershell
Set-Location <home>\Documents\GitHub\e-schooling-live
pwsh -File scripts\deploy-live.ps1 -Rollback <previous tag> -DryRun
pwsh -File scripts\deploy-live.ps1 -Rollback <previous tag>
```

- It skips the fetch and the build, checks out that commit (for its compose file), and runs the same steps in the same order: tunnel closed, backup, the app services, health, schema, doctor, smoke, tunnel.
- **A commit from before the worker** has no `worker` service. A rollback to one starts the four services it defines, removes the worker container, and prints a note: in that version adding material fails after five minutes.
- **Migrations only go forward.** A rollback does not undo a schema migration the newer deploy applied. If the older code cannot work with it, the way back for the data is the `pre-deploy` backup that deploy made, restored into an empty database with `backup.py --restore` ([document 20](20-moving-to-another-machine.md)). That replaces everything written since, so it is a decision, not a routine step.
- **After a failed deploy, roll back with `-OpenTunnel`**, as the script prints: the failed deploy left the tunnel stopped, and the switch reopens it only if the rollback's checks pass. Without it, check LIVE (health check above) and open it with `docker start eschooling-live-cloudflared-1`.
- **If the rollback itself fails**, the script names the tag LIVE ran before the rollback started, which is the version you were rolling back from. Going back to it is often right when the older code cannot work with the newer schema; `deploys.log` lists the other tags.
- **Images of other deploys** accumulate (the Python one is about 2.4 GB, mostly shared layers). `docker image ls eschooling-python` lists the tags; keep the current and the previous pair, and remove older ones with `docker image rm eschooling-python:<tag> eschooling-plataforma:<tag>`.

### Kill switch

The kill switch closes the public entrance at once. The Worker serves its offline page, and the stack keeps running locally.

- **LIVE.** With `restart: unless-stopped`, the container stays stopped across restarts until you start it again. Deploys and rollbacks leave it stopped too, unless run with `-OpenTunnel`; if one changed the tunnel's settings, its summary prints a `-Rollback <tag> -OpenTunnel` command instead of `docker start`, because only a recreated container carries the new settings.

  ```powershell
  docker stop eschooling-live-cloudflared-1
  # to reopen:
  docker start eschooling-live-cloudflared-1
  ```

- **A `wrangler tunnel run` connector**, as in the spike. Press Ctrl+C in its terminal, or run the line below, which spares the unrelated quick tunnel (§8):

  ```powershell
  Get-CimInstance Win32_Process | Where-Object { $_.CommandLine -match 'tunnel run' -and $_.ProcessId -ne $PID } | ForEach-Object { Stop-Process -Id $_.ProcessId }
  ```

- **Away from the PC.** Disable the Worker's `workers.dev` route under Workers & Pages → `eschooling` → Settings → Domains & Routes.

### Changing `.env` on Windows

- **Paste secrets such as the tunnel token in Notepad** (`notepad .env`). A value typed in PowerShell stays in its history.
- **Watch the last line.** `Add-Content` glues the new variable onto it when the file lacks a final newline, and the variable silently does not exist.
- **Watch the encoding.** Windows PowerShell 5.1's `Out-File` writes UTF-16, which Docker cannot read.
- **Check names without printing secrets:** `Get-Content .env | ForEach-Object { ($_ -split '=', 2)[0] }`. Then recreate the containers.
- **LIVE's file is `<home>\Documents\eschooling-live\.env.live`**, with the same traps. After changing it, run `scripts\deploy-live.ps1`: its preflight catches a missing final newline, a byte order mark, UTF-16 and glued lines, and the deploy recreates the containers that changed. Remove a line rather than leaving its value empty: an empty value reaches the container as empty, and an empty `ESCHOOLING_BACKUP_DAYS` turns backups off.

## 5. Giving the evaluator access

1. **Allow their email in Access.** In the Cloudflare dashboard, open Zero Trust (team `floral-flower-13d8`) → Access controls → Policies → the eSchooling policy. Under Include, choose **Emails**, add the address and save.
   - **Never use "Email domain".** It builds `@name@domain`, which nobody satisfies.
   - **Keep your own addresses** on the list, so a broken policy cannot lock you out.
   - **Keep the list short.** Anyone on it can also sign up for app accounts.
   - **Leave the other settings alone.** The Worker's Access scope stays **All traffic**, and **One-time PIN** stays enabled under Integrations → Identity providers.
2. **Create their app account.** It asks twice for a password of at least 8 characters. Paste a random one you will not keep; step 3 replaces it. Sign-up is closed on LIVE, so this command is the only way in.

   ```powershell
   [Convert]::ToBase64String([Security.Cryptography.RandomNumberGenerator]::GetBytes(18)) | Set-Clipboard
   docker exec -it eschooling-live-bff-1 python e-schooling/tools/account.py --email evaluator@example.com --create
   Set-Clipboard -Value ' '
   ```

3. **Share credentials safely: send a link, not a password.**

   ```powershell
   docker exec eschooling-live-bff-1 python e-schooling/tools/account.py --email evaluator@example.com --reset --web https://eschooling.eschooling-edge.workers.dev
   ```

   It prints `https://eschooling.eschooling-edge.workers.dev/reset?t=<token>`.
   - The link works once, for 30 minutes, and a new link cancels the old one.
   - Send it privately when the evaluator is ready. They pass Access with a PIN from their own inbox, then choose their password.
   - Without `--web`, the link points at `http://localhost:3001`.
4. **Reset their password later** with the same command. The new password signs the account out everywhere.
5. **Remove access afterwards.**
   - Remove the address from **Emails**.
   - Revoke their Access session, which otherwise lives until it expires: Zero Trust → Team & Resources → Users (My Team in older dashboards) → the evaluator → Revoke session.
   - Lock the app account, since there is no delete command: run `account.py --email evaluator@example.com --change` with a random password. It also closes the account's sessions.

## 6. After a reboot: checklist

1. Sign in, unless Windows did it to finish an update, and give Docker Desktop and Ollama two minutes.
2. **Check that Ollama runs, on loopback only.** If it does not, run `Start-ScheduledTask -TaskName 'Ollama Server'` **(Administrator)**.

   ```powershell
   Get-ScheduledTaskInfo -TaskName 'Ollama Server' | Select-Object LastRunTime, LastTaskResult
   Get-NetTCPConnection -LocalPort 11434 -State Listen | Select-Object LocalAddress
   ```

3. **Check that `docker ps` shows the containers up.** If LIVE is missing or stopped, run `scripts\deploy-live.ps1` from the LIVE worktree rather than an improvised `up`. If only the kill switch stopped `cloudflared`, `docker start eschooling-live-cloudflared-1` is enough.
4. **Check that each data folder belongs to one stack** (§7, last row).
5. **Check doctor and the public URL.** Doctor must pass; the URL must show the Access login, then the app rather than the offline page.
6. **Find out why it restarted.** In the output below:
   - `1074` is a planned restart; for Windows Update its message names `MoUsoCoreWorker.exe` or `TrustedInstaller.exe`.
   - `41` and `6008` are unclean shutdowns.
   - A `7001` shortly after an update restart means Windows signed in by itself.

   ```powershell
   Get-WinEvent -FilterHashtable @{ LogName = 'System'; Id = 41, 1074, 6008, 7001 } -MaxEvents 8 | Format-Table TimeCreated, Id, ProviderName -AutoSize
   ```

## 7. Troubleshooting

| Symptom | Likely cause | Fix |
|---|---|---|
| Public URL shows "eSchooling is offline right now" (503) | The Worker cannot reach the stack: `cloudflared` stopped, nobody signed in, Docker Desktop down, PC asleep or offline, or UI or BFF down. Header `X-Edge-Offline-Reason` names the error; `destination_not_found` means no connector | Sign in; `docker ps`; `docker start eschooling-live-cloudflared-1`, then `docker logs --tail 50 eschooling-live-cloudflared-1`. A DNS error in the reason means `cloudflared` cannot resolve `bff` or `plataforma` on the `edge` network (edge/README.md) |
| Access says "That account does not have access" | No policy allows that identity: address under "Email domain", a typo, policy not selected in the Worker's Access tab, or a different sign-in address | Fix the policy (§5); they sign out at `https://eschooling.eschooling-edge.workers.dev/cdn-cgi/access/logout` and retry |
| No PIN email arrives | Access only emails PINs to allowed addresses; or spam | Add the address under "Emails"; check spam |
| The app opens without an Access login | Scope "Previews only", or Access off | Kill switch (§4), then scope **All traffic** |
| An upload dies after about 30 s with no clear error | The Free plan cuts request bodies over 100 MB without a response. Documents over 60 MB get a clear refusal from the BFF first, so this hits recordings (BFF limit 500 MB) and several files sent together | Keep each file under 95 MB (split or compress), one per upload. From stage 2B the UI refuses larger files first |
| A script gets `error code: 1010` | Cloudflare rejects the default `Python-urllib` User-Agent | Send a `User-Agent` header. Scripts must pass Access too, so check locally instead |
| From Spain, on a weekend, the public URL does not load at all, or `ollama pull` times out on `172.64.x.x` | Spanish ISPs (Movistar, Vodafone, Orange/MasOrange, DIGI) block shared Cloudflare IPs during live LaLiga matches, under a court order. On 13 September 2026 Vodafone blocked the IPs behind `*.workers.dev` (`188.114.96.5`, `188.114.97.5`) and the Cloudflare R2 storage Ollama downloads from (`172.64.66.1`, `172.64.190.1`). The tunnel (`*.argotunnel.com`) and the Access login stayed reachable | Check https://hayahora.futbol/ (live lists per ISP). Wait until the match ends, or use a network that is not blocked. The evaluator connects from outside Spain and is not affected. For users in Spain at weekends, the fallback is a second entrance outside Cloudflare (Tailscale Funnel, ADR 032) |
| Adding a page, document or transcript fails after 5 minutes with a 500, "did not complete within 300 seconds" | No command worker is running. The legacy API submits a `process_source` command and waits for a worker to run it (ADR 035). Also after a rollback to a commit from before the worker, which has none | `docker ps`: `eschooling-live-worker-1` (DEV: `eschooling-worker-1`) must be `Up (healthy)`. `docker logs --tail 50 eschooling-live-worker-1`; `docker start eschooling-live-worker-1`, or deploy. In DEV, from the main checkout: `docker compose -f docker-compose.eschooling.yml up -d worker`. Then add the material again |
| Ollama unreachable from containers | Ollama not running, or `ESCHOOLING_OLLAMA_URL` says `localhost`, which inside a container is the container | On the host, run `Invoke-RestMethod http://127.0.0.1:11434/api/version` and start the task if needed. In `bff`, `printenv ESCHOOLING_OLLAMA_URL` must print `http://host.docker.internal:11434` |
| Generation suddenly slow | Another model loaded and kept 24 h (`OLLAMA_KEEP_ALIVE`), or the VM holding RAM | `ollama ps`; `ollama stop <other model>`; §3.5 |
| Ollama app errors after an update | The installer started it beside the task's server | Quit the app, remove its `shell:startup` shortcut, restart the task |
| Containers missing after a restart | Docker Desktop not starting at sign-in, nobody signed in, or containers stopped or removed earlier | §3.3; LIVE comes back with a deploy |
| A new `.env` variable is ignored | No final newline on the previous line, or containers not recreated. On LIVE also: the variable is not listed in `docker-compose.live.yml`, which passes each service only the variables it names | §4, "Changing `.env`"; `docker exec eschooling-live-bff-1 printenv <NAME>`. A LIVE change takes a deploy, which recreates the containers |
| Deploy stops at preflight | What it names: a missing or empty variable, a shared secret, a dirty LIVE worktree, the wrong `gh` account, or storage shared with DEV | Fix that one thing and run `-DryRun` again. Nothing was changed |
| Preflight: "LIVE has a database … but eschooling-live-bff-1 is not running" | LIVE was stopped (the §3.7 undo, a crash) and holds data no pre-deploy backup could copy | Start it (`docker start eschooling-live-surrealdb-1 eschooling-live-api-1 eschooling-live-bff-1`) and deploy again. Only if it cannot start, deploy with `-SkipBackup`, relying on the newest automatic backup |
| Deploy stops at "Health", "Schema" or "Smoke" | A service did not become healthy, a migration failed, or the `edge` network does not see the stack as it should. The tunnel stays stopped, so visitors see the offline page | `docker logs --tail 80 eschooling-live-<service>-1`; roll back with the command the script printed, which carries `-OpenTunnel` when the deploy had closed a running tunnel (§4, "Rollback") |
| Deploy stops at "Tunnel": the new version is "deployed and verified" | Every check passed, but `cloudflared` did not connect within 3 minutes: Cloudflare unreachable from this network, for instance during a LaLiga block (the "From Spain" row above) | **Do not roll back**: the database is migrated for the new version. `docker logs --tail 50 eschooling-live-cloudflared-1`; once Cloudflare is reachable, `docker start eschooling-live-cloudflared-1` |
| DEV and LIVE on the same data folder (**must never happen**) | A DEV compose command run from a worktree, or a LIVE container started by hand with DEV's folders. Two SurrealDB processes on one folder corrupt it, possibly silently | Stop LIVE (`docker stop eschooling-live-cloudflared-1 eschooling-live-plataforma-1 eschooling-live-bff-1 eschooling-live-worker-1 eschooling-live-api-1 eschooling-live-surrealdb-1`), compare mounts (below), and restore the last verified backup if in doubt |

Each stack's database and backups must come from different places: DEV's are folders of the main checkout, LIVE's `/mydata` is the volume `eschooling-live_live-surreal`, and its `/backups` is `<home>\Documents\eschooling-live\backups`. The deploy script checks this before every deploy; to look by hand:

```powershell
docker inspect --format '{{.Name}}  {{range .Mounts}}{{if .Name}}{{.Name}}{{else}}{{.Source}}{{end}} : {{.Destination}}  {{end}}' eschooling-surrealdb-1 eschooling-live-surrealdb-1 eschooling-bff-1 eschooling-live-bff-1
```

## 8. Things on this PC that are not eSchooling's

| What | Seen on 13 September | What it means for eSchooling |
|---|---|---|
| Cloudflare quick tunnel | `cloudflared tunnel --url http://127.0.0.1:4173`, started 11 September; `node` listens on `0.0.0.0:4173`, allowed on Public networks | Another project, on a random `trycloudflare.com` URL without Access. Leave it alone and don't copy the pattern; the kill switch does not match it |
| `qwen3-coder:30b` in Ollama | 18 GB, removed on 13 September 2026 at the owner's request after one speed test | Nothing any more. Any model outside eSchooling's set that gets loaded stays for 24 h (`OLLAMA_KEEP_ALIVE=24h`) and squeezes eSchooling's models in 8 GB of VRAM: `ollama stop <model>` after use |
| `metabase` container | Port 3000 on all interfaces, `restart: no`, 1.3 GB RAM | Another project, reachable from Public networks through Docker's firewall rule; gone after a restart |
| `platform-gate-gate-1` container | Exited two weeks ago | Another project |
