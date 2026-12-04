/**
 * eSchooling edge router.
 *
 * One public origin on workers.dev in front of two services on the PC that hosts
 * the stack, reached through a Cloudflare Tunnel via Workers VPC bindings:
 *
 *   /api/*, /learn/*  -> BFF   (e-schooling/server, port 5056 in the stack)
 *   everything else   -> WEB   (plataforma, the Next.js product UI)
 *
 * Keeping both behind the same origin is what lets the session cookie stay
 * host-only and first-party, and lets site-relative document links work.
 * Cloudflare Access sits in front of this Worker; see ADR 032.
 *
 * Every response leaves with the security headers below, the offline page
 * included, so the stack does not have to remember them in two services.
 */

const BFF_PREFIXES = ["/api/", "/learn/"];

// Headers only this Worker may set. Whatever a client sends under these names is
// dropped first, so the stack can trust them when they arrive.
const CLIENT_IP_HEADER = "X-Eschooling-Client-IP";
const EDGE_SECRET_HEADER = "X-Eschooling-Edge-Secret";

// Set on every response, replacing whatever the stack sent under these names:
// the edge is the one place that knows the product is served over HTTPS from a
// single public origin.
//
// Permissions-Policy switches off the powerful features the product does not
// use. The microphone is off too: nothing in plataforma or the BFF records audio
// today (no getUserMedia or MediaRecorder); the day something does, it has to be
// allowed here. Clipboard, autoplay and fullscreen stay untouched, because the
// UI copies child links and plays audio.
const SECURITY_HEADERS = {
  "Strict-Transport-Security": "max-age=31536000; includeSubDomains",
  "X-Content-Type-Options": "nosniff",
  "Referrer-Policy": "strict-origin-when-cross-origin",
  "X-Frame-Options": "DENY",
  "Permissions-Policy": "camera=(), microphone=(), geolocation=(), payment=(), usb=()",
};

// The Content-Security-Policy says one thing: no site may frame these pages, which
// is what X-Frame-Options says, for current browsers. Nothing more, on purpose:
//   - Next.js inlines bootstrap scripts that change with every build, so a script
//     policy needs per-request nonces generated inside Next.js; written here it
//     would either break the product or allow 'unsafe-inline' and protect nothing;
//   - the child's pages use an inline <style>, so a style policy breaks them;
//   - the UI opens documents as blob: URLs, which inherit the policy of the page
//     that made them, where object-src or default-src could stop a browser's
//     built-in PDF viewer.
// It is appended, not set: if the stack ever sends its own policy, the browser
// enforces both, and this one can only add restrictions.
const CONTENT_SECURITY_POLICY = "frame-ancestors 'none'";

function routesToBff(pathname) {
  return pathname === "/api" || pathname === "/learn" || BFF_PREFIXES.some((prefix) => pathname.startsWith(prefix));
}

function withSecurityHeaders(response) {
  // A 101 hands the connection over to a WebSocket: it cannot be rebuilt, and
  // none of these headers mean anything on it.
  if (response.status === 101 || response.webSocket) {
    return response;
  }
  // Responses from a fetch have immutable headers; a copy does not. The body is
  // passed through as a stream, so uploads, downloads and streaming are untouched.
  const secured = new Response(response.body, response);
  for (const [name, value] of Object.entries(SECURITY_HEADERS)) {
    secured.headers.set(name, value);
  }
  secured.headers.append("Content-Security-Policy", CONTENT_SECURITY_POLICY);
  return secured;
}

function offlinePage(reason) {
  const html = `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>eSchooling is offline</title>
<style>
  body { font-family: system-ui, sans-serif; background: #f7f5f0; color: #1f2328; display: grid; place-items: center; min-height: 100vh; margin: 0; }
  main { max-width: 32rem; padding: 2rem; text-align: center; }
  h1 { font-size: 1.5rem; margin-bottom: .5rem; }
  p { line-height: 1.5; color: #4b5057; }
</style>
</head>
<body>
<main>
  <h1>eSchooling is offline right now</h1>
  <p>The computer that hosts this platform is not reachable at the moment. Please try again in a few minutes.</p>
</main>
</body>
</html>`;
  const response = new Response(html, {
    status: 503,
    headers: {
      "Content-Type": "text/html; charset=utf-8",
      "Retry-After": "120",
      "Cache-Control": "no-store",
      "X-Edge-Offline-Reason": reason,
    },
  });
  return withSecurityHeaders(response);
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    const toBff = routesToBff(url.pathname);
    const upstream = toBff ? env.BFF : env.WEB;

    const headers = new Headers(request.headers);
    headers.delete(CLIENT_IP_HEADER);
    headers.delete(EDGE_SECRET_HEADER);
    headers.set("X-Forwarded-Host", url.host);
    headers.set("X-Forwarded-Proto", "https");
    const clientIp = request.headers.get("CF-Connecting-IP");
    if (clientIp) {
      headers.set(CLIENT_IP_HEADER, clientIp);
    }
    // Only the BFF checks the secret, so only the BFF receives it: the UI server
    // has no use for it, and a secret sent where it is not needed is one more
    // place it can end up in a log.
    if (toBff && env.EDGE_SHARED_SECRET) {
      headers.set(EDGE_SECRET_HEADER, env.EDGE_SHARED_SECRET);
    }

    // The VPC service decides where the request goes; the host in this URL only
    // fills the upstream Host header. It is the public host, so anything the
    // stack builds from Host (redirects, absolute links) points back here.
    const target = new URL(url.pathname + url.search, `http://${url.host}`);
    const forwarded = new Request(target, {
      method: request.method,
      headers,
      body: request.body,
      redirect: "manual",
    });

    let response;
    try {
      response = await upstream.fetch(forwarded);
    } catch (error) {
      return offlinePage(String(error && error.message ? error.message : error).slice(0, 200));
    }
    return withSecurityHeaders(response);
  },
};
