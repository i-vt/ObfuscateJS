import { Icon } from "@/components/Icon";

interface RailProps {
  onRun: () => void;
  onVerify: () => void;
  onToggleTheme: () => void;
  onToggleSidebar: () => void;
  theme: "dark" | "light";
  running: boolean;
  canVerify: boolean;
  verifying: boolean;
}

export function Rail({ onRun, onVerify, onToggleTheme, onToggleSidebar, theme, running, canVerify, verifying }: RailProps) {
  return (
    <nav className="rail" aria-label="Primary actions">
      <img src="./icon-192.png" alt="ObfuscateJS" className="rail-logo" width={30} height={30} />
      <button
        className="rail-btn rail-menu"
        onClick={onToggleSidebar}
        aria-label="Open pipeline controls"
        title="Pipeline controls"
      >
        <svg width="17" height="17" viewBox="0 0 24 24" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round" aria-hidden="true"><path d="M4 7h16M4 12h10M4 17h16"/></svg>
      </button>
      <button
        className="rail-btn rail-primary"
        onClick={onRun}
        disabled={running}
        aria-label="Run the pipeline"
        title="Run pipeline (Ctrl+Enter)"
      >
        <Icon name="play" size={17} />
      </button>
      <button
        className="rail-btn"
        onClick={onVerify}
        disabled={!canVerify || verifying}
        aria-label="Verify equivalence in a sandbox"
        title="Verify: execute original and obfuscated in sandboxes and compare output"
      >
        <Icon name="shield" size={17} />
      </button>
      <div className="rail-spacer" />
      <button
        className="rail-btn"
        onClick={onToggleTheme}
        aria-label={theme === "dark" ? "Switch to light theme" : "Switch to dark theme"}
        title="Toggle theme"
      >
        <Icon name={theme === "dark" ? "sun" : "moon"} size={17} />
      </button>
    </nav>
  );
}
