export const API_BASE = (import.meta.env.VITE_API_BASE_URL || '').replace(/\/+$/, '');

export function mediaUrl(path) {
  if (!path) return path;
  if (/^https?:\/\//i.test(path)) return path;
  return `${API_BASE}${path.startsWith('/') ? path : `/${path}`}`;
}

export async function apiRequest(path, options = {}, token = null) {
  const headers = { ...(options.headers || {}) };
  if (token) {
    headers['Authorization'] = `Bearer ${token}`;
  }
  if (options.body && !(options.body instanceof FormData) && !headers['Content-Type']) {
    headers['Content-Type'] = 'application/json';
  }
  const res = await fetch(`${API_BASE}${path}`, { ...options, headers });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const msg = data.detail?.error || data.detail || data.error || `HTTP ${res.status}`;
    throw new Error(typeof msg === 'string' ? msg : JSON.stringify(msg));
  }
  return data;
}

export async function demoLogin(username, password, lang = 'en') {
  return apiRequest(`/api/v1/auth/login?lang=${encodeURIComponent(lang)}`, {
    method: 'POST',
    body: JSON.stringify({ username, password }),
  });
}

export async function registerAccount(payload, lang = 'en') {
  return apiRequest(`/api/v1/auth/register?lang=${encodeURIComponent(lang)}`, {
    method: 'POST',
    body: JSON.stringify(payload),
  });
}

export async function fetchAuthRoles(lang = 'en') {
  return apiRequest(`/api/v1/auth/roles?lang=${encodeURIComponent(lang)}`);
}
