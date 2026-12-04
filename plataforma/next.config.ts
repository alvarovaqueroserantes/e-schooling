import type { NextConfig } from "next";
import { PHASE_DEVELOPMENT_SERVER } from "next/constants";

/** The BFF as `next dev` reaches it on the laptop. */
const LOCAL_BFF = "http://localhost:5056";

export default function config(phase: string): NextConfig {
  const nextConfig: NextConfig = {
    // For the container: Next copies into `.next/standalone` only what it needs
    // to serve, instead of dragging the whole of `node_modules` along. Without
    // this the product image carries hundreds of megabytes of build
    // dependencies that nobody runs.
    //
    // Outside the container nothing changes: `next dev` ignores it.
    output: "standalone",
  };

  // One origin on the laptop too, when asked for: `ESCHOOLING_DEV_PROXY=1` with
  // `NEXT_PUBLIC_ESCHOOLING_API=same-origin` makes `next dev` forward `/api/*`
  // and `/learn/*` to the BFF, the way the Cloudflare Worker does in front of
  // the LIVE stack. Only for `next dev`: a production build never carries these
  // rewrites, whatever the environment says while it builds.
  if (phase === PHASE_DEVELOPMENT_SERVER && process.env.ESCHOOLING_DEV_PROXY === "1") {
    nextConfig.rewrites = async () => [
      { source: "/api/:path*", destination: `${LOCAL_BFF}/api/:path*` },
      { source: "/learn/:path*", destination: `${LOCAL_BFF}/learn/:path*` },
    ];
  }

  return nextConfig;
}
