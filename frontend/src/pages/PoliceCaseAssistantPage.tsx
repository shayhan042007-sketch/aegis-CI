import React, { useCallback, useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";
import { ArrowLeft, Bot, ExternalLink, Plus, Send, ShieldCheck } from "lucide-react";
import {
  ApiError,
  apiRequest,
  AssistantConversationDetailData,
  AssistantConversationSummaryData,
} from "../api/client";
import {
  CaseProgressTracker,
  ErrorAlert,
  PageHeader,
} from "../components/UiPrimitives";
import { PortalLayout } from "../layouts/PortalLayout";

const SUGGESTED_QUESTIONS = [
  "What are the strongest entity connections?",
  "Which conclusions are currently blocked or fragile?",
  "What evidence should we request next?",
  "Explain the CGNAT attribution limitation.",
  "Which phone numbers have possible identity reassignment?",
  "Summarise the current investigation findings.",
];

export function PoliceCaseAssistantPage() {
  const { id } = useParams<{ id: string }>();
  const [conversations, setConversations] = useState<AssistantConversationSummaryData[]>([]);
  const [activeConv, setActiveConv] = useState<AssistantConversationDetailData | null>(null);
  const [question, setQuestion] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadConversations = useCallback(async () => {
    if (!id) return;
    const list = await apiRequest<AssistantConversationSummaryData[]>(
      `/police/cases/${id}/assistant/conversations`
    );
    setConversations(list);
    if (list.length > 0 && !activeConv) {
      const detail = await apiRequest<AssistantConversationDetailData>(
        `/police/cases/${id}/assistant/conversations/${list[0].id}`
      );
      setActiveConv(detail);
    }
  }, [id, activeConv]);

  useEffect(() => {
    void loadConversations();
  }, [loadConversations]);

  const handleNewConversation = async () => {
    if (!id) return;
    setError(null);
    const created = await apiRequest<AssistantConversationDetailData>(
      `/police/cases/${id}/assistant/conversations`,
      {
        method: "POST",
        body: JSON.stringify({ title: "New Investigation Session" }),
      }
    );
    setActiveConv(created);
    await loadConversations();
  };

  const handleSelectConversation = async (convId: string) => {
    if (!id) return;
    const detail = await apiRequest<AssistantConversationDetailData>(
      `/police/cases/${id}/assistant/conversations/${convId}`
    );
    setActiveConv(detail);
  };

  const submitQuestion = async (text: string) => {
    if (!id || !text.trim()) return;
    setSending(true);
    setError(null);
    try {
      let convId = activeConv?.id;
      if (!convId) {
        const created = await apiRequest<AssistantConversationDetailData>(
          `/police/cases/${id}/assistant/conversations`,
          {
            method: "POST",
            body: JSON.stringify({ title: text.trim().slice(0, 80) }),
          }
        );
        convId = created.id;
      }

      await apiRequest(`/police/cases/${id}/assistant/conversations/${convId}/ask`, {
        method: "POST",
        body: JSON.stringify({ question: text }),
      });

      setQuestion("");
      const updated = await apiRequest<AssistantConversationDetailData>(
        `/police/cases/${id}/assistant/conversations/${convId}`
      );
      setActiveConv(updated);
      await loadConversations();
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Failed to query assistant.");
    } finally {
      setSending(false);
    }
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    void submitQuestion(question);
  };

  return (
    <PortalLayout
      portalTitle="AI Investigation Assistant"
      portalSubtitle="Deterministic, APCI-Verified & Evidence-Grounded (Offline Mode)"
    >
      <div className="space-y-6">
        <PageHeader
          title="AI Investigation Assistant"
          description="Ask plain-English questions about entities, gaps, CGNAT limitations, or fragile claims. All answers are grounded in verified case records."
          actions={
            <>
              <Link
                to={`/police/cases/${id}`}
                className="inline-flex items-center gap-1.5 rounded-xl border border-[#DCE6E0] bg-white px-3.5 py-2 text-xs font-semibold text-ink-900 hover:bg-forest-50"
              >
                <ArrowLeft className="h-3.5 w-3.5" />
                Back to Case
              </Link>
              <Link
                to={`/police/cases/${id}/intelligence`}
                className="inline-flex items-center gap-1 rounded-xl border border-[#DCE6E0] bg-white px-3 py-2 text-xs font-semibold text-forest-700 hover:bg-forest-50"
              >
                Intelligence <ExternalLink className="h-3 w-3" />
              </Link>
              <Link
                to={`/police/cases/${id}/apci`}
                className="inline-flex items-center gap-1 rounded-xl border border-[#DCE6E0] bg-white px-3 py-2 text-xs font-semibold text-forest-700 hover:bg-forest-50"
              >
                APCI Claims <ExternalLink className="h-3 w-3" />
              </Link>
            </>
          }
        />

        {id && <CaseProgressTracker caseId={id} activeStep="assistant" />}

        {error && <ErrorAlert message={error} />}

        <div className="grid gap-5 lg:grid-cols-4">
          {/* Conversation Sidebar */}
          <aside className="space-y-3 rounded-2xl border border-[#DCE6E0] bg-white p-4 shadow-card">
            <button
              type="button"
              onClick={handleNewConversation}
              className="inline-flex w-full items-center justify-center gap-1.5 rounded-xl bg-forest-700 px-3 py-2.5 text-xs font-semibold text-white hover:bg-forest-900"
            >
              <Plus className="h-3.5 w-3.5" />
              New Conversation
            </button>
            <div className="space-y-1.5">
              {conversations.map((c) => (
                <button
                  key={c.id}
                  type="button"
                  onClick={() => handleSelectConversation(c.id)}
                  className={`w-full rounded-xl border px-3 py-2.5 text-left text-xs transition ${
                    activeConv?.id === c.id
                      ? "border-forest-700 bg-forest-100 text-forest-900 font-semibold"
                      : "border-[#DCE6E0] bg-forest-50/60 text-ink-700 hover:border-forest-500/50"
                  }`}
                >
                  <div className="truncate">{c.title}</div>
                  <div className="mt-0.5 text-[10px] text-ink-500">
                    {new Date(c.updated_at).toLocaleString()}
                  </div>
                </button>
              ))}
            </div>
          </aside>

          {/* Main Chat Interface */}
          <section className="flex flex-col justify-between rounded-2xl border border-[#DCE6E0] bg-white p-5 shadow-card lg:col-span-3">
            <div className="mb-4 max-h-[520px] space-y-4 overflow-y-auto pr-1">
              {!activeConv || activeConv.messages.length === 0 ? (
                <div className="rounded-2xl border border-dashed border-[#C7D8CE] bg-forest-50/60 p-8 text-center">
                  <Bot className="mx-auto mb-2.5 h-9 w-9 text-forest-700" />
                  <p className="text-sm font-bold text-ink-900">
                    Case-Scoped Deterministic Investigation Assistant
                  </p>
                  <p className="mx-auto mt-1 max-w-lg text-xs text-ink-500">
                    Every answer is grounded in parsed evidence, Intelligence Engine results, and
                    APCI Semantic Ceilings. Select a suggested question below or ask your own:
                  </p>
                  <div className="mt-5 flex flex-wrap justify-center gap-2">
                    {SUGGESTED_QUESTIONS.map((sq) => (
                      <button
                        key={sq}
                        type="button"
                        onClick={() => void submitQuestion(sq)}
                        className="rounded-full border border-[#DCE6E0] bg-white px-3.5 py-1.5 text-[11px] font-medium text-forest-700 shadow-sm transition hover:border-forest-700 hover:bg-forest-100"
                      >
                        {sq}
                      </button>
                    ))}
                  </div>
                </div>
              ) : (
                activeConv.messages.map((m) => (
                  <div
                    key={m.id}
                    className={`rounded-2xl border p-4 text-xs ${
                      m.role === "USER"
                        ? "ml-auto max-w-2xl border-forest-700 bg-forest-900 text-white"
                        : "border-[#DCE6E0] bg-forest-50/70 text-ink-900"
                    }`}
                  >
                    <div
                      className={`mb-1.5 flex items-center justify-between text-[10px] ${
                        m.role === "USER" ? "text-emerald-200" : "text-ink-500"
                      }`}
                    >
                      <span className="font-bold uppercase">{m.role}</span>
                      {m.intent && <span>Intent: {m.intent}</span>}
                    </div>

                    {m.role === "USER" ? (
                      <p className="text-sm">{m.content}</p>
                    ) : (
                      <div className="space-y-3">
                        {m.structured_findings.length === 0 ? (
                          <p className="whitespace-pre-wrap text-ink-900">{m.content}</p>
                        ) : (
                          m.structured_findings.map((f, idx) => (
                            <div
                              key={idx}
                              className="rounded-xl border border-[#DCE6E0] bg-white p-3.5"
                            >
                              <div className="flex flex-wrap items-center justify-between gap-2">
                                <span className="font-bold text-forest-900">
                                  [{f.finding_type}] {f.title}
                                </span>
                                {f.robustness && (
                                  <span className="rounded-full border border-amber-200 bg-amber-50 px-2.5 py-0.5 text-[10px] font-bold text-amber-900">
                                    {f.robustness}
                                  </span>
                                )}
                              </div>
                              <p className="mt-1.5 text-ink-700">{f.summary}</p>
                              {f.limitations && (
                                <p className="mt-1 text-[11px] text-ink-500">
                                  Limitation: {f.limitations}
                                </p>
                              )}
                              {f.next_step && (
                                <p className="mt-1 text-[11px] font-semibold text-forest-700">
                                  Next step: {f.next_step}
                                </p>
                              )}
                            </div>
                          ))
                        )}

                        {m.evidence_refs.length > 0 && (
                          <div className="flex flex-wrap items-center gap-2 border-t border-[#DCE6E0] pt-2.5 text-[11px]">
                            <ShieldCheck className="h-3.5 w-3.5 text-forest-700" />
                            <span className="text-ink-500">Evidence Refs:</span>
                            {m.evidence_refs.map((er) => (
                              <Link
                                key={er.evidence_id}
                                to={`/police/evidence/${er.evidence_id}`}
                                className="rounded-lg border border-[#DCE6E0] bg-white px-2 py-0.5 font-mono text-forest-700 hover:underline"
                              >
                                {er.evidence_number} ({er.sha256})
                              </Link>
                            ))}
                          </div>
                        )}
                      </div>
                    )}
                  </div>
                ))
              )}
            </div>

            <form onSubmit={handleSubmit} className="flex gap-2 border-t border-[#EAF0EC] pt-3">
              <input
                type="text"
                required
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                placeholder="Ask about entities, reissued numbers, CGNAT, FRAGILE/BLOCKED claims, or AUV..."
                className="w-full rounded-xl border border-[#DCE6E0] bg-forest-50 px-3.5 py-2.5 text-xs text-ink-900 outline-none focus:border-forest-700"
              />
              <button
                type="submit"
                disabled={sending}
                className="inline-flex shrink-0 items-center gap-1.5 rounded-xl bg-forest-700 px-4 py-2.5 text-xs font-semibold text-white hover:bg-forest-900 disabled:opacity-50"
              >
                <Send className="h-3.5 w-3.5" />
                {sending ? "Analysing..." : "Ask"}
              </button>
            </form>
          </section>
        </div>
      </div>
    </PortalLayout>
  );
}
