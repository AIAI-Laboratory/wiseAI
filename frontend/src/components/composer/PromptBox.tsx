import { useEffect, useLayoutEffect, useRef, useState } from "react";
import { Sparkles, Undo2 } from "lucide-react";
import { api } from "../../lib/api";
import { isMod } from "../../lib/keys";
import { Button, cx, toast } from "../ui";
import s from "./composer.module.css";

interface PromptBoxProps {
  value: string;
  onChange: (v: string) => void;
  placeholder: string;
  onSubmit?: () => void;
  readOnly?: boolean;
  autoFocus?: boolean;
  minHeight?: number;
}

/** Auto-growing prompt field. ⌘↵ / Ctrl+↵ submits. */
export function PromptBox({ value, onChange, placeholder, onSubmit, readOnly, autoFocus, minHeight }: PromptBoxProps) {
  const ref = useRef<HTMLTextAreaElement>(null);
  useLayoutEffect(() => {
    const el = ref.current;
    if (!el) return;
    el.style.height = "auto";
    el.style.height = `${el.scrollHeight}px`;
  }, [value]);
  return (
    <textarea
      ref={ref}
      className={s.prompt}
      style={minHeight ? { minHeight } : undefined}
      value={value}
      placeholder={placeholder}
      readOnly={readOnly}
      autoFocus={autoFocus}
      rows={2}
      aria-label="Prompt"
      onChange={(e) => onChange(e.target.value)}
      onKeyDown={(e) => {
        if (e.key === "Enter" && isMod(e)) {
          e.preventDefault();
          onSubmit?.();
        }
      }}
    />
  );
}

interface ImproveProps {
  prompt: string;
  images: string[];
  onChange: (prompt: string) => void;
  onBusyChange?: (busy: boolean) => void;
  size?: "sm" | "md";
  /** Changing this hides "Undo improve" (e.g. after the prompt was used to generate). */
  resetKey?: unknown;
}

/**
 * Improve rewrites a prompt with the configured CKEY text model. Click again to stop.
 * Afterwards "Undo improve" stays until the prompt is edited, improved again or `resetKey` changes.
 */
export function ImproveButton({ prompt, images, onChange, onBusyChange, size = "sm", resetKey }: ImproveProps) {
  const [busy, setBusy] = useState(false);
  const [undo, setUndo] = useState<{ original: string; improved: string } | null>(null);
  const abort = useRef<AbortController | null>(null);
  useEffect(() => () => abort.current?.abort(), []);
  useEffect(() => onBusyChange?.(busy), [busy, onBusyChange]);
  useEffect(() => setUndo(null), [resetKey]);
  const canUndo = !busy && undo !== null && prompt === undo.improved;

  function restore(before: { original: string }) {
    onChange(before.original);
    setUndo(null);
  }

  async function run() {
    if (busy) {
      abort.current?.abort();
      return;
    }
    const previous = { original: prompt };
    abort.current = new AbortController();
    setUndo(null);
    setBusy(true);
    try {
      const r = await api.enhance(prompt, images, abort.current.signal);
      onChange(r.prompt);
      setUndo({ ...previous, improved: r.prompt });
      toast("Prompt improved", {
        action: { label: "Undo", onClick: () => restore(previous) },
      });
    } catch (e) {
      if ((e as Error).name !== "AbortError") toast((e as Error).message, { tone: "error" });
    } finally {
      setBusy(false);
    }
  }

  return (
    <span className={s.improveGroup}>
      <Button
        size={size}
        variant="ghost"
        className={cx(s.improve, busy && s.improving)}
        icon={<Sparkles size={15} />}
        disabled={!prompt.trim() && !busy}
        onClick={run}
        title={
          busy
            ? "Stop improving"
            : "Rewrite the prompt in rich detail with the CKEY text model"
        }
      >
        {busy ? "Improving… (stop)" : "Improve"}
      </Button>
      {canUndo && (
        <Button
          size={size}
          variant="ghost"
          icon={<Undo2 size={15} />}
          title="Put back the prompt you wrote"
          onClick={() => restore(undo)}
        >
          Undo improve
        </Button>
      )}
    </span>
  );
}
