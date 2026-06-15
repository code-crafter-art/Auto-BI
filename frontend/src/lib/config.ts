export const DEFAULT_API_BASE_URL = "http://127.0.0.1:8000";
export const DEFAULT_OMNI_UPLOAD_API_PORT = "8000";

function normalizeBaseUrl(baseUrl: string) {
  return baseUrl.trim().replace(/\/$/, "");
}

function addBaseUrlCandidate(candidates: string[], baseUrl: string | undefined) {
  if (baseUrl === undefined) return;
  const normalized = normalizeBaseUrl(baseUrl);
  if (!candidates.includes(normalized)) candidates.push(normalized);
}

export function getApiBaseUrl() {
  const baseUrl = process.env.NEXT_PUBLIC_API_BASE_URL?.trim();
  if (baseUrl && baseUrl.length > 0) {
    return normalizeBaseUrl(baseUrl);
  }

  // 在浏览器环境中，因为配置了 next.config.ts 的 proxy (rewrites)，
  // 我们直接使用相对路径，将所有请求发到原本的域名:3000，由 Next.js 转发到 8000，
  // 以彻底解决各种云服务器 8000 端口未开放、CORS 的问题。
  if (typeof window !== "undefined") {
    return "";
  }

  return DEFAULT_API_BASE_URL;
}

export function getOmniUploadApiBaseUrlCandidates() {
  const candidates: string[] = [];

  const uploadBaseUrl = process.env.NEXT_PUBLIC_OMNI_UPLOAD_API_BASE_URL?.trim();
  const apiBaseUrl = process.env.NEXT_PUBLIC_API_BASE_URL?.trim();
  if (uploadBaseUrl) addBaseUrlCandidate(candidates, uploadBaseUrl);
  if (apiBaseUrl) addBaseUrlCandidate(candidates, apiBaseUrl);

  if (typeof window !== "undefined") {
    const { protocol, hostname } = window.location;
    if (protocol === "http:" && hostname) {
      addBaseUrlCandidate(candidates, `http://${hostname}:${DEFAULT_OMNI_UPLOAD_API_PORT}`);
      if (hostname === "localhost") {
        addBaseUrlCandidate(candidates, `http://127.0.0.1:${DEFAULT_OMNI_UPLOAD_API_PORT}`);
      } else if (hostname === "127.0.0.1") {
        addBaseUrlCandidate(candidates, `http://localhost:${DEFAULT_OMNI_UPLOAD_API_PORT}`);
      }
    }
  }

  // 最后兜底到 Next.js 同源 proxy，兼容 8000 端口未开放的服务器环境。
  addBaseUrlCandidate(candidates, "");
  return candidates;
}

export function generateId() {
  if (typeof crypto !== "undefined" && crypto.randomUUID) {
    return crypto.randomUUID();
  }
  return Math.random().toString(36).substring(2, 10) + Date.now().toString(36);
}
