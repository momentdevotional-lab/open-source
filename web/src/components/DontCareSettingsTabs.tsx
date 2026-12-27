import {
  Bot,
  CheckCircle2,
  Cloud,
  Cpu,
  Globe,
  KeyRound,
  Link2,
  Monitor,
  Palette,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  Terminal,
  Trash2,
  Workflow,
} from "lucide-react";
import { memo, useCallback, useEffect, useState } from "react";
import {
  dontCareApi,
  type AgentRoleConfig,
  type OAuthAccountEntry,
  type ProviderKeyEntry,
  type ScreenStreamConfig,
  type UnlockedModel,
  type WorkflowPlan,
  type WorkflowRoleId,
} from "../dontcare-api";
import { DRAGON } from "../avatars";
import { LiveScreenCanvas } from "./LiveScreenCanvas";
import { GoogleDriveTab } from "./GoogleDriveTab";
import { setThemeSetting, useThemeSetting } from "../theme";

type SettingsTabId = "accounts" | "roles" | "performance" | "cloud" | "mascot";

const ROLE_ICONS: Record<WorkflowRoleId, typeof Bot> = {
  chat: Bot,
  coding: Terminal,
  web_search: Globe,
  computer_use: Monitor,
  automation: Workflow,
};

/**
 * Redesigned 4-tab Don't Care AI Settings Hub
 * Palette: 60% Obsidian/Pearl canvas + 30% Deep Navy-Slate cards + 10% Electric Cobalt Blue (#2563EB / #3B82F6).
 */
export const DontCareSettingsTabs = memo(function DontCareSettingsTabs({
  onToast,
}: {
  onToast?: (msg: string) => void;
}) {
  const [tab, setTab] = useState<SettingsTabId>("accounts");
  const [keys, setKeys] = useState<ProviderKeyEntry[]>([]);
  const [draftKeys, setDraftKeys] = useState<Record<string, string>>({});
  const [oauth, setOauth] = useState<OAuthAccountEntry[]>([]);
  const [sessionDraft, setSessionDraft] = useState<Record<string, string>>({});
  const [unlocked, setUnlocked] = useState<UnlockedModel[]>([]);
  const [roles, setRoles] = useState<AgentRoleConfig[]>([]);
  const [screenCfg, setScreenCfg] = useState<ScreenStreamConfig>({
    fps: 15,
    jpeg_quality: 70,
    max_width: 1280,
    speed_preset: "balanced",
    require_approval_for_clicks: true,
    require_approval_for_shell: true,
  });
  const [workflowPrompt, setWorkflowPrompt] = useState(
    "Research FastAPI SSE on the web, write a Python script, and run it on the Linux desktop",
  );
  const [plan, setPlan] = useState<WorkflowPlan | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const theme = useThemeSetting();

  const notify = useCallback(
    (msg: string) => {
      onToast?.(msg);
    },
    [onToast],
  );

  const loadAll = useCallback(async () => {
    setError(null);
    try {
      const [kRes, oRes, uRes, rRes, sRes] = await Promise.all([
        dontCareApi.listKeys(),
        dontCareApi.oauthAccounts(),
        dontCareApi.unlockedModels(),
        dontCareApi.listRoles(),
        dontCareApi.getScreenConfig(),
      ]);
      setKeys(kRes.keys);
      setOauth(oRes.accounts);
      setUnlocked(uRes.models);
      setRoles(rRes.roles);
      setScreenCfg(sRes);
    } catch (e) {
      setError((e as Error).message);
    }
  }, []);

  useEffect(() => {
    void loadAll();
  }, [loadAll]);

  const handleSaveKey = async (provider: string) => {
    const val = (draftKeys[provider] ?? "").trim();
    if (!val && provider !== "ollama") return;
    setBusy(`key:${provider}`);
    try {
      const res = await dontCareApi.saveKey(provider, val);
      setUnlocked(res.unlocked.models);
      setDraftKeys((prev) => ({ ...prev, [provider]: "" }));
      await loadAll();
      notify(`${res.key.label} unlocked (${res.unlocked.count} models active)`);
    } catch (e) {
      notify((e as Error).message);
    } finally {
      setBusy(null);
    }
  };

  const handleDeleteKey = async (provider: string) => {
    setBusy(`del:${provider}`);
    try {
      const res = await dontCareApi.deleteKey(provider);
      setUnlocked(res.unlocked.models);
      await loadAll();
      notify(`Removed ${provider} key — its models are now hidden.`);
    } catch (e) {
      notify((e as Error).message);
    } finally {
      setBusy(null);
    }
  };

  const handleStartOAuth = async (provider: string) => {
    setBusy(`oauth:${provider}`);
    try {
      const res = await dontCareApi.oauthStartLogin(provider);
      window.open(res.url, "_blank", "noopener,noreferrer");
      notify(`Opened ${res.label} sign-in window.`);
      await loadAll();
    } catch (e) {
      notify((e as Error).message);
    } finally {
      setBusy(null);
    }
  };

  const handleConnectSession = async (provider: string) => {
    const token = (sessionDraft[provider] ?? "").trim();
    if (!token) return;
    setBusy(`sess:${provider}`);
    try {
      const res = await dontCareApi.oauthConnectSession(provider, token);
      setUnlocked(res.unlocked.models);
      setSessionDraft((prev) => ({ ...prev, [provider]: "" }));
      await loadAll();
      notify(`Connected ${res.account.label}.`);
    } catch (e) {
      notify((e as Error).message);
    } finally {
      setBusy(null);
    }
  };

  const handleDisconnectOAuth = async (provider: string) => {
    setBusy(`disc:${provider}`);
    try {
      const res = await dontCareApi.oauthDisconnect(provider);
      setUnlocked(res.unlocked.models);
      await loadAll();
      notify(`Disconnected ${provider}.`);
    } catch (e) {
      notify((e as Error).message);
    } finally {
      setBusy(null);
    }
  };

  const handleAssignRole = async (roleId: WorkflowRoleId, composite: string) => {
    const [provider, modelId] = composite ? composite.split("::") : ["", ""];
    setBusy(`role:${roleId}`);
    try {
      const res = await dontCareApi.updateRole(roleId, {
        assigned_provider: provider || null,
        assigned_model_id: modelId || null,
      });
      setRoles((prev) => prev.map((r) => (r.role_id === roleId ? res.role : r)));
      notify(`Updated ${res.role.name}.`);
    } catch (e) {
      notify((e as Error).message);
    } finally {
      setBusy(null);
    }
  };

  const handlePlan = async () => {
    if (!workflowPrompt.trim()) return;
    setBusy("plan");
    try {
      setPlan(await dontCareApi.planWorkflow(workflowPrompt));
    } catch (e) {
      notify((e as Error).message);
    } finally {
      setBusy(null);
    }
  };

  const handleScreenUpdate = async (patch: Partial<ScreenStreamConfig>) => {
    setScreenCfg((prev) => ({ ...prev, ...patch }));
    try {
      setScreenCfg(await dontCareApi.updateScreenConfig(patch));
    } catch (e) {
      notify((e as Error).message);
    }
  };

  const tabs: Array<{ id: SettingsTabId; label: string; icon: typeof KeyRound }> = [
    { id: "accounts", label: "Connected Accounts & API Keys", icon: KeyRound },
    { id: "roles", label: "5-Role Workflow Router", icon: Workflow },
    { id: "performance", label: "Linux Agent & Performance", icon: Cpu },
    { id: "cloud", label: "Cloud Storage", icon: Cloud },
    { id: "mascot", label: "Mascot & Appearance", icon: Palette },
  ];

  return (
    <div className="space-y-4">
      <div className="flex flex-wrap gap-2 rounded-2xl border border-border bg-surface p-1.5">
        {tabs.map(({ id, label, icon: Icon }) => {
          const active = tab === id;
          return (
            <button
              key={id}
              type="button"
              onClick={() => setTab(id)}
              className={`flex items-center gap-2 rounded-xl px-3.5 py-2 text-[13px] font-medium transition-colors ${
                active
                  ? "bg-[#2563EB] text-white shadow-sm"
                  : "text-muted hover:bg-surface-2 hover:text-fg"
              }`}
            >
              <Icon size={15} />
              <span>{label}</span>
            </button>
          );
        })}
      </div>

      {error && (
        <div className="rounded-xl border border-amber-500/40 bg-amber-500/10 px-3.5 py-2 text-[13px] text-amber-300">
          {error}
        </div>
      )}

      {tab === "accounts" && (
        <div className="space-y-4">
          <div className="rounded-2xl border border-border bg-surface p-4">
            <div className="mb-3 flex items-center justify-between">
              <div>
                <h3 className="text-[15px] font-semibold">Connect AI Account</h3>
                <p className="text-[12.5px] text-muted">
                  Sign in to ChatGPT, Claude, or Gemini via browser OAuth PKCE or session-token bridge.
                </p>
              </div>
              <button
                type="button"
                onClick={() => void loadAll()}
                className="inline-flex items-center gap-1.5 rounded-xl border border-border px-2.5 py-1.5 text-[12px] text-muted hover:text-fg"
              >
                <RefreshCw size={13} /> Refresh
              </button>
            </div>
            <div className="grid gap-3 md:grid-cols-3">
              {oauth.map((acc) => (
                <div
                  key={acc.provider}
                  className="flex flex-col justify-between rounded-xl border border-border bg-surface-2/60 p-3.5"
                >
                  <div className="space-y-1">
                    <div className="flex items-center justify-between">
                      <span className="text-[14px] font-semibold">{acc.label}</span>
                      {acc.connected ? (
                        <span className="inline-flex items-center gap-1 rounded-full bg-blue-600/20 px-2 py-0.5 text-[11px] font-medium text-[#3B82F6]">
                          <CheckCircle2 size={11} /> Connected
                        </span>
                      ) : (
                        <span className="text-[11px] text-muted">Not linked</span>
                      )}
                    </div>
                    <p className="text-[12px] text-muted">{acc.client_hint}</p>
                  </div>
                  <div className="mt-3 space-y-2">
                    <input
                      type="password"
                      value={sessionDraft[acc.provider] ?? ""}
                      onChange={(e) =>
                        setSessionDraft((p) => ({ ...p, [acc.provider]: e.target.value }))
                      }
                      placeholder="Paste session token…"
                      className="w-full rounded-lg border border-border bg-surface px-2.5 py-1.5 text-[12.5px] outline-none focus:border-[#2563EB]"
                    />
                    <div className="flex gap-2">
                      <button
                        type="button"
                        disabled={busy === `oauth:${acc.provider}`}
                        onClick={() => void handleStartOAuth(acc.provider)}
                        className="inline-flex flex-1 items-center justify-center gap-1.5 rounded-lg bg-[#2563EB] px-2.5 py-1.5 text-[12px] font-medium text-white hover:bg-[#3B82F6]"
                      >
                        <Link2 size={12} /> OAuth Login
                      </button>
                      <button
                        type="button"
                        disabled={busy === `sess:${acc.provider}`}
                        onClick={() => void handleConnectSession(acc.provider)}
                        className="rounded-lg border border-border px-2.5 py-1.5 text-[12px] font-medium hover:bg-surface"
                      >
                        Save
                      </button>
                      {acc.connected && (
                        <button
                          type="button"
                          onClick={() => void handleDisconnectOAuth(acc.provider)}
                          className="rounded-lg border border-border px-2 py-1.5 text-[12px] text-muted hover:text-rose-400"
                          title="Disconnect"
                        >
                          <Trash2 size={13} />
                        </button>
                      )}
                    </div>
                  </div>
                </div>
              ))}
            </div>
          </div>

          <div className="rounded-2xl border border-border bg-surface p-4">
            <div className="mb-3 flex items-center justify-between">
              <div>
                <h3 className="text-[15px] font-semibold">API Keys (Strict Model Gating)</h3>
                <p className="text-[12.5px] text-muted">
                  Only models from configured & validated keys appear in dropdowns ({unlocked.length}{" "}
                  unlocked).
                </p>
              </div>
              <span className="rounded-full bg-blue-600/15 px-2.5 py-1 text-[11px] font-medium text-[#3B82F6]">
                {unlocked.length} Active Models
              </span>
            </div>
            <div className="grid gap-2.5 md:grid-cols-2">
              {keys.map((k) => (
                <div
                  key={k.provider}
                  className="flex flex-col gap-2 rounded-xl border border-border bg-surface-2/60 p-3"
                >
                  <div className="flex items-center justify-between">
                    <span className="text-[13.5px] font-semibold">{k.label}</span>
                    {k.configured ? (
                      <span className="inline-flex items-center gap-1 rounded-full bg-emerald-500/15 px-2 py-0.5 text-[11px] font-medium text-emerald-400">
                        <CheckCircle2 size={11} /> Validated · {k.api_key_masked}
                      </span>
                    ) : (
                      <span className="text-[11px] text-muted">Hidden until added</span>
                    )}
                  </div>
                  <div className="flex gap-2">
                    <input
                      type="password"
                      value={draftKeys[k.provider] ?? ""}
                      onChange={(e) =>
                        setDraftKeys((prev) => ({ ...prev, [k.provider]: e.target.value }))
                      }
                      placeholder={
                        k.provider === "ollama"
                          ? "Enter 'local' to enable Ollama"
                          : `Enter ${k.label} API key…`
                      }
                      className="min-w-0 flex-1 rounded-lg border border-border bg-surface px-2.5 py-1.5 text-[12.5px] outline-none focus:border-[#2563EB]"
                    />
                    <button
                      type="button"
                      disabled={busy === `key:${k.provider}`}
                      onClick={() => void handleSaveKey(k.provider)}
                      className="rounded-lg bg-[#2563EB] px-3 py-1.5 text-[12px] font-medium text-white hover:bg-[#3B82F6]"
                    >
                      Validate
                    </button>
                    {k.configured && (
                      <button
                        type="button"
                        disabled={busy === `del:${k.provider}`}
                        onClick={() => void handleDeleteKey(k.provider)}
                        className="rounded-lg border border-border px-2.5 py-1.5 text-muted hover:text-rose-400"
                        title={`Remove ${k.label} key`}
                      >
                        <Trash2 size={13} />
                      </button>
                    )}
                  </div>
                </div>
              ))}
            </div>
          </div>
        </div>
      )}

      {tab === "roles" && (
        <div className="space-y-4">
          <div className="grid gap-3 md:grid-cols-2">
            {roles.map((role) => {
              const Icon = ROLE_ICONS[role.role_id] ?? Bot;
              const current =
                role.assigned_provider && role.assigned_model_id
                  ? `${role.assigned_provider}::${role.assigned_model_id}`
                  : "";
              return (
                <div
                  key={role.role_id}
                  className="rounded-2xl border border-border bg-surface p-4 shadow-sm"
                >
                  <div className="mb-2 flex items-start justify-between gap-2">
                    <div className="flex items-center gap-2.5">
                      <span className="flex h-9 w-9 items-center justify-center rounded-xl bg-blue-600/15 text-[#3B82F6]">
                        <Icon size={17} />
                      </span>
                      <div>
                        <h4 className="text-[14px] font-semibold">{role.name}</h4>
                        <p className="text-[12px] text-muted">{role.description}</p>
                      </div>
                    </div>
                    {role.requires_sentinel_approval && (
                      <span className="inline-flex shrink-0 items-center gap-1 rounded-full bg-amber-500/15 px-2 py-0.5 text-[10.5px] font-medium text-amber-400">
                        <ShieldCheck size={11} /> Guarded
                      </span>
                    )}
                  </div>
                  <select
                    value={current}
                    disabled={busy === `role:${role.role_id}` || unlocked.length === 0}
                    onChange={(e) => void handleAssignRole(role.role_id, e.target.value)}
                    className="mt-2 w-full rounded-xl border border-border bg-surface-2 px-3 py-2 text-[13px] outline-none focus:border-[#2563EB]"
                  >
                    <option value="">
                      {unlocked.length === 0
                        ? "No unlocked models — add an API key or account first"
                        : "Unassigned (select an unlocked model)"}
                    </option>
                    {unlocked.map((m) => (
                      <option
                        key={`${m.provider}::${m.model_id}`}
                        value={`${m.provider}::${m.model_id}`}
                      >
                        {m.provider_label} · {m.label} ({m.source})
                      </option>
                    ))}
                  </select>
                </div>
              );
            })}
          </div>

          <div className="rounded-2xl border border-border bg-surface p-4">
            <h4 className="mb-1 text-[14px] font-semibold">Test Intelligent Workflow Router</h4>
            <p className="mb-2.5 text-[12px] text-muted">
              Preview how a multi-step prompt routes across your 5 assigned role models.
            </p>
            <div className="flex gap-2">
              <input
                value={workflowPrompt}
                onChange={(e) => setWorkflowPrompt(e.target.value)}
                className="min-w-0 flex-1 rounded-xl border border-border bg-surface-2 px-3 py-2 text-[13px] outline-none focus:border-[#2563EB]"
              />
              <button
                type="button"
                disabled={busy === "plan"}
                onClick={() => void handlePlan()}
                className="inline-flex items-center gap-1.5 rounded-xl bg-[#2563EB] px-4 py-2 text-[13px] font-medium text-white hover:bg-[#3B82F6]"
              >
                <Sparkles size={14} /> Route
              </button>
            </div>
            {plan && (
              <div className="mt-3 space-y-2">
                {plan.steps.map((s) => (
                  <div
                    key={s.index}
                    className="flex items-center justify-between rounded-xl border border-border bg-surface-2/70 px-3 py-2 text-[12.5px]"
                  >
                    <div className="min-w-0">
                      <span className="font-semibold text-[#3B82F6]">
                        {s.index}. {s.role_name}
                      </span>{" "}
                      <span className="text-muted">→ {s.instruction}</span>
                    </div>
                    <span className="ml-3 shrink-0 rounded-lg bg-surface px-2 py-0.5 font-mono text-[11px]">
                      {s.assigned_model || "unassigned"}
                    </span>
                  </div>
                ))}
              </div>
            )}
          </div>
        </div>
      )}

      {tab === "performance" && (
        <div className="space-y-4">
          <div className="grid gap-4 lg:grid-cols-2">
            <div className="space-y-4 rounded-2xl border border-border bg-surface p-4">
              <div>
                <h3 className="text-[15px] font-semibold">Live Stream Tuning</h3>
                <p className="text-[12.5px] text-muted">
                  Adaptive diff-based JPEG streaming over WebSocket with SSE fallback.
                </p>
              </div>
              <div className="flex gap-2">
                {(["eco", "balanced", "ultra"] as const).map((preset) => (
                  <button
                    key={preset}
                    type="button"
                    onClick={() => void handleScreenUpdate({ speed_preset: preset })}
                    className={`flex-1 rounded-xl px-3 py-2 text-[12.5px] font-medium capitalize ${
                      screenCfg.speed_preset === preset
                        ? "bg-[#2563EB] text-white"
                        : "border border-border bg-surface-2 text-muted hover:text-fg"
                    }`}
                  >
                    {preset}
                  </button>
                ))}
              </div>
              <label className="block space-y-1">
                <div className="flex justify-between text-[12.5px]">
                  <span>Target Frame Rate</span>
                  <span className="font-mono text-[#3B82F6]">{screenCfg.fps} FPS</span>
                </div>
                <input
                  type="range"
                  min={1}
                  max={20}
                  value={screenCfg.fps}
                  onChange={(e) => void handleScreenUpdate({ fps: Number(e.target.value) })}
                  className="w-full accent-[#2563EB]"
                />
              </label>
              <label className="block space-y-1">
                <div className="flex justify-between text-[12.5px]">
                  <span>JPEG Quality</span>
                  <span className="font-mono text-[#3B82F6]">{screenCfg.jpeg_quality}%</span>
                </div>
                <input
                  type="range"
                  min={30}
                  max={95}
                  value={screenCfg.jpeg_quality}
                  onChange={(e) =>
                    void handleScreenUpdate({ jpeg_quality: Number(e.target.value) })
                  }
                  className="w-full accent-[#2563EB]"
                />
              </label>
              <div className="space-y-2 border-t border-border pt-3 text-[13px]">
                <label className="flex items-center justify-between">
                  <span>Require approval before desktop clicks</span>
                  <input
                    type="checkbox"
                    checked={screenCfg.require_approval_for_clicks}
                    onChange={(e) =>
                      void handleScreenUpdate({ require_approval_for_clicks: e.target.checked })
                    }
                    className="h-4 w-4 accent-[#2563EB]"
                  />
                </label>
                <label className="flex items-center justify-between">
                  <span>Require approval before shell commands</span>
                  <input
                    type="checkbox"
                    checked={screenCfg.require_approval_for_shell}
                    onChange={(e) =>
                      void handleScreenUpdate({ require_approval_for_shell: e.target.checked })
                    }
                    className="h-4 w-4 accent-[#2563EB]"
                  />
                </label>
              </div>
            </div>
            <LiveScreenCanvas />
          </div>
        </div>
      )}

      {tab === "cloud" && <GoogleDriveTab onToast={notify} />}

      {tab === "mascot" && (
        <div className="rounded-2xl border border-border bg-surface p-5">
          <div className="flex flex-wrap items-center gap-4">
            <img
              src={DRAGON}
              alt="Don't Care Mascot"
              className="h-20 w-20 rounded-2xl border border-[#2563EB]/40 object-cover shadow-md"
            />
            <div className="min-w-0 flex-1 space-y-1">
              <h3 className="text-[17px] font-bold">Don&apos;t Care Mascot</h3>
              <p className="text-[13px] text-muted">
                Your Don&apos;t Care AI companion powered by the dragon mascot artwork and 1/3 electric
                cobalt blue theme.
              </p>
            </div>
            <div className="flex gap-2">
              {(["dark", "light"] as const).map((mode) => (
                <button
                  key={mode}
                  type="button"
                  onClick={() => setThemeSetting(mode)}
                  className={`rounded-xl px-4 py-2 text-[13px] font-medium capitalize ${
                    theme === mode
                      ? "bg-[#2563EB] text-white"
                      : "border border-border bg-surface-2 text-muted hover:text-fg"
                  }`}
                >
                  {mode === "dark" ? "Obsidian Dark" : "Clean Pearl"}
                </button>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
});
