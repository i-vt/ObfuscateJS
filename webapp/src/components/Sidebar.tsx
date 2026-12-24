import type { Engine, Params, StageName } from "@/types";
import { O } from "@/lib/obfuscate";
import { PRESETS, loadCustomPreset, saveCustomPreset } from "@/lib/presets";
import { useToasts } from "@/hooks/useToasts";

interface SidebarProps {
  params: Params;
  onParams: (p: Params) => void;
  onPreset: (preset: Params) => void;
  engine: Engine;
  onEngine: (e: Engine) => void;
  apiKey: string;
  onApiKey: (k: string) => void;
  activeStage: StageName | null;
  stagesDone: number;
}

const STAGE_HINTS: Record<StageName, string> = {
  rename: "Rename local identifiers to seeded opaque names",
  flatten: "Flatten function bodies into dispatch loops",
  numbers: "Rewrite integers as equivalent expressions",
  stringarray: "Extract strings into a shuffled decoder array",
  proxy: "Alias console, Math, JSON, ... through variables",
  opaque: "Wrap statements in always-true predicates",
  base64: "Wrap payload in a UTF-8-safe base64 eval",
  chunks: "Split into a random chunk array IIFE",
  varsplit: "Give every chunk its own variable",
  strings: "Escape string literals as hex/unicode",
  comments: "Insert gibberish comments",
  declarations: "Inject unused variable declarations",
  deadcode: "Inject never-executing code caves",
};

function SliderField(props: {
  label: string;
  value: number;
  min: number;
  max: number;
  step: number;
  onChange: (v: number) => void;
  hint?: string;
}) {
  const { label, value, min, max, step, onChange } = props;
  const fill = ((value - min) / (max - min)) * 100;
  return (
    <div className="field">
      <div className="field-row">
        <label className="field-label" title={props.hint}>{label}</label>
        <input
          className="field-value"
          type="number"
          min={min}
          max={max}
          step={step}
          value={value}
          aria-label={label + " value"}
          onChange={(e) => {
            const n = parseFloat(e.target.value);
            if (!Number.isNaN(n)) onChange(Math.min(max, Math.max(min, n)));
          }}
        />
      </div>
      <input
        type="range"
        min={min}
        max={max}
        step={step}
        value={value}
        aria-label={label}
        style={{ "--fill": fill + "%" } as React.CSSProperties}
        onChange={(e) => onChange(parseFloat(e.target.value))}
      />
    </div>
  );
}

function StageRow(props: {
  name: StageName;
  index: number;
  checked: boolean;
  active: boolean;
  done: boolean;
  onToggle: () => void;
}) {
  const { name, index, checked, active, done, onToggle } = props;
  return (
    <div className={"stage-row" + (checked ? " on" : "") + (active ? " active" : "") + (done ? " done" : "")}>
      <button
        className="switch"
        role="switch"
        aria-checked={checked}
        aria-label={"Enable " + name + " stage"}
        title={checked ? "Disable stage" : "Enable stage"}
        onClick={onToggle}
      />
      <span className="stage-name" title={STAGE_HINTS[name]}>{name}</span>
      <span className="stage-num">{String(index + 1).padStart(2, "0")}</span>
    </div>
  );
}

export function Sidebar(props: SidebarProps) {
  const { params, onParams, onPreset, engine, onEngine, apiKey, onApiKey, activeStage, stagesDone } = props;
  const { push } = useToasts();
  const allStages = O().STAGES;

  const set = (patch: Partial<Params>) => onParams({ ...params, ...patch });

  const applyPreset = (name: string) => {
    let preset = name === "custom" ? loadCustomPreset() : PRESETS[name as keyof typeof PRESETS];
    if (!preset) {
      push("error", "No saved custom preset yet");
      return;
    }
    onPreset({ ...preset, stages: preset.stages ?? [...allStages] });
  };

  const saveCurrent = () => {
    saveCustomPreset({ ...params });
    push("success", "Preset saved");
    const sel = document.getElementById("preset-select") as HTMLSelectElement | null;
    if (sel) sel.value = "custom";
  };

  return (
    <aside className="sidebar">
      <section className="side-section">
        <div className="side-title">Pipeline stages</div>
        <div className="stage-list" role="group" aria-label="Pipeline stages">
          {allStages.map((name, i) => (
            <StageRow
              key={name}
              name={name}
              index={i}
              checked={params.stages.includes(name)}
              active={activeStage === name}
              done={activeStage !== null && stagesDone > i}
              onToggle={() =>
                set({
                  stages: params.stages.includes(name)
                    ? params.stages.filter((s) => s !== name)
                    : [...allStages.filter((s) => params.stages.includes(s) || s === name)],
                })
              }
            />
          ))}
        </div>
        <div className="stage-actions">
          <button className="btn ghost" onClick={() => set({ stages: [...allStages] })}>All on</button>
          <button className="btn ghost" onClick={() => set({ stages: [] })}>All off</button>
        </div>
      </section>

      <section className="side-section">
        <div className="side-title">Parameters</div>
        <div className="field">
          <div className="field-row">
            <label className="field-label" htmlFor="preset-select">Preset</label>
            <span className="preset-actions">
              <select
                id="preset-select"
                className="select-input preset-select"
                defaultValue="medium"
                onChange={(e) => applyPreset(e.target.value)}
                aria-label="Preset"
              >
                <option value="light">light</option>
                <option value="medium">medium</option>
                <option value="heavy">heavy</option>
                <option value="custom">custom</option>
              </select>
              <button className="icon-btn" onClick={saveCurrent} title="Save current parameters as custom preset" aria-label="Save custom preset">
                <svg width="14" height="14" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true"><path d="M5 3h11l3 3v15H5zM8 3v5h8V3M8 21v-7h8v7"/></svg>
              </button>
            </span>
          </div>
        </div>
        <div className="field">
          <div className="field-row">
            <label className="field-label" htmlFor="seed-input">Seed</label>
          </div>
          <input
            id="seed-input"
            className="text-input"
            type="number"
            min={0}
            step={1}
            value={params.seed}
            placeholder="empty = random"
            aria-label="Seed, empty means random"
            onChange={(e) => set({ seed: e.target.value })}
          />
        </div>
        <SliderField label="Declarations" hint="Injected unused variables" value={params.declarations} min={0} max={5000} step={50} onChange={(v) => set({ declarations: v })} />
        <SliderField label="Code caves" hint="Never-executing code caves" value={params.caves} min={0} max={1000} step={10} onChange={(v) => set({ caves: v })} />
        <SliderField label="String ratio" value={params.stringRatio} min={0} max={1} step={0.05} onChange={(v) => set({ stringRatio: v })} />
        <SliderField label="Comment probability" value={params.commentProbability} min={0} max={0.6} step={0.05} onChange={(v) => set({ commentProbability: v })} />
      </section>

      <section className="side-section">
        <div className="side-title">Engine</div>
        <div className="engine-row" role="radiogroup" aria-label="Engine">
          {(["browser", "server"] as Engine[]).map((e) => (
            <button
              key={e}
              role="radio"
              aria-checked={engine === e}
              className={"engine-option" + (engine === e ? " selected" : "")}
              onClick={() => onEngine(e)}
            >
              <span className="engine-name">{e}</span>
              <span className="engine-desc">{e === "browser" ? "runs locally, offline" : "POST /api/obfuscate"}</span>
            </button>
          ))}
        </div>
        {engine === "server" && (
          <div className="field">
            <div className="field-row">
              <label className="field-label" htmlFor="api-key-input" title="Only needed when the server sets OBF_API_KEY">
                API key
              </label>
            </div>
            <input
              id="api-key-input"
              className="text-input"
              type="password"
              autoComplete="off"
              placeholder="X-API-Key (only if set)"
              value={apiKey}
              onChange={(e) => onApiKey(e.target.value)}
            />
          </div>
        )}
      </section>
    </aside>
  );
}
