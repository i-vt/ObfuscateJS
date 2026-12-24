import { formatBytes } from "@/lib/obfuscate";

interface StatusBarProps {
  inputBytes: number;
  outputBytes: number;
  inputEntropy: number;
  outputEntropy: number;
  cursor: { line: number; col: number } | null;
  corpusTotal: number | null;
  status: string;
  statusKind: "idle" | "running" | "done" | "error";
}

export function StatusBar(props: StatusBarProps) {
  const { inputBytes, outputBytes, inputEntropy, outputEntropy, cursor, corpusTotal, status, statusKind } = props;
  const ratio = inputBytes ? (outputBytes / inputBytes).toFixed(1) : "0.0";
  return (
    <footer className="status-bar">
      <span className="stat">in <b>{formatBytes(inputBytes)}</b></span>
      <span className="stat">out <b>{formatBytes(outputBytes)}</b></span>
      <span className="stat">ratio <b>&times;{ratio}</b></span>
      <span className="stat">entropy <b>{inputEntropy.toFixed(2)} &rarr; {outputEntropy.toFixed(2)}</b></span>
      <span className="stat">ln <b>{cursor ? `${cursor.line}:${cursor.col}` : "1:1"}</b></span>
      <span className="stat spacer" />
      {corpusTotal !== null && <span className="stat">corpus <b>{corpusTotal} files</b></span>}
      <span className={"stat status-" + statusKind}>
        <span className="status-dot" aria-hidden="true" />
        {status}
      </span>
    </footer>
  );
}
