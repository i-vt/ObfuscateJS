import { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { Rail } from "@/components/Rail";
import { Sidebar } from "@/components/Sidebar";
import { EditorPane } from "@/components/EditorPane";
import { StatusBar } from "@/components/StatusBar";
import { Icon } from "@/components/Icon";
import { ToastProvider, useToasts } from "@/hooks/useToasts";
import { useTheme } from "@/hooks/useTheme";
import {
  O, byteLength, fetchCorpus, fetchCorpusCount, lint,
  runBrowserPipeline, runInSandbox, runServerPipeline,
} from "@/lib/obfuscate";
import { decodeState, syncHash } from "@/lib/hash";
import { readFiles, downloadText } from "@/lib/files";
import type { Engine, LintFinding, Params, StageName } from "@/types";
import { SAMPLE } from "@/types";

const API_KEY_SESSION = "obfuscatejs:apikey";

type Verdict = { kind: "pass" | "fail" | "info" | "none"; text: string };

function Workbench() {
  const { theme, toggle } = useTheme();
  const { push } = useToasts();

  const allStages = useMemo(() => O().STAGES, []);
  const [params, setParams] = useState<Params>({
    stages: [...allStages],
    seed: "42",
    declarations: 500,
    caves: 100,
    stringRatio: 0.8,
    commentProbability: 0.15,
  });
  const [engine, setEngine] = useState<Engine>("browser");
  const [apiKey, setApiKeyState] = useState(() => {
    try { return sessionStorage.getItem(API_KEY_SESSION) || ""; } catch { return ""; }
  });
  const [input, setInput] = useState(SAMPLE);
  const [output, setOutput] = useState("");
  const [findings, setFindings] = useState<LintFinding[]>([]);
  const [running, setRunning] = useState(false);
  const [verifying, setVerifying] = useState(false);
  const [activeStage, setActiveStage] = useState<StageName | null>(null);
  const [stagesDone, setStagesDone] = useState(0);
  const [status, setStatus] = useState<{ text: string; kind: "idle" | "running" | "done" | "error" }>({ text: "idle", kind: "idle" });
  const [verdict, setVerdict] = useState<Verdict>({ kind: "none", text: "Run the pipeline, then verify to prove equivalence." });
  const [cursor, setCursor] = useState<{ line: number; col: number } | null>({ line: 1, col: 1 });
  const [corpusTotal, setCorpusTotal] = useState<number | null>(null);
  const [corpus, setCorpus] = useState<string[]>([]);
  const [outputEntropy, setOutputEntropy] = useState(0);
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const runId = useRef(0);

  const setApiKey = useCallback((k: string) => {
    setApiKeyState(k);
    try { sessionStorage.setItem(API_KEY_SESSION, k); } catch { /* ignore */ }
  }, []);

  // one-time boot: hash state, corpus, lint
  useEffect(() => {
    const fromHash = decodeState(window.location.hash);
    if (fromHash) {
      const { engine: e, ...p } = fromHash;
      setParams({ ...p, stages: p.stages?.length ? p.stages : [...allStages] });
      if (e === "browser" || e === "server") setEngine(e);
    }
    fetchCorpusCount().then((n) => setCorpusTotal(n));
    fetchCorpus().then((snippets) => { if (snippets.length) setCorpus(snippets); });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  // debounced lint + hash sync
  useEffect(() => {
    const t = setTimeout(() => setFindings(lint(input)), 350);
    return () => clearTimeout(t);
  }, [input]);

  useEffect(() => {
    const t = setTimeout(() => syncHash({ ...params, engine }), 200);
    return () => clearTimeout(t);
  }, [params, engine]);

  const inputEntropy = useMemo(() => O().shannonEntropy(input), [input]);
  useEffect(() => {
    setOutputEntropy((e) => (output ? O().shannonEntropy(output) : e));
  }, [output]);

  const run = useCallback(async () => {
    if (running) return;
    if (!input.trim()) {
      setVerdict({ kind: "fail", text: "Input is empty — paste or drop a JavaScript payload first." });
      return;
    }
    const id = ++runId.current;
    setRunning(true);
    setActiveStage(null);
    setStagesDone(0);
    setStatus({ text: "running", kind: "running" });
    setVerdict({ kind: "none", text: "Running " + params.stages.length + " stage(s)..." });
    try {
      let result: string;
      if (engine === "server") {
        result = await runServerPipeline(input, params, apiKey);
        setStagesDone(params.stages.length);
      } else {
        const r = await runBrowserPipeline(input, params, corpus, (stage, idx) => {
          if (runId.current !== id) return;
          setActiveStage(stage);
          setStagesDone(idx);
          setStatus({ text: "stage " + (idx + 1) + "/" + params.stages.length + " — " + stage, kind: "running" });
        });
        result = r.output;
      }
      if (runId.current !== id) return;
      setOutput(result);
      setStatus({ text: "done", kind: "done" });
      setVerdict({ kind: "none", text: "Pipeline complete. Run verify to prove the output is equivalent." });
    } catch (err) {
      if (runId.current !== id) return;
      const msg = err instanceof Error ? err.message : String(err);
      setStatus({ text: "error", kind: "error" });
      setVerdict({ kind: "fail", text: msg });
      push("error", msg);
    } finally {
      if (runId.current === id) {
        setRunning(false);
        setActiveStage(null);
      }
    }
  }, [running, input, engine, params, apiKey, corpus, push]);

  const verify = useCallback(async () => {
    if (!output || verifying) return;
    setVerifying(true);
    setVerdict({ kind: "info", text: "Sandbox: executing original payload..." });
    const a = await runInSandbox(input);
    setVerdict({ kind: "info", text: "Sandbox: executing obfuscated payload..." });
    const b = await runInSandbox(output);
    setVerifying(false);
    if (a.error || b.error) {
      setVerdict({
        kind: "fail",
        text: "Mismatch — original: " + (a.error || "ok") + " | obfuscated: " + (b.error || "ok"),
      });
      return;
    }
    const same = JSON.stringify(a.logs) === JSON.stringify(b.logs);
    setVerdict(
      same
        ? { kind: "pass", text: "Output identical — " + a.logs.length + " console line(s) match." }
        : {
            kind: "fail",
            text: "Mismatch — original: " + JSON.stringify(a.logs).slice(0, 90) +
                  " | obfuscated: " + JSON.stringify(b.logs).slice(0, 90),
          }
    );
  }, [output, verifying, input]);

  // keyboard shortcut
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      if ((e.ctrlKey || e.metaKey) && e.key === "Enter") {
        e.preventDefault();
        void run();
      }
    };
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [run]);

  const loadFiles = useCallback(async (files: FileList | File[]) => {
    const bundle = await readFiles(files);
    if (!bundle) {
      push("error", "No readable .js files found");
      return;
    }
    setInput(bundle.text);
    setStatus({ text: bundle.names.length + " file(s) loaded", kind: "idle" });
  }, [push]);

  const copyOutput = useCallback(async () => {
    try {
      await navigator.clipboard.writeText(output);
      push("success", "Copied to clipboard");
    } catch {
      push("error", "Clipboard is unavailable");
    }
  }, [output, push]);

  const openPicker = useCallback(() => {
    const input_el = document.getElementById("file-picker") as HTMLInputElement | null;
    input_el?.click();
  }, []);

  return (
    <div className="app">
      <a className="skip-link" href="#input-editor">Skip to editors</a>
      <input
        id="file-picker"
        type="file"
        accept=".js,.mjs,.txt,text/javascript"
        multiple
        hidden
        data-testid="file-picker"
        onChange={(e) => {
          if (e.target.files) void loadFiles(e.target.files);
          e.target.value = "";
        }}
      />
      <Rail
        onRun={() => void run()}
        onVerify={() => void verify()}
        onToggleTheme={toggle}
        onToggleSidebar={() => setSidebarOpen((v) => !v)}
        theme={theme}
        running={running}
        canVerify={!!output}
        verifying={verifying}
      />
      {sidebarOpen && (
        <button
          className="sidebar-backdrop"
          aria-label="Close pipeline controls"
          onClick={() => setSidebarOpen(false)}
        />
      )}
      <div className={"sidebar-wrap" + (sidebarOpen ? " open" : "")}>
        <Sidebar
          params={params}
          onParams={(p) => {
            setParams(p);
          }}
          onPreset={setParams}
          engine={engine}
          onEngine={setEngine}
          apiKey={apiKey}
          onApiKey={setApiKey}
          activeStage={activeStage}
          stagesDone={stagesDone}
        />
      </div>
      <main className="workbench">
        <div className="editors">
          <EditorPane
            data-testid="input-editor"
            title="Payload"
            subtitle="input.js"
            value={input}
            onChange={setInput}
            onCursor={(l, c) => setCursor({ line: l, col: c })}
            placeholder={"Paste a JavaScript payload here...\n(or drop .js files, or paste from clipboard)"}
            findings={findings}
            onDropFiles={(f) => void loadFiles(f)}
            onPasteFiles={(f) => void loadFiles(f)}
            statusText={undefined}
            toolbar={
              <>
                <button className="icon-btn" onClick={() => setInput(SAMPLE)} title="Load sample payload" aria-label="Load sample">
                  <Icon name="sparkle" size={15} />
                </button>
                <button className="icon-btn" onClick={openPicker} title="Open .js file(s)" aria-label="Open files">
                  <Icon name="upload" size={15} />
                </button>
                <button className="icon-btn" onClick={() => setInput("")} title="Clear input" aria-label="Clear input">
                  <Icon name="trash" size={15} />
                </button>
              </>
            }
          />
          <EditorPane
            data-testid="output-editor"
            title="Obfuscated"
            subtitle="output.js"
            value={output}
            readOnly
            placeholder=""
            emptyState="Run the pipeline to generate obfuscated output."
            toolbar={
              <>
                <button className="icon-btn" onClick={() => void copyOutput()} disabled={!output} title="Copy output" aria-label="Copy output">
                  <Icon name="copy" size={15} />
                </button>
                <button
                  className="icon-btn"
                  onClick={() => downloadText("obfuscated.js", output)}
                  disabled={!output}
                  title="Download output.js"
                  aria-label="Download output"
                >
                  <Icon name="download" size={15} />
                </button>
              </>
            }
          />
        </div>
        <div className={"verdict verdict-" + verdict.kind} role="status" aria-live="polite" data-testid="verdict">
          {verdict.kind === "pass" && <Icon name="shield" size={14} />}
          {verdict.text}
        </div>
        <StatusBar
          inputBytes={byteLength(input)}
          outputBytes={byteLength(output)}
          inputEntropy={inputEntropy}
          outputEntropy={output ? outputEntropy : 0}
          cursor={cursor}
          corpusTotal={corpusTotal}
          status={status.text}
          statusKind={status.kind}
        />
      </main>
    </div>
  );
}

export default function App() {
  return (
    <ToastProvider>
      <Workbench />
    </ToastProvider>
  );
}
