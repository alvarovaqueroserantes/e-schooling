# 032 — Remote access through a Cloudflare Worker, without buying a domain

**Date:** 2026-09-13 · **Status:** accepted · **Stage:** 2A of the hosting, English and models plan

## Context

The platform is going to be hosted on the owner's own Windows PC, in Docker, and used by a remote evaluator who is not on our network. Three constraints shaped the choice:

1. **No domain is going to be bought.** A named Cloudflare Tunnel normally publishes a hostname in a zone the account owns, so the usual recipe was out.
2. **Nothing may be opened on the router.** The PC sits behind a home connection, and exposing its ports would put a laptop directly on the internet.
3. **It has to be protected before the application is.** The BFF still lets anyone register, and the UI still has `localhost` compiled in. Whatever sits in front must keep strangers out on its own.

The candidates:
- a Cloudflare Quick Tunnel: random URL that changes on every restart, 200 concurrent requests, no SLA, documented for testing only;
- Tailscale Funnel: stable `*.ts.net` URL, but beta, no access layer in front, and not Cloudflare;
- Cloudflare WARP private access: the evaluator installs a client;
- Vercel for the UI with the backend tunnelled: cross-site cookies, CSRF exposure, broken site-relative document links, and the backend still on this PC anyway;
- a Worker on the free `*.workers.dev` subdomain reaching the tunnel through **Workers VPC**.

## Decision

The public entrance is a Cloudflare Worker on `*.workers.dev`. It reaches the stack through Workers VPC service bindings to a remotely managed Cloudflare Tunnel, and Cloudflare Access sits in front with an email one-time PIN.

- **One origin.** The Worker routes `/api/*` and `/learn/*` to the BFF and everything else to the product UI. The session cookie stays host-only and first-party, and site-relative links to documents keep working. `workers.dev` is on the public suffix list, so a cookie must never be set for the parent domain; host-only is the only kind this can use.
- **Access protects the whole Worker:**
  - scope **All traffic**;
  - a policy with the **Emails** selector listing each allowed address;
  - **One-time PIN** as a login method, so the evaluator needs no Cloudflare account;
  - the owner is always on the list, ideally with a second address, so a broken policy cannot lock him out.
- **The Worker owns the forwarding headers.** It drops any client-sent `X-Eschooling-Client-IP` and `X-Eschooling-Edge-Secret`, then sets the client IP from `CF-Connecting-IP` and, when configured, a shared secret the stack can check. It also sets `X-Forwarded-Host` and `X-Forwarded-Proto`, and uses the public host as the upstream `Host`.
- **When the PC is unreachable** the Worker answers 503 with an English offline page instead of a Cloudflare error.

The code is in [`edge/`](../../edge/README.md).

## What the spike measured

A throwaway Worker (`eschooling-spike`) routed to two probe servers on this PC, which stored nothing, through a tunnel connected to Cloudflare's Madrid locations over QUIC. All resources were deleted afterwards.

| Check | Result |
|---|---|
| Routing: `/`, `/sign-in` → web; `/api/health`, `/learn/<token>` → BFF | 4/4 routed correctly |
| Forwarding headers | `X-Forwarded-Host`, `X-Forwarded-Proto: https` and the real client IP arrive |
| Session cookie `HttpOnly; Secure; SameSite=Lax` | Set through the edge and sent back on the next request |
| Upload 90 MB (streamed) | 200, byte-exact SHA-256, 8.9 s |
| Upload 110 MB | Refused, but by closing the connection after ~30 s, not with a clean 413 |
| `Range` request on a 20 MB file | 206 with the right `Content-Range` and bytes; full download 2.6 s |
| Responses after 30 s, 95 s and 130 s | All 200: no 100-second cut-off on this path |
| Chunked streaming | First line after 0.2 s, ten ticks in 10.2 s |
| Tunnel connector stopped | 503 offline page immediately (`destination_not_found`) |
| Access, no identity | 302 to the team login for every path |
| Access, allowed email with one-time PIN | Reached the probe |

## Consequences

- **Uploads must stop at 95 MB before they are sent.** The Free plan cuts larger bodies without a response the UI could explain, so the product checks the size first and uploads one file per request (stage 2B).
- **Synchronous requests have room.** 130 seconds went through, so a grounded answer from a slower local model does not need to become a queued task just to survive the edge. If one ever runs past what was measured, it moves to the task queue.
- **The child link is behind Access too.** Access protects the Worker as a whole, with no per-path bypass, so whoever opens `/learn/<token>` also passes the email check. That is right for a demo evaluator. Real children on other devices would need a second Worker without Access, protected only by the token.
- **Scripted clients must send a User-Agent.** Cloudflare rejects the default `Python-urllib` signature with error 1010. Browsers are unaffected.
- **Cloudflare terminates TLS**, so it sees the traffic. Until the legal work in the roadmap is done, only demo data goes through this path.
- **For the LIVE stack, `cloudflared` runs as a container** on a network that reaches only the UI and the BFF. That needs the tunnel token in `.env`, and the owner pastes it himself. `wrangler tunnel run` fetches the token from the owner's login session, which suited the spike but not an always-on service.
- **Workers VPC is in beta and free during the beta.** If it changes terms or breaks, the fallback is Tailscale Funnel.
- **In Spain, the entrance can disappear during football matches.** Spanish ISPs block shared Cloudflare IPs while LaLiga matches are live, mostly at weekends, under a court order obtained by LaLiga.
  - Measured on Saturday 13 September 2026 from this PC on Vodafone: `eschooling.eschooling-edge.workers.dev` resolved to `188.114.96.5` and `188.114.97.5`, both on the blocked list published by https://hayahora.futbol/ and unreachable on port 443.
  - The same afternoon Ollama's model downloads failed for hours on blocked Cloudflare R2 addresses.
  - The tunnel's own endpoints (`*.argotunnel.com`) and the Access login domain stayed reachable. So the stack keeps running, but visitors on those ISPs cannot reach it.
  - A custom domain on Cloudflare would not help: it uses the same shared addresses.
  - The owner confirmed the evaluator connects from outside Spain, so Cloudflare stays the only entrance. If users in Spain ever need weekend access, the fallback is a second entrance outside Cloudflare, such as Tailscale Funnel, behind the hardened app login.
- **Two setup traps cost time and are written down in `edge/README.md`:**
  - an address typed into "Email domain" builds a rule nobody can satisfy;
  - "Previews only" leaves production public.

  During the spike, fixing the first briefly left the Worker unprotected, while only the probes were behind it. The tunnel was stopped until Access was back: stopping the connector is the kill switch.
- **Names in the account.** The Workers subdomain `eschooling-edge` was registered automatically by the first deploy. The Zero Trust team is `floral-flower-13d8`, generated by Cloudflare. Both can be renamed later.
