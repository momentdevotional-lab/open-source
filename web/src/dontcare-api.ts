/**
 * Typed client for Don't Care AI independent backend endpoints:
 * - /api/local-auth/* (local scrypt email+password, no external server)
 * - /api/keys/* & /api/models/unlocked (strict API-key-gated model discovery)
 * - /api/oauth/* (ChatGPT, Claude & Gemini web OAuth / session-token bridge)
 * - /api/agents/roles/* & /api/workflow/plan (5-slot workflow model assignment & router)
 * - /api/screen/* (async WebSocket/SSE live Linux screen & cursor streaming)
 * - /api/nvidia/* (NVIDIA NIM API orchestration with role-based fallback)
 */

const TOKEN_STORAGE_KEY = "dontcare_local_session_token";

export type WorkflowRoleId = "chat" | "coding" | "web_search" | "computer_use" | "automation";

export interface LocalUser {
  user_id: string;
  email: string;
  display_name: string;
  created_at: number;
  email_verified: false;
  local_only: true;
  sync_enabled: false;
  notice: string;
}

export interface ModelProfile {
  id: string;
  name: string;
  provider: string;
  model_id: string;
  api_base: string;
  has_api_key: boolean;
  api_key_masked: string;
  is_default: boolean;
  supports_tools: boolean;
  supports_reasoning: boolean;
  temperature: number | null;
  max_tokens: number | null;
}

export interface ProviderKeyEntry {
  provider: string;
  label: string;
  api_base: string;
  configured: boolean;
  validated: boolean;
  api_key_masked: string;
  status_message: string;
  updated_at: number;
}

export interface UnlockedModel {
  provider: string;
  provider_label: string;
  model_id: string;
  label: string;
  source: "api_key" | "oauth" | "api_key+oauth" | "profile";
  supports_tools: boolean;
  supports_vision: boolean;
  supports_reasoning: boolean;
}

export interface UnlockedModelsResponse {
  active_providers: string[];
  models: UnlockedModel[];
  count: number;
  strict_gating: boolean;
}

export interface OAuthAccountEntry {
  provider: "openai" | "anthropic" | "gemini";
  label: string;
  connected: boolean;
  auth_mode: "none" | "oauth_pkce" | "session_token";
  account_label: string;
  token_masked: string;
  client_hint: string;
  models: string[];
  pending: boolean;
  pending_url: string;
}

export interface AgentRoleConfig {
  role_id: WorkflowRoleId;
  name: string;
  description: string;
  model_profile_id: string | null;
  assigned_provider: string | null;
  assigned_model_id: string | null;
  system_instructions: string;
  allowed_tools: string[];
  requires_sentinel_approval: boolean;
  enabled: boolean;
  temperature: number;
  status: string;
  last_error: string | null;
}

export interface WorkflowPlanStep {
  index: number;
  role_id: WorkflowRoleId;
  role_name: string;
  instruction: string;
  assigned_model: string | null;
  assigned_provider: string | null;
  requires_sentinel_approval: boolean;
  status: string;
}

export interface WorkflowPlan {
  prompt: string;
  step_count: number;
  steps: WorkflowPlanStep[];
  warnings: string[];
  ready: boolean;
}

export interface ScreenStreamConfig {
  fps: number;
  jpeg_quality: number;
  max_width: number;
  speed_preset: "eco" | "balanced" | "ultra";
  require_approval_for_clicks: boolean;
  require_approval_for_shell: boolean;
}

export interface GDriveStatus {
  configured: boolean;
  client_id: string;
  client_secret_masked: string;
  redirect_uri: string;
  scope: string;
  connected: boolean;
  account_email: string;
  root_folder_name: string;
  root_folder_id: string;
  models_folder_id: string;
  auto_clean_local: boolean;
  quota: { limit_bytes: number; used_bytes: number; available_bytes: number };
  last_sync_at: number;
  last_sync_uploaded: number;
  last_sync_freed_bytes: number;
  pending_state: boolean;
}

export interface GDriveModelsResponse {
  local: Array<{ name: string; path: string; size_bytes: number }>;
  cloud: Array<{ id: string; name: string; size_bytes: number; modified_time: string }>;
}

export interface NvidiaModelEntry {
  id: string;
  label: string;
  recommended_roles: string[];
  supports_tools: boolean;
  supports_reasoning: boolean;
  context_window: number;
}

export interface NvidiaStatus {
  configured: boolean;
  api_key_masked: string;
  base_url: string;
  catalog: NvidiaModelEntry[];
  role_routes: Record<string, string[]>;
  notice: string;
}

export function getStoredSessionToken(): string | null {
  try {
    return localStorage.getItem(TOKEN_STORAGE_KEY);
  } catch {
    return null;
  }
}

export function setStoredSessionToken(token: string | null): void {
  try {
    if (token) localStorage.setItem(TOKEN_STORAGE_KEY, token);
    else localStorage.removeItem(TOKEN_STORAGE_KEY);
  } catch {
    // ignore storage errors
  }
}

async function dcFetch<T>(path: string, init: RequestInit = {}): Promise<T> {
  const token = getStoredSessionToken();
  const headers: Record<string, string> = {
    "Content-Type": "application/json",
    ...(init.headers as Record<string, string> | undefined),
  };
  if (token) headers["Authorization"] = `Bearer ${token}`;
  const res = await fetch(path, { ...init, headers });
  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    const detail =
      typeof data?.detail === "string"
        ? data.detail
        : JSON.stringify(data?.detail || res.statusText);
    throw new Error(detail);
  }
  return data as T;
}

export const dontCareApi = {
  authStatus: () =>
    dcFetch<{
      app_name: string;
      local_only: boolean;
      sync_enabled: boolean;
      email_verification: boolean;
      has_accounts: boolean;
      notice: string;
      max_model_profiles: number;
    }>("/api/local-auth/status"),

  register: async (email: string, password: string, display_name?: string) => {
    const res = await dcFetch<{ token: string; expires_at: number; user: LocalUser }>(
      "/api/local-auth/register",
      { method: "POST", body: JSON.stringify({ email, password, display_name }) },
    );
    setStoredSessionToken(res.token);
    return res;
  },

  login: async (email: string, password: string) => {
    const res = await dcFetch<{ token: string; expires_at: number; user: LocalUser }>(
      "/api/local-auth/login",
      { method: "POST", body: JSON.stringify({ email, password }) },
    );
    setStoredSessionToken(res.token);
    return res;
  },

  logout: async () => {
    await dcFetch<{ ok: boolean }>("/api/local-auth/logout", { method: "POST" }).catch(() => ({
      ok: true,
    }));
    setStoredSessionToken(null);
  },

  me: () => dcFetch<LocalUser>("/api/local-auth/me"),

  deleteAccount: async (password: string) => {
    const res = await dcFetch<{ ok: boolean; deleted: boolean }>("/api/local-auth/account", {
      method: "DELETE",
      body: JSON.stringify({ password }),
    });
    setStoredSessionToken(null);
    return res;
  },

  // Strict API-key-gated discovery
  listKeys: () => dcFetch<{ keys: ProviderKeyEntry[]; notice: string }>("/api/keys"),

  saveKey: (provider: string, api_key: string, api_base = "") =>
    dcFetch<{ key: ProviderKeyEntry; unlocked: UnlockedModelsResponse }>(
      `/api/keys/${encodeURIComponent(provider)}`,
      { method: "PUT", body: JSON.stringify({ api_key, api_base }) },
    ),

  deleteKey: (provider: string) =>
    dcFetch<{ ok: boolean; unlocked: UnlockedModelsResponse }>(
      `/api/keys/${encodeURIComponent(provider)}`,
      { method: "DELETE" },
    ),

  unlockedModels: () => dcFetch<UnlockedModelsResponse>("/api/models/unlocked"),

  // OAuth / session bridges (ChatGPT, Claude, Gemini)
  oauthAccounts: () => dcFetch<{ accounts: OAuthAccountEntry[] }>("/api/oauth/accounts"),

  oauthStartLogin: (provider: string, redirect_uri?: string) =>
    dcFetch<{ provider: string; label: string; url: string; state: string; redirect_uri: string }>(
      `/api/oauth/${encodeURIComponent(provider)}/login`,
      { method: "POST", body: JSON.stringify(redirect_uri ? { redirect_uri } : {}) },
    ),

  oauthConnectSession: (provider: string, session_token: string, account_label = "") =>
    dcFetch<{ account: OAuthAccountEntry; unlocked: UnlockedModelsResponse }>(
      `/api/oauth/${encodeURIComponent(provider)}/session`,
      { method: "POST", body: JSON.stringify({ session_token, account_label }) },
    ),

  oauthDisconnect: (provider: string) =>
    dcFetch<{ account: OAuthAccountEntry; unlocked: UnlockedModelsResponse }>(
      `/api/oauth/${encodeURIComponent(provider)}/disconnect`,
      { method: "POST" },
    ),

  // Legacy model profiles
  listProfiles: () =>
    dcFetch<{ profiles: ModelProfile[]; count: number; max_profiles: number; notice: string }>(
      "/api/models/profiles",
    ),

  createProfile: (payload: {
    name: string;
    provider: string;
    model_id: string;
    api_base?: string;
    api_key?: string;
    is_default?: boolean;
    supports_tools?: boolean;
    supports_reasoning?: boolean;
  }) =>
    dcFetch<{ profile: ModelProfile; notice: string }>("/api/models/profiles", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  deleteProfile: (id: string) =>
    dcFetch<{ ok: boolean }>(`/api/models/profiles/${encodeURIComponent(id)}`, {
      method: "DELETE",
    }),

  setDefaultProfile: (id: string) =>
    dcFetch<{ profile: ModelProfile }>(`/api/models/profiles/${encodeURIComponent(id)}/default`, {
      method: "POST",
    }),

  // 5-Slot Workflow Role Assignment & Planner
  listRoles: () => dcFetch<{ roles: AgentRoleConfig[]; count: number }>("/api/agents/roles"),

  updateRole: (
    roleId: string,
    updates: Partial<
      Pick<
        AgentRoleConfig,
        | "model_profile_id"
        | "assigned_provider"
        | "assigned_model_id"
        | "system_instructions"
        | "enabled"
        | "temperature"
      >
    >,
  ) =>
    dcFetch<{ role: AgentRoleConfig }>(`/api/agents/roles/${encodeURIComponent(roleId)}`, {
      method: "PUT",
      body: JSON.stringify(updates),
    }),

  resetRoles: () =>
    dcFetch<{ roles: AgentRoleConfig[] }>("/api/agents/roles/reset", { method: "POST" }),

  planWorkflow: (prompt: string) =>
    dcFetch<WorkflowPlan>("/api/workflow/plan", {
      method: "POST",
      body: JSON.stringify({ prompt }),
    }),

  // Live Linux Agent Screen Streaming config
  getScreenConfig: () => dcFetch<ScreenStreamConfig>("/api/screen/config"),

  updateScreenConfig: (updates: Partial<ScreenStreamConfig>) =>
    dcFetch<ScreenStreamConfig>("/api/screen/config", {
      method: "PUT",
      body: JSON.stringify(updates),
    }),


  // Google Drive Cloud Storage Sync & .gguf Model Vault
  gdriveStatus: () => dcFetch<GDriveStatus>("/api/gdrive/status"),

  gdriveSaveCredentials: (payload: {
    client_id?: string;
    client_secret?: string;
    redirect_uri?: string;
    credentials_json?: string;
  }) =>
    dcFetch<GDriveStatus>("/api/gdrive/credentials", {
      method: "PUT",
      body: JSON.stringify(payload),
    }),

  gdriveStartOAuth: (redirect_uri?: string) =>
    dcFetch<{ auth_url: string; state: string; redirect_uri: string; scope: string }>(
      "/api/gdrive/oauth/start",
      { method: "POST", body: JSON.stringify(redirect_uri ? { redirect_uri } : {}) },
    ),

  gdriveExchangeCode: (code: string, state = "", redirect_uri?: string) =>
    dcFetch<GDriveStatus>("/api/gdrive/oauth/exchange", {
      method: "POST",
      body: JSON.stringify({ code, state, redirect_uri }),
    }),

  gdriveDisconnect: () => dcFetch<GDriveStatus>("/api/gdrive/disconnect", { method: "POST" }),

  gdriveUpdateSettings: (auto_clean_local: boolean) =>
    dcFetch<GDriveStatus>("/api/gdrive/settings", {
      method: "PUT",
      body: JSON.stringify({ auto_clean_local }),
    }),

  gdriveSync: () =>
    dcFetch<{
      uploaded_count: number;
      deleted_count: number;
      freed_bytes: number;
      synced_at: number;
    }>("/api/gdrive/sync", { method: "POST" }),

  gdriveModels: () => dcFetch<GDriveModelsResponse>("/api/gdrive/models"),

  gdriveOffloadModel: (local_path: string) =>
    dcFetch<{ id: string; name: string; size: number; verified: boolean }>(
      "/api/gdrive/models/offload",
      { method: "POST", body: JSON.stringify({ local_path }) },
    ),

  gdriveDownloadModel: (file_id: string, filename: string) =>
    dcFetch<{ name: string; path: string; size_bytes: number }>("/api/gdrive/models/download", {
      method: "POST",
      body: JSON.stringify({ file_id, filename }),
    }),

  // NVIDIA orchestration
  nvidiaStatus: () => dcFetch<NvidiaStatus>("/api/nvidia/status"),

  nvidiaConfigure: (api_key: string, base_url = "https://integrate.api.nvidia.com/v1") =>
    dcFetch<NvidiaStatus>("/api/nvidia/config", {
      method: "PUT",
      body: JSON.stringify({ api_key, base_url }),
    }),

  nvidiaUpdateRoute: (roleId: string, model_ids: string[]) =>
    dcFetch<{ role_id: string; route: string[] }>(
      `/api/nvidia/routes/${encodeURIComponent(roleId)}`,
      {
        method: "PUT",
        body: JSON.stringify({ model_ids }),
      },
    ),
};
