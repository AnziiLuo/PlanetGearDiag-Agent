/**
 * 极简 fetch wrapper - 统一 JSON / form-data 处理 + 错误信息。
 *
 * 不引第三方 (axios / ky) 是 plan §3.1 决定的; fetch 在 list endpoints 这种简单场景够用。
 * SSE 走 EventSource (api/sse.ts), 不走这里。
 */

export class ApiError extends Error {
  constructor(
    public status: number,
    public detail: string,
    public url: string,
  ) {
    super(`[${status}] ${detail} (${url})`);
  }
}

async function parseError(res: Response, url: string): Promise<never> {
  let detail = res.statusText;
  try {
    const body = await res.json();
    if (body && typeof body === "object" && "detail" in body) {
      detail = String((body as { detail: unknown }).detail);
    }
  } catch {
    // 后端非 JSON 错误体(例如 nginx 502 的 html), 退回 statusText
  }
  throw new ApiError(res.status, detail, url);
}

export async function apiGet<T>(url: string): Promise<T> {
  const res = await fetch(url, {
    method: "GET",
    headers: { Accept: "application/json" },
  });
  if (!res.ok) return parseError(res, url);
  return (await res.json()) as T;
}

export async function apiPostJson<T>(url: string, body: unknown): Promise<T> {
  const res = await fetch(url, {
    method: "POST",
    headers: { "Content-Type": "application/json", Accept: "application/json" },
    body: JSON.stringify(body),
  });
  if (!res.ok) return parseError(res, url);
  return (await res.json()) as T;
}

export async function apiPostForm<T>(url: string, form: FormData): Promise<T> {
  // 不要手动设 Content-Type, 浏览器会自动加 multipart boundary
  const res = await fetch(url, {
    method: "POST",
    body: form,
    headers: { Accept: "application/json" },
  });
  if (!res.ok) return parseError(res, url);
  return (await res.json()) as T;
}
