# eSchooling edge

The public entrance to the platform when it is hosted on our own PC: a Cloudflare Worker on `*.workers.dev` that reaches the Docker stack through a Cloudflare Tunnel, with Cloudflare Access in front. No domain, no open ports on the router.

Why this shape, and what it was measured to do, is in [ADR 032](../e-schooling/decisions/032-remote-access-through-a-cloudflare-worker.md). The stack behind it is [ADR 035](../e-schooling/decisions/035-the-live-stack.md).

```
visitor ──https──▶ <worker>.<subdomain>.workers.dev
                   └─ Cloudflare Access (email one-time PIN, allowed emails only)
                      └─ Worker (src/index.js): /api/*, /learn/* → BFF · everything else → WEB
                         └─ Workers VPC services ──▶ Cloudflare Tunnel ──▶ cloudflared on the PC
```

## Layout

| Path | What it is |
|---|---|
| `src/index.js` | The router: one origin for the product UI and the BFF, forwarding headers, security headers, and an offline page when the PC is unreachable |
| `wrangler.jsonc` | Worker configuration, kept as a template: the VPC service ids are placeholders. The LIVE Worker uses a filled-in copy, `wrangler.live.jsonc` (gitignored) |
| `spike/probe_server.py` | A throwaway HTTP server that stands in for the stack and stores nothing |
| `spike/check_edge.py` | Measures the edge end to end: routing, headers, cookies, uploads, Range, slow responses, streaming, offline page |

## Working with it

Everything runs from this folder, with the pinned `wrangler` from `package.json`:

```powershell
npm ci
npx wrangler login --device --scopes account:read user:read workers:write workers_scripts:write workers_routes:write workers_tail:read connectivity:admin
npx wrangler whoami
```

The login asks only for the scopes the edge needs. Access itself is configured in the dashboard, because Wrangler's OAuth scopes do not cover it.

To re-run the measurements against a Worker whose Access is temporarily off, with the probes behind the tunnel:

```powershell
python spike/probe_server.py --role web --port 18001
python spike/probe_server.py --role api --port 18056
npx wrangler tunnel run <tunnel-id>
python spike/check_edge.py https://<worker>.<subdomain>.workers.dev
```

## Security headers

`src/index.js` adds these to every response, the offline page included:

| Header | Value |
|---|---|
| `Strict-Transport-Security` | `max-age=31536000; includeSubDomains` |
| `X-Content-Type-Options` | `nosniff` |
| `Referrer-Policy` | `strict-origin-when-cross-origin` |
| `X-Frame-Options` | `DENY` |
| `Content-Security-Policy` | `frame-ancestors 'none'` |
| `Permissions-Policy` | `camera=(), microphone=(), geolocation=(), payment=(), usb=()` |

- **The CSP only forbids framing, on purpose.** Next.js inlines bootstrap scripts that change with every build, so a script policy needs per-request nonces made inside Next.js; written at the edge it would either break the product or allow `'unsafe-inline'` and protect nothing. The child's pages use an inline `<style>`, and the UI opens documents as `blob:` URLs, which inherit the policy of the page that made them. The policy is appended rather than set, so one the stack sends later still applies.
- **The microphone is off** because nothing in plataforma or the BFF records audio. A feature that does must allow it here first. Clipboard, autoplay and fullscreen are not restricted: the UI copies child links and plays audio.
- **WebSocket upgrades (101)** pass through untouched; the product uses none today.

## The LIVE Worker

The Worker `eschooling` in front of the LIVE stack. The owner runs these from `edge/` in the LIVE worktree (`<home>\Documents\GitHub\e-schooling-live\edge`), after `scripts/new-live-env.ps1` and before the first `scripts/deploy-live.ps1`. The whole sequence, with the stack side, is in [the hosting runbook, §3.7](../e-schooling/22-hosting-on-this-pc.md#37-the-live-stack-first-time).

**The order is the protection.** The Worker and Access are finished before the stack's `cloudflared` ever connects, so until then the Worker can only answer with its offline page, and the app is never public.

1. **Create the tunnel.** Tunnels created by Wrangler are remotely managed, which is what Workers VPC needs. It prints the tunnel id.

   ```powershell
   npx wrangler tunnel create eschooling-live
   ```

2. **Create the two VPC services.** `bff` and `plataforma` are the compose service names. cloudflared resolves them through Docker's DNS on the stack's `edge` network, the only network it shares with them. Each command prints a service id.

   ```powershell
   npx wrangler vpc service create eschooling-live-bff --type http --tunnel-id <tunnel-id> --hostname bff --http-port 5056
   npx wrangler vpc service create eschooling-live-web --type http --tunnel-id <tunnel-id> --hostname plataforma --http-port 3001
   ```

   If Cloudflare refuses a single-label hostname, use `bff.eschooling-live.internal` and `plataforma.eschooling-live.internal`: the same containers, under aliases that `docker-compose.live.yml` defines.

   **Never any other hostname or address.** A VPC service can point at anything the connector reaches, and on Docker Desktop that includes this PC: DEV's ports and Ollama, even when they listen on 127.0.0.1. Inside `cloudflared`, `docker-compose.live.yml` points `host.docker.internal` and `gateway.docker.internal` at 192.0.2.1, an address that goes nowhere, but the gateway's own IP address stays reachable. So the real control is the Cloudflare account that can create VPC services: keep two-factor authentication on it.

3. **Fill in the LIVE configuration.** Copy the template and replace the two placeholders with the ids from step 2: `BFF` gets the bff service, `WEB` the plataforma one.

   ```powershell
   Copy-Item wrangler.jsonc wrangler.live.jsonc
   notepad wrangler.live.jsonc
   ```

   Leave the `observability` block as the template has it. Invocation logs stay off because they store every request's URL, and a child's link (`/learn/<token>`) and a password-reset link (`/reset?t=<token>`) are URLs. `npx wrangler tail` still shows requests live, to whoever runs it, and stores nothing.

4. **Deploy the Worker.** No connector runs yet, so every path answers with the offline page.

   ```powershell
   npx wrangler deploy --config wrangler.live.jsonc
   ```

5. **Turn on Access** for the Worker's `workers.dev` hostname (Workers & Pages → `eschooling` → Settings → Domains & Routes): scope **All traffic**, and attach the existing policy that uses the **Emails** selector. Then expect `302` to the team login, never `503` or `200`:

   ```powershell
   curl.exe -s -o NUL -w "%{http_code} %{redirect_url}`n" https://eschooling.eschooling-edge.workers.dev/
   ```

6. **Give the Worker the edge secret**, the value of `ESCHOOLING_EDGE_SECRET` in the LIVE env file. It goes straight from the file into Wrangler, which reads it from the pipe instead of prompting. Nothing shows it, and the command line holds only where to read it, not the value, so the shell history does not either. Wrangler trims the newline PowerShell adds at the end.

   ```powershell
   (Get-Content <home>\Documents\eschooling-live\.env.live | Where-Object { $_ -like 'ESCHOOLING_EDGE_SECRET=*' }).Split('=', 2)[1] | npx wrangler secret put EDGE_SHARED_SECRET --config wrangler.live.jsonc
   ```

   The Worker sends it to the BFF only, never to the UI server.

7. **Copy the tunnel's token into the LIVE env file.** In Zero Trust → Networks → Connectors → Cloudflare Tunnels (Networks → Tunnels in older dashboards), open `eschooling-live`, choose to install a connector with Docker, and copy the long value after `--token`. Paste it after `CLOUDFLARE_TUNNEL_TOKEN=` in Notepad; never type it into PowerShell. Add **no public hostname** to this tunnel: the Worker is its only entrance.

The next `scripts/deploy-live.ps1` creates and starts `cloudflared` once its checks pass, and the public URL serves the app after the Access PIN.

**To verify during integration** (none of this has run against the LIVE stack yet):
- cloudflared resolves `bff` and `plataforma` inside the `edge` network. If it does not, the offline page answers and `X-Edge-Offline-Reason` names the error;
- inside `cloudflared`, `host.docker.internal` resolves to 192.0.2.1: `docker cp eschooling-live-cloudflared-1:/etc/hosts -` must show both overrides, and no other line for those names;
- Access, with scope All traffic and the Emails policy, answers `302` on every path;
- the Worker and the BFF hold the same edge secret. With different values the BFF answers 403 to everything but `/health`;
- the security headers above arrive on a page, an `/api/` response and the offline page;
- a request to `/learn/<token>` leaves no invocation log in Workers Logs.

## Things that bite

- **Access scope must be "All traffic".** "Previews only" leaves the production URL public.
- **The policy needs the "Emails" selector.** Putting an address into "Email domain" builds the rule `@you@domain`, which nobody satisfies. The Worker's quick dialog only offers "Cloudflare account" and "Email domain", so create or fix the policy in Zero Trust → Access controls → Policies, then pick it in the Worker's Access tab.
- **Visitors without a Cloudflare account need One-time PIN** enabled in Zero Trust → Integrations → Identity providers.
- **Scripts need a User-Agent.** Cloudflare answers the default `Python-urllib` signature with error 1010 before the Worker runs.
- **Uploads above 100 MB are cut** by the Free plan without a clean 413: the connection just closes. The product has to refuse larger files before sending them.
- **Kill switch:** stopping the tunnel connector turns the site into the offline page immediately, whatever Access is doing. For LIVE that is `docker stop eschooling-live-cloudflared-1`, and deploys leave a stopped connector stopped.
- **The tunnel token is a key to the traffic.** Anyone holding it can run a connector that Cloudflare sends LIVE's requests to, so it lives only in `.env.live` and in the `cloudflared` container.
