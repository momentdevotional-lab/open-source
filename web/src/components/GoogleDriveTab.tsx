import {
  CheckCircle2,
  Cloud,
  CloudUpload,
  Download,
  FolderOpen,
  HardDrive,
  RefreshCw,
  Trash2,
  Upload,
} from "lucide-react";
import { memo, useCallback, useEffect, useRef, useState } from "react";
import { dontCareApi, type GDriveModelsResponse, type GDriveStatus } from "../dontcare-api";

function fmtBytes(bytes: number): string {
  if (!bytes || bytes <= 0) return "0 B";
  const units = ["B", "KB", "MB", "GB", "TB"];
  let i = 0;
  let v = bytes;
  while (v >= 1024 && i < units.length - 1) {
    v /= 1024;
    i += 1;
  }
  return `${v.toFixed(v >= 10 ? 1 : 2)} ${units[i]}`;
}

export const GoogleDriveTab = memo(function GoogleDriveTab({
  onToast,
}: {
  onToast?: (msg: string) => void;
}) {
  const [status, setStatus] = useState<GDriveStatus | null>(null);
  const [models, setModels] = useState<GDriveModelsResponse>({ local: [], cloud: [] });
  const [clientId, setClientId] = useState("");
  const [clientSecret, setClientSecret] = useState("");
  const [authCode, setAuthCode] = useState("");
  const [busy, setBusy] = useState<string | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);

  const notify = useCallback((m: string) => onToast?.(m), [onToast]);

  const load = useCallback(async () => {
    try {
      const [st, md] = await Promise.all([
        dontCareApi.gdriveStatus(),
        dontCareApi.gdriveModels().catch(() => ({ local: [], cloud: [] })),
      ]);
      setStatus(st);
      setClientId(st.client_id || "");
      setModels(md);
    } catch (e) {
      notify((e as Error).message);
    }
  }, [notify]);

  useEffect(() => {
    void load();
  }, [load]);

  const handleSaveCreds = async () => {
    setBusy("creds");
    try {
      const res = await dontCareApi.gdriveSaveCredentials({
        client_id: clientId,
        client_secret: clientSecret,
      });
      setStatus(res);
      setClientSecret("");
      notify("Saved Google OAuth credentials.");
    } catch (e) {
      notify((e as Error).message);
    } finally {
      setBusy(null);
    }
  };

  const handleLoadJson = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setBusy("json");
    try {
      const raw = await file.text();
      const res = await dontCareApi.gdriveSaveCredentials({ credentials_json: raw });
      setStatus(res);
      setClientId(res.client_id || "");
      notify("Loaded credentials.json successfully.");
    } catch (err) {
      notify((err as Error).message);
    } finally {
      setBusy(null);
      e.target.value = "";
    }
  };

  const handleConnect = async () => {
    setBusy("connect");
    try {
      const res = await dontCareApi.gdriveStartOAuth();
      window.open(res.auth_url, "_blank", "noopener,noreferrer");
      notify("Opened Google OAuth consent page. Paste the returned code below.");
      await load();
    } catch (e) {
      notify((e as Error).message);
    } finally {
      setBusy(null);
    }
  };

  const handleExchange = async () => {
    if (!authCode.trim()) return;
    setBusy("exchange");
    try {
      const res = await dontCareApi.gdriveExchangeCode(authCode.trim());
      setStatus(res);
      setAuthCode("");
      await load();
      notify("Google Drive connected! Refresh token saved securely.");
    } catch (e) {
      notify((e as Error).message);
    } finally {
      setBusy(null);
    }
  };

  const handleSync = async () => {
    setBusy("sync");
    try {
      const res = await dontCareApi.gdriveSync();
      notify(
        `Synced ${res.uploaded_count} file(s); freed ${fmtBytes(res.freed_bytes)} locally.`,
      );
      await load();
    } catch (e) {
      notify((e as Error).message);
    } finally {
      setBusy(null);
    }
  };

  const handleToggleAutoClean = async (checked: boolean) => {
    try {
      setStatus(await dontCareApi.gdriveUpdateSettings(checked));
      notify(checked ? "Auto-Clean (>24h verified) enabled." : "Auto-Clean disabled.");
    } catch (e) {
      notify((e as Error).message);
    }
  };

  const handleOffload = async (path: string, name: string) => {
    setBusy(`up:${name}`);
    try {
      await dontCareApi.gdriveOffloadModel(path);
      notify(`Offloaded ${name} to DontCareAI_Cloud_Storage/Models/`);
      await load();
    } catch (e) {
      notify((e as Error).message);
    } finally {
      setBusy(null);
    }
  };

  const handleDownload = async (fileId: string, name: string) => {
    setBusy(`dl:${name}`);
    try {
      await dontCareApi.gdriveDownloadModel(fileId, name);
      notify(`Downloaded ${name} back to local storage.`);
      await load();
    } catch (e) {
      notify((e as Error).message);
    } finally {
      setBusy(null);
    }
  };

  const handleDisconnect = async () => {
    setBusy("disc");
    try {
      setStatus(await dontCareApi.gdriveDisconnect());
      setModels((m) => ({ ...m, cloud: [] }));
      notify("Disconnected Google Drive.");
    } catch (e) {
      notify((e as Error).message);
    } finally {
      setBusy(null);
    }
  };

  const used = status?.quota.used_bytes ?? 0;
  const limit = status?.quota.limit_bytes ?? 0;
  const avail = status?.quota.available_bytes ?? 0;
  const pct = limit > 0 ? Math.min(100, Math.round((used / limit) * 100)) : 0;

  return (
    <div className="space-y-4">
      <div className="rounded-2xl border border-border bg-surface p-4">
        <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
          <div>
            <h3 className="flex items-center gap-2 text-[15px] font-semibold">
              <Cloud size={17} className="text-[#3B82F6]" /> Google Drive Cloud Storage Sync
            </h3>
            <p className="text-[12.5px] text-muted">
              OAuth 2.0 Web client (redirect URI <code className="font-mono">http://localhost</code>,
              scope <code className="font-mono">drive.file</code>). Stores data in{" "}
              <code className="font-mono">DontCareAI_Cloud_Storage</code>.
            </p>
          </div>
          {status?.connected ? (
            <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/15 px-2.5 py-1 text-[11.5px] font-medium text-emerald-400">
              <CheckCircle2 size={12} /> Connected{status.account_email ? ` · ${status.account_email}` : ""}
            </span>
          ) : (
            <span className="rounded-full bg-surface-2 px-2.5 py-1 text-[11.5px] text-muted">
              Not connected
            </span>
          )}
        </div>

        <div className="grid gap-2.5 md:grid-cols-2">
          <input
            type="text"
            value={clientId}
            onChange={(e) => setClientId(e.target.value)}
            placeholder="Google OAuth Client ID"
            className="rounded-xl border border-border bg-surface-2 px-3 py-2 text-[12.5px] outline-none focus:border-[#2563EB]"
          />
          <input
            type="password"
            value={clientSecret}
            onChange={(e) => setClientSecret(e.target.value)}
            placeholder={
              status?.client_secret_masked
                ? `Client Secret (${status.client_secret_masked})`
                : "Google OAuth Client Secret"
            }
            className="rounded-xl border border-border bg-surface-2 px-3 py-2 text-[12.5px] outline-none focus:border-[#2563EB]"
          />
        </div>

        <div className="mt-3 flex flex-wrap gap-2">
          <button
            type="button"
            disabled={busy === "creds"}
            onClick={() => void handleSaveCreds()}
            className="rounded-xl bg-[#2563EB] px-3.5 py-2 text-[12.5px] font-medium text-white hover:bg-[#3B82F6]"
          >
            Save Credentials
          </button>
          <input
            ref={fileInputRef}
            type="file"
            accept=".json,application/json"
            className="hidden"
            onChange={(e) => void handleLoadJson(e)}
          />
          <button
            type="button"
            disabled={busy === "json"}
            onClick={() => fileInputRef.current?.click()}
            className="inline-flex items-center gap-1.5 rounded-xl border border-border bg-surface-2 px-3.5 py-2 text-[12.5px] font-medium hover:border-[#2563EB]"
          >
            <FolderOpen size={14} /> Load credentials.json
          </button>
          <button
            type="button"
            disabled={busy === "connect" || !status?.configured}
            onClick={() => void handleConnect()}
            className="inline-flex items-center gap-1.5 rounded-xl bg-[#2563EB] px-3.5 py-2 text-[12.5px] font-medium text-white hover:bg-[#3B82F6] disabled:opacity-50"
          >
            <CloudUpload size={14} /> Connect Google Drive
          </button>
          {status?.connected && (
            <button
              type="button"
              disabled={busy === "disc"}
              onClick={() => void handleDisconnect()}
              className="inline-flex items-center gap-1.5 rounded-xl border border-border px-3 py-2 text-[12.5px] text-rose-400 hover:bg-rose-500/10"
            >
              <Trash2 size={14} /> Disconnect
            </button>
          )}
        </div>

        {status?.configured && !status.connected && (
          <div className="mt-3 flex gap-2">
            <input
              type="text"
              value={authCode}
              onChange={(e) => setAuthCode(e.target.value)}
              placeholder="Paste authorization code from http://localhost?code=..."
              className="min-w-0 flex-1 rounded-xl border border-border bg-surface-2 px-3 py-2 text-[12.5px] outline-none focus:border-[#2563EB]"
            />
            <button
              type="button"
              disabled={busy === "exchange"}
              onClick={() => void handleExchange()}
              className="rounded-xl bg-[#2563EB] px-4 py-2 text-[12.5px] font-medium text-white hover:bg-[#3B82F6]"
            >
              Verify Code
            </button>
          </div>
        )}
      </div>

      {/* Quota + Sync Controls */}
      <div className="rounded-2xl border border-border bg-surface p-4">
        <div className="mb-2 flex flex-wrap items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <HardDrive size={16} className="text-[#3B82F6]" />
            <span className="text-[14px] font-semibold">Drive Quota &amp; Auto-Offload</span>
          </div>
          <span className="text-[12px] text-muted">
            {limit > 0
              ? `${fmtBytes(used)} used · ${fmtBytes(avail)} free of ${fmtBytes(limit)}`
              : "Connect Drive to view quota"}
          </span>
        </div>
        <div className="mb-3 h-2.5 w-full overflow-hidden rounded-full bg-surface-2">
          <div
            className="h-full rounded-full bg-[#2563EB] transition-all"
            style={{ width: `${pct}%` }}
          />
        </div>

        <div className="flex flex-wrap items-center justify-between gap-3">
          <label className="flex items-center gap-2 text-[13px]">
            <input
              type="checkbox"
              checked={Boolean(status?.auto_clean_local)}
              onChange={(e) => void handleToggleAutoClean(e.target.checked)}
              className="h-4 w-4 accent-[#2563EB]"
            />
            <span>Auto-Clean Local Files older than 24h after verified Drive upload</span>
          </label>
          <button
            type="button"
            disabled={busy === "sync" || !status?.connected}
            onClick={() => void handleSync()}
            className="inline-flex items-center gap-1.5 rounded-xl bg-[#2563EB] px-4 py-2 text-[12.5px] font-medium text-white hover:bg-[#3B82F6] disabled:opacity-50"
          >
            <RefreshCw size={14} /> Sync &amp; Free Local Space Now
          </button>
        </div>
      </div>

      {/* Model Vault (.gguf) */}
      <div className="rounded-2xl border border-border bg-surface p-4">
        <h3 className="mb-1 text-[15px] font-semibold">Model Vault (.gguf Cloud Storage)</h3>
        <p className="mb-3 text-[12.5px] text-muted">
          Offload local <code className="font-mono">.gguf</code> models to{" "}
          <code className="font-mono">DontCareAI_Cloud_Storage/Models/</code> and download them back
          on demand.
        </p>
        <div className="grid gap-3 md:grid-cols-2">
          <div className="space-y-2 rounded-xl border border-border bg-surface-2/60 p-3">
            <h4 className="text-[13px] font-semibold">Local .gguf Models</h4>
            {models.local.length === 0 ? (
              <p className="text-[12px] text-muted">No local .gguf models detected.</p>
            ) : (
              models.local.map((m) => (
                <div
                  key={m.path}
                  className="flex items-center justify-between gap-2 rounded-lg bg-surface px-2.5 py-2 text-[12px]"
                >
                  <div className="min-w-0">
                    <div className="truncate font-medium">{m.name}</div>
                    <div className="text-[11px] text-muted">{fmtBytes(m.size_bytes)}</div>
                  </div>
                  <button
                    type="button"
                    disabled={!status?.connected || busy === `up:${m.name}`}
                    onClick={() => void handleOffload(m.path, m.name)}
                    className="inline-flex shrink-0 items-center gap-1 rounded-lg bg-[#2563EB] px-2.5 py-1 text-[11px] font-medium text-white hover:bg-[#3B82F6] disabled:opacity-50"
                  >
                    <Upload size={11} /> Offload to Drive
                  </button>
                </div>
              ))
            )}
          </div>

          <div className="space-y-2 rounded-xl border border-border bg-surface-2/60 p-3">
            <h4 className="text-[13px] font-semibold">Cloud Models (Models/)</h4>
            {models.cloud.length === 0 ? (
              <p className="text-[12px] text-muted">No .gguf models uploaded yet.</p>
            ) : (
              models.cloud.map((m) => (
                <div
                  key={m.id}
                  className="flex items-center justify-between gap-2 rounded-lg bg-surface px-2.5 py-2 text-[12px]"
                >
                  <div className="min-w-0">
                    <div className="truncate font-medium">{m.name}</div>
                    <div className="text-[11px] text-muted">{fmtBytes(m.size_bytes)}</div>
                  </div>
                  <button
                    type="button"
                    disabled={busy === `dl:${m.name}`}
                    onClick={() => void handleDownload(m.id, m.name)}
                    className="inline-flex shrink-0 items-center gap-1 rounded-lg border border-border px-2.5 py-1 text-[11px] font-medium hover:border-[#2563EB]"
                  >
                    <Download size={11} /> Download
                  </button>
                </div>
              ))
            )}
          </div>
        </div>
      </div>
    </div>
  );
});
