import type {
  Engine, LintFinding, ObfuscateJSGlobal, Params, PipelineResult, SandboxResult, StageName,
} from "@/types";

export function O(): ObfuscateJSGlobal {
  const api = window.ObfuscateJS;
  if (!api) throw new Error("pipeline.js is not loaded");
  return api;
}

export function byteLength(s: string): number {
  return new TextEncoder().encode(s).length;
}

export function formatBytes(n: number): string {
  if (n >= 1e6) return (n / 1e6).toFixed(2) + " MB";
  if (n >= 1e3) return (n / 1e3).toFixed(1) + " KB";
  return n + " B";
}

export function parseSeed(raw: string): number | null {
  const trimmed = raw.trim();
  if (trimmed === "") return null;
  const n = parseInt(trimmed, 10);
  return Number.isNaN(n) ? null : n;
}

export function lint(code: string): LintFinding[] {
  try {
    return O().lintJS(code) ?? [];
  } catch {
    return [];
  }
}

/** Run the pipeline in the browser engine, invoking each stage so the UI can
 *  animate progress. Mirrors webui/app.js applyStage. */
export async function runBrowserPipeline(
  code: string,
  params: Params,
  corpus: string[],
  onStage: (stage: StageName, index: number) => void,
  shouldCancel?: () => boolean,
): Promise<PipelineResult> {
  const api = O();
  const stages = params.stages;
  const seed = parseSeed(params.seed);
  const rng = new api.Rng(seed);
  const stats: PipelineResult["stats"] = [];
  let js = code;
  for (let i = 0; i < stages.length; i++) {
    if (shouldCancel?.()) throw new DOMException("cancelled", "AbortError");
    const stage = stages[i];
    const before = js.length;
    onStage(stage, i);
    // give the UI a frame to paint the active state
    await new Promise((r) => setTimeout(r, 30));
    switch (stage) {
      case "rename": js = api.renameIdentifiersJS(js, rng); break;
      case "flatten": js = api.flattenControlFlowJS(js, rng); break;
      case "numbers": js = api.obfuscateNumbersJS(js, rng); break;
      case "stringarray": js = api.stringArrayJS(js, rng); break;
      case "proxy": js = api.aliasGlobalsJS(js, rng); break;
      case "opaque": js = api.wrapOpaqueJS(js, null, rng); break;
      case "base64": js = api.jsToBase64Wrapper(js); break;
      case "chunks": js = api.obfuscateEncodedJs(api.jsToBase64(js), rng); break;
      case "varsplit": js = api.splitChunkVariables(js, rng); break;
      case "strings": js = api.escapeStrings(js, params.stringRatio, rng); break;
      case "comments": js = api.addRandomComments(js, params.commentProbability, rng); break;
      case "declarations": js = api.injectRandomDeclarations(js, params.declarations, rng); break;
      case "deadcode": js = api.injectCodeCaves(js, params.caves, rng, corpus); break;
      default: throw new Error("unknown stage: " + stage);
    }
    stats.push({ stage, before, after: js.length, entropy: api.shannonEntropy(js) });
  }
  return { output: js, stats };
}

export interface ServerResponse {
  output?: string;
  stats?: { inputBytes: number; outputBytes: number };
  error?: string;
}

export async function runServerPipeline(
  code: string,
  params: Params,
  apiKey: string,
): Promise<string> {
  const headers: Record<string, string> = { "Content-Type": "application/json" };
  if (apiKey) headers["X-API-Key"] = apiKey;
  const resp = await fetch("./api/obfuscate", {
    method: "POST",
    headers,
    body: JSON.stringify({
      code,
      seed: parseSeed(params.seed),
      stages: params.stages,
      declarations: params.declarations,
      caves: params.caves,
      stringRatio: params.stringRatio,
      commentProbability: params.commentProbability,
    }),
  });
  const data = (await resp.json()) as ServerResponse;
  if (!resp.ok) throw new Error(data.error || "server returned " + resp.status);
  if (!data.output) throw new Error("server returned no output");
  return data.output;
}

/** Execute code in a sandboxed iframe and capture console.log lines. */
export function runInSandbox(code: string): Promise<SandboxResult> {
  return new Promise((resolve) => {
    const iframe = document.createElement("iframe");
    iframe.setAttribute("sandbox", "allow-scripts");
    iframe.style.display = "none";
    const token = Math.random().toString(36).slice(2);
    const timer = setTimeout(() => {
      finish({ logs: [], error: "timeout" });
    }, 8000);

    function finish(result: SandboxResult) {
      clearTimeout(timer);
      window.removeEventListener("message", onMsg);
      iframe.remove();
      resolve(result);
    }

    function onMsg(e: MessageEvent) {
      const data = e.data as { token?: string } & SandboxResult;
      if (!data || data.token !== token) return;
      finish({ logs: data.logs ?? [], error: data.error });
    }

    window.addEventListener("message", onMsg);
    iframe.srcdoc =
      "<script>(function(){var logs=[];console.log=function(){logs.push([].join.call(arguments,' '));};" +
      "try{new Function(" + JSON.stringify(code) + ")();" +
      "parent.postMessage({token:" + JSON.stringify(token) + ",logs:logs},'*');}" +
      "catch(err){parent.postMessage({token:" + JSON.stringify(token) +
      ",logs:logs,error:String(err)},'*');}})();<\/script>";
    document.body.appendChild(iframe);
  });
}

export async function fetchCorpusCount(): Promise<number | null> {
  try {
    const resp = await fetch("./api/corpus?n=1");
    if (!resp.ok) return null;
    const data = (await resp.json()) as { total?: number };
    return typeof data.total === "number" ? data.total : null;
  } catch {
    return null;
  }
}

export async function fetchCorpus(): Promise<string[]> {
  try {
    const resp = await fetch("./api/corpus?n=12");
    if (!resp.ok) return [];
    const data = (await resp.json()) as { snippets?: string[] };
    return Array.isArray(data.snippets) ? data.snippets : [];
  } catch {
    return [];
  }
}

export type { Engine, Params, PipelineResult, StageName };
