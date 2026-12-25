export const API_BASE_URL = resolveApiBaseUrl(
  "http://127.0.0.1:8000"
);

export function resolveApiBaseUrl(apiBaseUrl: string): string {
  return apiBaseUrl.trim().replace(/\/+$/, "");
}
