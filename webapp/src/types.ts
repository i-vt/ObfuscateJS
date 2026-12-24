export type StageName =
  | "rename" | "flatten" | "numbers" | "stringarray" | "proxy" | "opaque"
  | "base64" | "chunks" | "varsplit" | "strings" | "comments"
  | "declarations" | "deadcode";

export type Engine = "browser" | "server";

export interface Params {
  stages: StageName[];
  seed: string;          // "" = random
  declarations: number;
  caves: number;
  stringRatio: number;   // 0..1
  commentProbability: number; // 0..1
}

export interface LintFinding {
  level: "warn" | "info";
  message: string;
}

export interface StageStat {
  stage: string;
  before: number;
  after: number;
  entropy: number;
}

export interface PipelineResult {
  output: string;
  stats: StageStat[];
}

export interface SandboxResult {
  logs: string[];
  error?: string;
}

/** The verified browser pipeline exposed by webui/pipeline.js (global). */
export interface ObfuscateJSGlobal {
  STAGES: StageName[];
  FALLBACK_SNIPPETS: string[];
  Rng: new (seed: number | null | undefined) => {
    random(): number;
    randint(min: number, max: number): number;
    choice<T>(arr: T[]): T;
    choices<T>(arr: T[], k: number): T[];
  };
  runPipeline(code: string, options: Record<string, unknown>): PipelineResult;
  renameIdentifiersJS(code: string, rng: unknown): string;
  flattenControlFlowJS(code: string, rng: unknown): string;
  obfuscateNumbersJS(code: string, rng: unknown): string;
  stringArrayJS(code: string, rng: unknown): string;
  aliasGlobalsJS(code: string, rng: unknown): string;
  wrapOpaqueJS(code: string, probability: number | null, rng: unknown): string;
  jsToBase64Wrapper(code: string): string;
  obfuscateEncodedJs(b64: string, rng: unknown): string;
  jsToBase64(code: string): string;
  splitChunkVariables(js: string, rng: unknown): string;
  escapeStrings(js: string, ratio: number, rng: unknown): string;
  addRandomComments(js: string, probability: number, rng: unknown): string;
  injectRandomDeclarations(js: string, count: number, rng: unknown): string;
  injectCodeCaves(js: string, numCaves: number, rng: unknown, corpus: string[] | null): string;
  shannonEntropy(str: string): number;
  lintJS(code: string): LintFinding[];
}

declare global {
  interface Window {
    ObfuscateJS: ObfuscateJSGlobal;
  }
}

export const SAMPLE = `// sample payload - paste your own
function fib(n) {
    return n <= 1 ? n : fib(n - 1) + fib(n - 2);
}
var secret = "sensitive-string-123";
console.log("fib(10) =", fib(10));
console.log("payload:", secret);
`;
