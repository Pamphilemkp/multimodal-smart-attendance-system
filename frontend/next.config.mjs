const backend = process.env.API_PROXY_TARGET || "http://127.0.0.1:8000";

/** @type {import('next').NextConfig} */
const nextConfig = {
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
