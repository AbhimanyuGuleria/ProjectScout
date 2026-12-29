import type { NextConfig } from "next";

/**
 * `BACKEND_URL` is server-side only. Next.js forwards same-origin `/api/v1/*`
 * requests to FastAPI so the browser never needs the backend origin.
 */
function resolveBackendUrl(raw: string | undefined): string {
  const candidate = raw?.trim() || "http://localhost:8000";

  let parsed: URL;
  try {
    parsed = new URL(candidate);
  } catch {
    throw new Error(
      "BACKEND_URL must be an absolute http(s) URL, for example http://localhost:8000",
    );
  }

  if (parsed.protocol !== "http:" && parsed.protocol !== "https:") {
    throw new Error("BACKEND_URL must use http or https");
  }
  if (parsed.username || parsed.password) {
    throw new Error("BACKEND_URL must not include credentials");
  }
  if ((parsed.pathname && parsed.pathname !== "/") || parsed.search || parsed.hash) {
    throw new Error("BACKEND_URL must be a base URL without a path, query, or hash");
  }

  return parsed.origin;
}

const backendUrl = resolveBackendUrl(process.env.BACKEND_URL);

const nextConfig: NextConfig = {
  cacheComponents: true,
  partialPrefetching: true,
  async rewrites() {
    return [
      {
        source: "/api/v1/:path*",
        destination: `${backendUrl}/api/v1/:path*`,
      },
    ];
  },
  turbopack: {
    rules: {
      "*.css": {
        loaders: ["@tailwindcss/turbopack"],
        as: "*.css",
      },
    },
  },
};

export default nextConfig;
