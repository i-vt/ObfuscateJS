import type { Params } from "@/types";

export interface ShareState extends Params {
  engine: "browser" | "server";
}

export function encodeState(state: ShareState): string {
  const json = JSON.stringify(state);
  const b64 = btoa(unescape(encodeURIComponent(json)))
    .replace(/\+/g, "-").replace(/\//g, "_").replace(/=+$/, "");
  return "#p=" + b64;
}

export function decodeState(hash: string): ShareState | null {
  const m = /[#&]p=([A-Za-z0-9_-]+)/.exec(hash || "");
  if (!m) return null;
  try {
    const b64 = m[1].replace(/-/g, "+").replace(/_/g, "/");
    return JSON.parse(decodeURIComponent(escape(atob(b64)))) as ShareState;
  } catch {
    return null;
  }
}

export function syncHash(state: ShareState): void {
  try {
    history.replaceState(null, "", encodeState(state));
  } catch {
    /* ignore */
  }
}
