/**
 * URL hash 工具 - 把 currentRunId 持久到 #run=AGR_xxx, 让刷新能恢复, 用户也能分享链接.
 *
 * 不用 ?query 是因为 hash 不发到后端, 而且 hash 变化不触发服务端重定向. 用 hashchange
 * 事件做"用户手动改地址栏" 的同步.
 */

const HASH_KEY = "run";

/** 从当前 URL hash 解析 run_id, 没有返回 null. */
export function readRunIdFromHash(): string | null {
  const raw = window.location.hash.replace(/^#/, "");
  if (!raw) return null;
  const params = new URLSearchParams(raw);
  const v = params.get(HASH_KEY);
  return v && v.trim() ? v.trim() : null;
}

/**
 * 把 run_id 写进 hash (不触发 hashchange / 不进 history 栈).
 * runId=null 时清空 hash.
 */
export function writeRunIdToHash(runId: string | null): void {
  const url = new URL(window.location.href);
  if (runId) {
    url.hash = `${HASH_KEY}=${encodeURIComponent(runId)}`;
  } else {
    url.hash = "";
  }
  // replaceState 不进 history, 也不触发 hashchange (避免 loop)
  window.history.replaceState({}, "", url.toString());
}

/** 订阅 hashchange (用户手动改地址栏). 返回 unsubscribe. */
export function onHashChange(handler: (runId: string | null) => void): () => void {
  const listener = () => handler(readRunIdFromHash());
  window.addEventListener("hashchange", listener);
  return () => window.removeEventListener("hashchange", listener);
}
