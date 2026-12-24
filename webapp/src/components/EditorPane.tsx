import { useEffect, useRef, useState, type ReactNode } from "react";
import { Icon } from "@/components/Icon";
import type { LintFinding } from "@/types";

interface EditorPaneProps {
  title: string;
  subtitle: string;
  value: string;
  onChange?: (v: string) => void;
  readOnly?: boolean;
  placeholder: string;
  toolbar?: ReactNode;
  findings?: LintFinding[];
  dragging?: boolean;
  onDragState?: (dragging: boolean) => void;
  onDropFiles?: (files: FileList | File[]) => void;
  onPasteFiles?: (files: FileList | File[]) => void;
  emptyState?: string;
  statusText?: string;
  onCursor?: (line: number, col: number) => void;
  "data-testid"?: string;
}

export function EditorPane(props: EditorPaneProps) {
  const {
    title, subtitle, value, onChange, readOnly, placeholder,
    toolbar, findings, onDragState, onDropFiles, onPasteFiles, emptyState, statusText, onCursor,
  } = props;
  const textareaRef = useRef<HTMLTextAreaElement>(null);
  const gutterRef = useRef<HTMLDivElement>(null);
  const [lineCount, setLineCount] = useState(1);
  const [localDragging, setLocalDragging] = useState(false);
  const dragging = props.dragging ?? localDragging;

  useEffect(() => {
    setLineCount(Math.max(1, value.split("\n").length));
  }, [value]);

  const syncGutter = () => {
    const ta = textareaRef.current;
    const g = gutterRef.current;
    if (ta && g) g.scrollTop = ta.scrollTop;
  };

  const updateCursor = () => {
    const ta = textareaRef.current;
    if (!ta) return;
    const upto = ta.value.slice(0, ta.selectionStart);
    const line = upto.split("\n").length;
    const col = upto.length - upto.lastIndexOf("\n");
    onCursor?.(line, col);
  };

  const showEmpty = readOnly && value === "" && emptyState;

  return (
    <section
      className={"editor-pane card" + (dragging ? " dragging" : "")}
      onDragEnter={(e) => {
        if (!onDropFiles) return;
        e.preventDefault();
        setLocalDragging(true);
        onDragState?.(true);
      }}
      onDragOver={(e) => {
        if (!onDropFiles) return;
        e.preventDefault();
      }}
      onDragLeave={(e) => {
        if (!onDropFiles) return;
        if (e.currentTarget.contains(e.relatedTarget as Node)) return;
        setLocalDragging(false);
        onDragState?.(false);
      }}
      onDrop={(e) => {
        if (!onDropFiles) return;
        e.preventDefault();
        setLocalDragging(false);
        onDragState?.(false);
        if (e.dataTransfer.files.length) onDropFiles(e.dataTransfer.files);
      }}
      data-testid={props["data-testid"]}
    >
      <header className="pane-head">
        <span className="pane-title">{title}</span>
        <span className="pane-sub">{subtitle}</span>
        {statusText && <span className="pane-status">{statusText}</span>}
        <span className="pane-toolbar">{toolbar}</span>
      </header>

      <div className="editor-body">
        <div className="gutter" ref={gutterRef} aria-hidden="true">
          {Array.from({ length: lineCount }, (_, i) => (
            <div key={i + 1}>{i + 1}</div>
          ))}
        </div>
        <textarea
          ref={textareaRef}
          className="code"
          value={value}
          readOnly={readOnly}
          spellCheck={false}
          placeholder={placeholder}
          aria-label={title + " editor"}
          onChange={(e) => onChange?.(e.target.value)}
          onScroll={syncGutter}
          onKeyUp={updateCursor}
          onClick={updateCursor}
          onPaste={(e) => {
            if (e.clipboardData?.files?.length) {
              e.preventDefault();
              onPasteFiles?.(e.clipboardData.files);
            }
          }}
        />
        {showEmpty && (
          <div className="editor-empty">
            <Icon name="sparkle" size={22} />
            <p>{emptyState}</p>
          </div>
        )}
        {dragging && onDropFiles && (
          <div className="drop-overlay" aria-hidden="true">
            <Icon name="upload" size={26} />
            <span>Drop to obfuscate file(s)</span>
          </div>
        )}
      </div>

      {findings && findings.length > 0 && (
        <div className="lint-panel" role="status">
          {findings.map((f, i) => (
            <div key={i} className={"lint-" + f.level}>
              [{f.level}] {f.message}
            </div>
          ))}
        </div>
      )}
    </section>
  );
}
