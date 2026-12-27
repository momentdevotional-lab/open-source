/**
 * Internal token allowance / billing UI removed in DON'T CARE.
 * External model providers' own quotas and billing apply directly via your API keys.
 */
export function AllowanceWays() {
  return (
    <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-sm text-slate-600">
      DON&apos;T CARE has no internal token allowance, balance, or subscription system. Configure
      your own provider API keys (including Qwen, OpenAI, Anthropic, Gemini, NVIDIA NIM, or local
      Ollama/vLLM) in Models. External provider limits and billing remain controlled by each
      provider.
    </div>
  );
}
export default AllowanceWays;
