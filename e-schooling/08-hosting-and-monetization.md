# 8. Hosting and monetization

## Where to host the platform

The fork runs as three Docker containers (Next.js frontend, FastAPI
API, SurrealDB) — any option that supports `docker-compose` with
persistent storage works. Three real routes, from least to most
control:

| Option | What it is | When it makes sense |
|---|---|---|
| **Railway** | Managed PaaS, built-in databases, deploy with git push | Starting fast, zero server maintenance, predictable pricing |
| **Fly.io** | Virtual machines per region, more control (persistent volumes, private networks) | If latency per region ever matters (several families in different countries) |
| **Own VPS (Hetzner) + Coolify** | Coolify is an open-source panel that turns any VPS into something similar to Railway — deploy with git push, automatic SSL, one-click databases | By far the cheapest option (10-20% of the cost of a managed PaaS at the same scale); in exchange, server maintenance is your own responsibility |

**Concrete recommendation to start**: Railway or a Hetzner VPS with
Coolify. There is also a Fly.io deployment configuration
published by the community specifically for Open Notebook (two
apps, around 5 USD/month) — it is worth reviewing as a reference
before writing your own.

**Point to watch**: SurrealDB needs real RAM and persistent
storage — it does not work well on purely "serverless" platforms
(without an always-on server). Any of the three options
above supports it; a Vercel/Netlify-type platform (designed for
static frontends) would not work for the database.

## Monetization: "auto-billing"

If the goal is for this to generate revenue later (document 1),
an automatic recurring billing system is needed — the user pays
a subscription and the system handles the charge, the retries if
a card fails, and (this is what saves the most headaches) each
country's taxes without anyone having to keep the tax accounts
by hand.

| Option | What it solves | Approximate cost |
|---|---|---|
| **Stripe** | The industry standard — maximum control, best documentation | ~2.9% + 0.30 USD per transaction; taxes have to be handled separately (Stripe Tax is an extra add-on) |
| **Polar.sh** | "Merchant of Record": it charges the subscription **and** takes care of declaring and paying each country's VAT/sales tax automatically. Open source, designed for developer products | ~4% + 0.40 USD per transaction, all included |
| **Paddle** | The same as Polar but aimed more at companies that are already large | ~5% + 0.50 USD, with volume discounts |

**Recommendation**: if this phase is ever reached, **Polar.sh** is the most
reasonable starting point — it avoids months of work on international tax
compliance, has a native SDK for Next.js (the same framework as
Open Notebook's frontend), and its open-source philosophy fits
the rest of the chosen stack.

## Recommended order

There is no need to decide this now. Monetization only matters from
Phase 6 of the roadmap (document 7) onward — when the decision is made to open the
product to other families. Trying to solve it earlier would be premature
work on something that can still change shape.
