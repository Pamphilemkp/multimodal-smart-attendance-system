const backend = process.env.API_PROXY_TARGET || "http://127.0.0.1:8000";

/** @type {import('next').NextConfig} */
const nextConfig = {
  // The e2e run builds into its own folder so it never overwrites a normal build.
  distDir: process.env.NEXT_DIST_DIR || ".next",
  // Next 16 otherwise writes frontend/AGENTS.md on every dev start.
  agentRules: false,
  experimental: {
    agentUpgrade: false,
  },
  async rewrites() {
    return [
      {
        source: "/api/:path*",
        destination: `${backend}/api/:path*`,
      },
    ];
  },
};

export default nextConfig;
