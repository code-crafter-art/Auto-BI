import type { NextConfig } from "next";

const nextConfig: NextConfig = {
  // 开发模式跨域保护配置
  allowedDevOrigins: [
    "49.233.201.80",
    "analyst.codelight.cc.cd",
  ],
  experimental: {
    // 文件上传会通过 Next.js proxy 转发到 FastAPI；默认 10MB 会导致大文件上传慢/截断。
    proxyClientMaxBodySize: '200mb',
    // 长分析请求（LLM + SQL 执行）可能需要 2-3 分钟
    proxyTimeout: 300_000,
  },
  async rewrites() {
    return [
      {
        source: '/api/:path*',
        destination: 'http://127.0.0.1:8000/api/:path*'
      },
      {
        source: '/health',
        destination: 'http://127.0.0.1:8000/health'
      },
      {
        source: '/static/:path*',
        destination: 'http://127.0.0.1:8000/static/:path*'
      }
    ]
  }
};

export default nextConfig;
