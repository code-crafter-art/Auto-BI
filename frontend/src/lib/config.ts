export const DEFAULT_API_BASE_URL = "http://127.0.0.1:8000";

export function getApiBaseUrl() {
  const baseUrl = process.env.NEXT_PUBLIC_API_BASE_URL?.trim();
  if (baseUrl && baseUrl.length > 0) {
    return baseUrl.replace(/\/$/, "");
  }
  
  // 在浏览器环境中，因为配置了 next.config.ts 的 proxy (rewrites)，
  // 我们直接使用相对路径，将所有请求发到原本的域名:3000，由 Next.js 转发到 8000，
  // 以彻底解决各种云服务器 8000 端口未开放、CORS 的问题。
  if (typeof window !== "undefined") {
    return "";
  }
  
  return DEFAULT_API_BASE_URL;
}

export function generateId() {
  if (typeof crypto !== "undefined" && crypto.randomUUID) {
    return crypto.randomUUID();
  }
  return Math.random().toString(36).substring(2, 10) + Date.now().toString(36);
}
