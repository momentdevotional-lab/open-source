import React, { useCallback, useEffect, useRef, useState } from "react";
import { Terminal, X, Play, Trash2, Copy, Check } from "lucide-react";

interface TermEntry {
  id: number;
  command: string;
  stdout: string;
  stderr: string;
  returncode: number;
  durationMs: number;
}

const QUICK_CMDS = ["ls -la", "pwd", "python3 --version", "df -h"];

export const ChatTerminalTab = React.memo(function ChatTerminalTab({
  open,
  onClose,
}: {
  open: boolean;
  onClose: () => void;
}) {
  const [command, setCommand] = useState("");
  const [cwd, setCwd] = useState("");
  const [running, setRunning] = useState(false);
  const [entries, setEntries] = useState<TermEntry[]>([]);
  const [history, setHistory] = useState<string[]>([]);
  const [histIdx, setHistIdx] = useState(-1);
  const [copiedId, setCopiedId] = useState<number | null>(null);
  const endRef = useRef<HTMLDivElement>(null);
  const inputRef = useRef<HTMLInputElement>(null);

  useEffect(() => {
    if (open) {
      inputRef.current?.focus();
    }
  }, [open]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [entries, running]);

  const runCommand = useCallback(
    async (raw?: string) => {
      const cmd = (raw ?? command).trim();
      if (!cmd || running) return;
      if (cmd === "clear") {
        setEntries([]);
        setCommand("");
        return;
      }
      setRunning(true);
      setCommand("");
      setHistory((prev) => [cmd, ...prev.filter((c) => c !== cmd)].slice(0, 40));
      setHistIdx(-1);
      try {
        const res = await fetch("/api/dontcare/terminal/run", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          credentials: "include",
          body: JSON.stringify({ command: cmd, cwd }),
        });
        const data = await res.json();
        if (!res.ok) {
          setEntries((prev) => [
            ...prev,
            {
              id: Date.now(),
              command: cmd,
              stdout: "",
              stderr: String(data?.detail || `HTTP ${res.status}`),
              returncode: res.status,
              durationMs: 0,
            },
          ]);
        } else {
          if (data.cwd) setCwd(String(data.cwd));
          setEntries((prev) => [
            ...prev,
            {
              id: Date.now(),
              command: cmd,
              stdout: String(data.stdout || ""),
              stderr: String(data.stderr || ""),
              returncode: Number(data.returncode ?? 0),
              durationMs: Number(data.duration_ms ?? 0),
            },
          ]);
        }
      } catch (err) {
        setEntries((prev) => [
          ...prev,
          {
            id: Date.now(),
            command: cmd,
            stdout: "",
            stderr: err instanceof Error ? err.message : String(err),
            returncode: -1,
            durationMs: 0,
          },
        ]);
      } finally {
        setRunning(false);
      }
    },
    [command, cwd, running],
  );

  if (!open) return null;

  return (
    <aside
      aria-label="Terminal side tab"
      className="fixed inset-y-0 right-0 z-40 flex w-full max-w-md flex-col border-l border-slate-700/70 bg-[#0b1120] text-slate-100 shadow-2xl"
    >
      <div className="flex items-center justify-between border-b border-slate-800 bg-[#111827] px-3 py-2.5">
        <div className="flex items-center gap-2">
          <span className="flex h-7 w-7 items-center justify-center rounded-lg bg-blue-600/20 text-blue-400">
            <Terminal size={15} />
          </span>
          <div>
            <div className="text-sm font-semibold leading-tight">Terminal</div>
            <div className="max-w-[220px] truncate text-[11px] text-slate-400">
              {cwd || "Agent workspace shell"}
            </div>
          </div>
        </div>
        <div className="flex items-center gap-1">
          <button
            type="button"
            title="Clear output"
            onClick={() => setEntries([])}
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-slate-100"
          >
            <Trash2 size={15} />
          </button>
          <button
            type="button"
            title="Close terminal"
            onClick={onClose}
            className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-800 hover:text-slate-100"
          >
            <X size={16} />
          </button>
        </div>
      </div>

      <div className="flex flex-wrap gap-1.5 border-b border-slate-800/80 bg-[#0f172a] px-3 py-2">
        {QUICK_CMDS.map((q) => (
          <button
            key={q}
            type="button"
            onClick={() => void runCommand(q)}
            className="rounded-md border border-slate-700 bg-slate-800/80 px-2 py-0.5 font-mono text-[11px] text-blue-300 hover:border-blue-500 hover:bg-blue-600/20"
          >
            {q}
          </button>
        ))}
      </div>

      <div className="flex-1 space-y-3 overflow-y-auto px-3 py-3 font-mono text-xs">
        {entries.length === 0 && (
          <div className="rounded-xl border border-slate-800 bg-[#111827] p-3 text-slate-400">
            Run shell commands directly from your chat side tab. Press ↑/↓ for history or tap a quick command above.
          </div>
        )}
        {entries.map((entry) => (
          <div key={entry.id} className="rounded-xl border border-slate-800 bg-[#111827] p-2.5">
            <div className="mb-1 flex items-center justify-between gap-2">
              <div className="truncate font-semibold text-blue-300">$ {entry.command}</div>
              <div className="flex shrink-0 items-center gap-1.5">
                <span
                  className={`rounded px-1.5 py-0.5 text-[10px] font-semibold ${
                    entry.returncode === 0
                      ? "bg-emerald-500/15 text-emerald-300"
                      : "bg-rose-500/15 text-rose-300"
                  }`}
                >
                  {entry.returncode === 0 ? `OK · ${entry.durationMs}ms` : `ERR ${entry.returncode}`}
                </span>
                <button
                  type="button"
                  onClick={() => {
                    void navigator.clipboard.writeText(
                      [entry.stdout, entry.stderr].filter(Boolean).join("\n"),
                    );
                    setCopiedId(entry.id);
                    window.setTimeout(() => setCopiedId(null), 1200);
                  }}
                  className="rounded p-0.5 text-slate-400 hover:text-slate-100"
                >
                  {copiedId === entry.id ? <Check size={12} /> : <Copy size={12} />}
                </button>
              </div>
            </div>
            {entry.stdout && (
              <pre className="whitespace-pre-wrap break-words text-slate-200">{entry.stdout}</pre>
            )}
            {entry.stderr && (
              <pre className="mt-1 whitespace-pre-wrap break-words text-rose-300">{entry.stderr}</pre>
            )}
          </div>
        ))}
        {running && <div className="animate-pulse text-blue-400">Running…</div>}
        <div ref={endRef} />
      </div>

      <form
        onSubmit={(e) => {
          e.preventDefault();
          void runCommand();
        }}
        className="flex items-center gap-2 border-t border-slate-800 bg-[#111827] px-3 py-2.5"
      >
        <span className="font-mono text-xs font-bold text-blue-400">$</span>
        <input
          ref={inputRef}
          type="text"
          value={command}
          onChange={(e) => setCommand(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === "ArrowUp" && history.length > 0) {
              e.preventDefault();
              const next = Math.min(histIdx + 1, history.length - 1);
              setHistIdx(next);
              setCommand(history[next] ?? "");
            } else if (e.key === "ArrowDown") {
              e.preventDefault();
              const next = histIdx - 1;
              setHistIdx(next);
              setCommand(next >= 0 ? (history[next] ?? "") : "");
            }
          }}
          placeholder="Type a command…"
          className="flex-1 bg-transparent font-mono text-xs text-slate-100 placeholder-slate-500 outline-none"
        />
        <button
          type="submit"
          disabled={running || !command.trim()}
          className="flex items-center gap-1 rounded-lg bg-blue-600 px-2.5 py-1.5 text-xs font-semibold text-white disabled:opacity-40"
        >
          <Play size={12} /> Run
        </button>
      </form>
    </aside>
  );
});
