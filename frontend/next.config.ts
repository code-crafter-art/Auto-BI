import type { NextConfig } from "next";

const extraDevOrigins = (process.env.ALLOWED_DEV_ORIGINS || "")
  .split(",")
  .map((item) => item.trim())
  .filter(Boolean);

const nextConfig: NextConfig = {
  ...(extraDevOrigins.length > 0 ? { allowedDevOrigins: extraDevOrigins } : {}),
  experimental: {
    // 文件上传会通过 Next.js proxy 转发到 FastAPI
    proxyClientMaxBodySize: "200mb",
    // 长分析请求（LLM + SQL / 沙箱执行）可能耗时较长
    proxyTimeout: 300_000,
  },
  async rewrites() {
    return [
      { source: "/api/:path*", destination: "http://127.0.0.1:8000/api/:path*" },
      { source: "/health", destination: "http://127.0.0.1:8000/health" },
      { source: "/static/:path*", destination: "http://127.0.0.1:8000/static/:path*" },
    ];
  },
};

export default nextConfig;
