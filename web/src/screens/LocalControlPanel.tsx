import { useEffect, useState } from "react";
import {
  Bot,
  Cpu,
  KeyRound,
  LogOut,
  Plus,
  ShieldCheck,
  Sparkles,
  Trash2,
} from "lucide-react";
import {
  dontCareApi,
  type AgentRoleConfig,
  type LocalUser,
  type ModelProfile,
  type NvidiaStatus,
} from "../dontcare-api";
import { BrandMark } from "../components/BrandMark";

type PanelTab = "models" | "agents" | "nvidia" | "account";

const PROVIDERS = [
  { id: "nvidia", label: "NVIDIA NIM", base: "https://integrate.api.nvidia.com/v1" },
  { id: "bailian", label: "Alibaba Cloud Bailian (Qwen)", base: "https://dashscope.aliyuncs.com/compatible-mode/v1" },
  { id: "openai", label: "OpenAI", base: "https://api.openai.com/v1" },
  { id: "anthropic", label: "Anthropic Claude", base: "https://api.anthropic.com" },
  { id: "gemini", label: "Google Gemini", base: "https://generativelanguage.googleapis.com/v1beta/openai" },
  { id: "deepseek", label: "DeepSeek", base: "https://api.deepseek.com/v1" },
  { id: "groq", label: "Groq", base: "https://api.groq.com/openai/v1" },
  { id: "openrouter", label: "OpenRouter", base: "https://openrouter.ai/api/v1" },
  { id: "ollama", label: "Ollama (Local)", base: "http://127.0.0.1:11434/v1" },
  { id: "custom", label: "Custom OpenAI-Compatible", base: "" },
];

export function LocalControlPanel() {
  const [tab, setTab] = useState<PanelTab>("models");
  const [user, setUser] = useState<LocalUser | null>(null);
  const [profiles, setProfiles] = useState<ModelProfile[]>([]);
  const [maxProfiles, setMaxProfiles] = useState(10);
  const [roles, setRoles] = useState<AgentRoleConfig[]>([]);
  const [nvidia, setNvidia] = useState<NvidiaStatus | null>(null);
  const [notice, setNotice] = useState<string>("");
  const [error, setError] = useState<string>("");

  // Auth form
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [authMode, setAuthMode] = useState<"login" | "register">("register");

  // New profile form
  const [pName, setPName] = useState("");
  const [pProvider, setPProvider] = useState("nvidia");
  const [pModelId, setPModelId] = useState("meta/llama-3.3-70b-instruct");
  const [pApiBase, setPApiBase] = useState("https://integrate.api.nvidia.com/v1");
  const [pApiKey, setPApiKey] = useState("");

  // NVIDIA key
  const [nvKey, setNvKey] = useState("");

  async function refreshAll() {
    try {
      const me = await dontCareApi.me();
      setUser(me);
      const [mp, ar, nv] = await Promise.all([
        dontCareApi.listProfiles(),
        dontCareApi.listRoles(),
        dontCareApi.nvidiaStatus(),
      ]);
      setProfiles(mp.profiles);
      setMaxProfiles(mp.max_profiles);
      setRoles(ar.roles);
      setNvidia(nv);
    } catch {
      setUser(null);
    }
  }

  useEffect(() => {
    void refreshAll();
  }, []);

  async function handleAuth(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setNotice("");
    try {
      if (authMode === "register") {
        await dontCareApi.register(email, password);
        setNotice("Local account created on this device.");
      } else {
        await dontCareApi.login(email, password);
        setNotice("Signed in locally.");
      }
      setPassword("");
      await refreshAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Authentication failed");
    }
  }

  async function handleAddProfile(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setNotice("");
    try {
      await dontCareApi.createProfile({
        name: pName || pModelId,
        provider: pProvider,
        model_id: pModelId,
        api_base: pApiBase,
        api_key: pApiKey,
      });
      setPName("");
      setPApiKey("");
      setNotice("Model profile saved.");
      await refreshAll();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save profile");
    }
  }

  async function handleSaveNvidiaKey(e: React.FormEvent) {
    e.preventDefault();
    setError("");
    setNotice("");
    try {
      const status = await dontCareApi.nvidiaConfigure(nvKey);
      setNvidia(status);
      setNvKey("");
      setNotice("NVIDIA NIM API key updated.");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not update NVIDIA key");
    }
  }

  if (!user) {
    return (
      <div className="mx-auto max-w-md rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
        <div className="mb-4 flex items-center gap-3">
          <BrandMark size={48} />
          <div>
            <h2 className="text-lg font-semibold text-slate-900">DON&apos;T CARE Local Account</h2>
            <p className="text-xs text-slate-500">On-device only · No external account server</p>
          </div>
        </div>
        <div className="mb-4 rounded-xl border border-indigo-100 bg-indigo-50/70 p-3 text-xs text-indigo-900">
          Your email address is used strictly as a <strong>local identifier</strong> on this device.
          It is <strong>not email-verified</strong> and does not sync across devices.
        </div>
        {error && <p className="mb-3 rounded-lg bg-red-50 p-2.5 text-xs text-red-700">{error}</p>}
        <form onSubmit={handleAuth} className="space-y-3">
          <input
            type="email"
            required
            placeholder="you@local.device"
            value={email}
            onChange={(e) => setEmail(e.target.value)}
            className="w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm text-slate-900 outline-none focus:border-indigo-500"
          />
          <input
            type="password"
            required
            minLength={8}
            placeholder="Password (min 8 chars)"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
            className="w-full rounded-xl border border-slate-200 bg-white px-3 py-2 text-sm text-slate-900 outline-none focus:border-indigo-500"
          />
          <button
            type="submit"
            className="w-full rounded-xl bg-indigo-600 px-4 py-2 text-sm font-medium text-white transition hover:bg-indigo-700"
          >
            {authMode === "register" ? "Create Local Account" : "Sign In Locally"}
          </button>
        </form>
        <button
          type="button"
          onClick={() => setAuthMode(authMode === "register" ? "login" : "register")}
          className="mt-3 w-full text-center text-xs text-indigo-600 hover:underline"
        >
          {authMode === "register" ? "Already have a local account? Sign in" : "Need a local account? Create one"}
        </button>
      </div>
    );
  }

  return (
    <div className="mx-auto max-w-4xl space-y-5 rounded-2xl border border-slate-200 bg-white p-6 shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 pb-4">
        <div className="flex items-center gap-3">
          <BrandMark size={40} />
          <div>
            <h1 className="text-base font-semibold text-slate-900">DON&apos;T CARE Control Panel</h1>
            <p className="text-xs text-slate-500">
              Local ID: {user.email} · Unverified local identifier · No cross-device sync
            </p>
          </div>
        </div>
        <div className="flex items-center gap-2">
          {(["models", "agents", "nvidia", "account"] as PanelTab[]).map((t) => (
            <button
              key={t}
              onClick={() => setTab(t)}
              className={`rounded-lg px-3 py-1.5 text-xs font-medium capitalize transition ${
                tab === t
                  ? "bg-indigo-50 text-indigo-700 ring-1 ring-indigo-200"
                  : "text-slate-600 hover:bg-slate-100"
              }`}
            >
              {t === "models" && <Cpu className="mr-1 inline h-3.5 w-3.5" />}
              {t === "agents" && <Bot className="mr-1 inline h-3.5 w-3.5" />}
              {t === "nvidia" && <Sparkles className="mr-1 inline h-3.5 w-3.5" />}
              {t === "account" && <ShieldCheck className="mr-1 inline h-3.5 w-3.5" />}
              {t}
            </button>
          ))}
        </div>
      </div>

      {error && <p className="rounded-lg bg-red-50 p-2.5 text-xs text-red-700">{error}</p>}
      {notice && <p className="rounded-lg bg-emerald-50 p-2.5 text-xs text-emerald-700">{notice}</p>}

      {tab === "models" && (
        <div className="space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-900">
              Model Profiles ({profiles.length}/{maxProfiles})
            </h2>
            <span className="text-xs text-slate-500">Provider limits & billing apply directly</span>
          </div>

          <div className="grid gap-2 sm:grid-cols-2">
            {profiles.map((p) => (
              <div
                key={p.id}
                className="flex items-center justify-between rounded-xl border border-slate-200 bg-slate-50/70 p-3"
              >
                <div className="min-w-0">
                  <div className="flex items-center gap-2">
                    <span className="truncate text-sm font-medium text-slate-900">{p.name}</span>
                    {p.is_default && (
                      <span className="rounded bg-indigo-100 px-1.5 py-0.5 text-[10px] font-medium text-indigo-700">
                        Default
                      </span>
                    )}
                  </div>
                  <p className="truncate text-xs text-slate-500">
                    {p.provider} · {p.model_id}
                  </p>
                  <p className="text-[11px] text-slate-400">
                    Key: {p.has_api_key ? p.api_key_masked : "Not set"}
                  </p>
                </div>
                <button
                  onClick={() => void dontCareApi.deleteProfile(p.id).then(refreshAll)}
                  className="rounded-lg p-1.5 text-slate-400 hover:bg-red-50 hover:text-red-600"
                  title="Remove profile"
                >
                  <Trash2 className="h-4 w-4" />
                </button>
              </div>
            ))}
          </div>

          {profiles.length < maxProfiles && (
            <form onSubmit={handleAddProfile} className="grid gap-2 rounded-xl border border-slate-200 p-4 sm:grid-cols-2">
              <input
                placeholder="Profile name (e.g. Qwen Coder)"
                value={pName}
                onChange={(e) => setPName(e.target.value)}
                className="rounded-lg border border-slate-200 px-3 py-2 text-xs outline-none focus:border-indigo-500"
              />
              <select
                value={pProvider}
                onChange={(e) => {
                  const next = e.target.value;
                  setPProvider(next);
                  const found = PROVIDERS.find((x) => x.id === next);
                  if (found) setPApiBase(found.base);
                }}
                className="rounded-lg border border-slate-200 px-3 py-2 text-xs outline-none focus:border-indigo-500"
              >
                {PROVIDERS.map((pr) => (
                  <option key={pr.id} value={pr.id}>{pr.label}</option>
                ))}
              </select>
              <input
                required
                placeholder="Model ID (e.g. qwen/qwen2.5-coder-32b-instruct)"
                value={pModelId}
                onChange={(e) => setPModelId(e.target.value)}
                className="rounded-lg border border-slate-200 px-3 py-2 text-xs outline-none focus:border-indigo-500"
              />
              <input
                placeholder="API Endpoint URL"
                value={pApiBase}
                onChange={(e) => setPApiBase(e.target.value)}
                className="rounded-lg border border-slate-200 px-3 py-2 text-xs outline-none focus:border-indigo-500"
              />
              <input
                type="password"
                placeholder="API Key (stored locally, masked in UI)"
                value={pApiKey}
                onChange={(e) => setPApiKey(e.target.value)}
                className="rounded-lg border border-slate-200 px-3 py-2 text-xs outline-none focus:border-indigo-500"
              />
              <button
                type="submit"
                className="inline-flex items-center justify-center gap-1.5 rounded-lg bg-indigo-600 px-3 py-2 text-xs font-medium text-white hover:bg-indigo-700"
              >
                <Plus className="h-3.5 w-3.5" /> Add Model Profile
              </button>
            </form>
          )}
        </div>
      )}

      {tab === "agents" && (
        <div className="space-y-3">
          <div className="flex items-center justify-between">
            <h2 className="text-sm font-semibold text-slate-900">Five Specialized Agent Roles</h2>
            <button
              onClick={() => void dontCareApi.resetRoles().then(refreshAll)}
              className="text-xs text-indigo-600 hover:underline"
            >
              Reset defaults
            </button>
          </div>
          {roles.map((r) => (
            <div key={r.role_id} className="rounded-xl border border-slate-200 bg-slate-50/50 p-4">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <h3 className="text-sm font-medium text-slate-900">{r.name}</h3>
                  <p className="text-xs text-slate-500">{r.description}</p>
                </div>
                <select
                  value={r.model_profile_id || ""}
                  onChange={(e) =>
                    void dontCareApi
                      .updateRole(r.role_id, { model_profile_id: e.target.value || null })
                      .then(refreshAll)
                  }
                  className="rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs outline-none focus:border-indigo-500"
                >
                  <option value="">Use default profile</option>
                  {profiles.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name} ({p.provider})
                    </option>
                  ))}
                </select>
              </div>
              <div className="mt-2 flex flex-wrap gap-1.5">
                {r.allowed_tools.map((tool) => (
                  <span key={tool} className="rounded-md bg-white px-2 py-0.5 text-[10px] text-slate-600 ring-1 ring-slate-200">
                    {tool}
                  </span>
                ))}
                {r.requires_sentinel_approval && (
                  <span className="rounded-md bg-amber-50 px-2 py-0.5 text-[10px] font-medium text-amber-800 ring-1 ring-amber-200">
                    Sentinel approval required
                  </span>
                )}
              </div>
            </div>
          ))}
        </div>
      )}

      {tab === "nvidia" && nvidia && (
        <div className="space-y-4">
          <div className="rounded-xl border border-cyan-100 bg-cyan-50/60 p-3 text-xs text-slate-700">
            <strong>NVIDIA NIM Orchestration:</strong> Route each of the 5 agent roles across an
            ordered fallback chain of NVIDIA NIM models ({nvidia.base_url}). {nvidia.notice}
          </div>
          <form onSubmit={handleSaveNvidiaKey} className="flex gap-2">
            <input
              type="password"
              placeholder={nvidia.configured ? `Current key: ${nvidia.api_key_masked}` : "Paste nvapi-... key"}
              value={nvKey}
              onChange={(e) => setNvKey(e.target.value)}
              className="flex-1 rounded-lg border border-slate-200 px-3 py-2 text-xs outline-none focus:border-indigo-500"
            />
            <button
              type="submit"
              className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3 py-2 text-xs font-medium text-white hover:bg-slate-800"
            >
              <KeyRound className="h-3.5 w-3.5" /> Save Key
            </button>
          </form>
          <div className="space-y-2">
            {Object.entries(nvidia.role_routes).map(([roleId, chain]) => (
              <div key={roleId} className="rounded-lg border border-slate-200 p-3 text-xs">
                <span className="font-medium text-slate-800">{roleId}:</span>{" "}
                <span className="text-slate-600">{chain.join(" -> ")}</span>
              </div>
            ))}
          </div>
        </div>
      )}

      {tab === "account" && (
        <div className="space-y-3 text-xs text-slate-600">
          <div className="rounded-xl border border-slate-200 bg-slate-50 p-4">
            <p className="font-medium text-slate-900">{user.email}</p>
            <p className="mt-1">{user.notice}</p>
          </div>
          <div className="flex gap-2">
            <button
              onClick={() => void dontCareApi.logout().then(() => setUser(null))}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-50"
            >
              <LogOut className="h-3.5 w-3.5" /> Sign Out
            </button>
          </div>
        </div>
      )}
    </div>
  );
}
export default LocalControlPanel;
