import { useEffect, useRef, useState } from "react";
import {
  AlertTriangle,
  Bot,
  ChevronDown,
  ChevronUp,
  Loader2,
  MapPin,
  Send,
  Sparkles,
  Trash2,
  Wrench,
} from "lucide-react";

import { apiClient } from "@/api/client";
import { CityAIBriefingCard } from "@/components/ai/CityAIBriefingCard";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { SimpleMarkdown } from "@/components/ui/SimpleMarkdown";
import type {
  AIAnalyzeResponse,
  AIConversationTurn,
  AIStatusResponse,
  CityOut,
  WardSummaryOut,
} from "@/types/api";

interface PendingAIQuestion {
  id: number;
  text: string;
  wardId?: number | null;
}

interface AIAnalystPageProps {
  city: CityOut | null;
  focusedWardId?: number | null;
  pendingQuestion?: PendingAIQuestion | null;
  onConsumePendingQuestion?: () => void;
  onInspectWardOnMap?: (wardId: number) => void;
}

const SUGGESTED_QUESTIONS = [
  "Which wards are experiencing the highest surface temperatures and why?",
  "Is there a statistical relationship between vegetation coverage and temperature?",
  "Which areas have the least vegetation and should be prioritized for tree plantation?",
  "Has surface temperature increased between 2023 and 2025, and are any months missing?",
  "Suggest a tailored environmental cooling strategy for the hottest ward.",
];

export function AIAnalystPage({
  city,
  focusedWardId,
  pendingQuestion,
  onConsumePendingQuestion,
  onInspectWardOnMap,
}: AIAnalystPageProps) {
  const [sessionId, setSessionId] = useState<string>(() => {
    const existing = localStorage.getItem("urbanheat_ai_session");
    if (existing) return existing;
    const generated = `uh-${Date.now()}`;
    localStorage.setItem("urbanheat_ai_session", generated);
    return generated;
  });

  const [aiStatus, setAiStatus] = useState<AIStatusResponse | null>(null);
  const [wards, setWards] = useState<WardSummaryOut[]>([]);
  const [selectedWardId, setSelectedWardId] = useState<number | "">("");

  const [turns, setTurns] = useState<AIConversationTurn[]>([]);
  const [question, setQuestion] = useState("");
  const [sending, setSending] = useState(false);
  const [chatError, setChatError] = useState<string | null>(null);
  const [expandedEvidenceIdx, setExpandedEvidenceIdx] = useState<number | null>(null);

  const [analysis, setAnalysis] = useState<AIAnalyzeResponse | null>(null);
  const [analyzing, setAnalyzing] = useState(false);
  const [analyzeError, setAnalyzeError] = useState<string | null>(null);

  const chatEndRef = useRef<HTMLDivElement | null>(null);
  const lastConsumedQuestionIdRef = useRef<number | null>(null);

  useEffect(() => {
    apiClient.getAiStatus().then(setAiStatus).catch(() => setAiStatus(null));
    apiClient.getAiHistory(sessionId).then(setTurns).catch(() => setTurns([]));
  }, [sessionId]);

  useEffect(() => {
    if (!city) {
      setWards([]);
      return;
    }
    apiClient.getCityWards(city.city_id).then((list) => {
      setWards(list);
      if (focusedWardId && list.some((w) => w.ward_id === focusedWardId)) {
        setSelectedWardId(focusedWardId);
      }
    }).catch(() => setWards([]));
  }, [city, focusedWardId]);

  useEffect(() => {
    chatEndRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [turns, sending]);

  const handleSend = async (promptText?: string, overrideWardId?: number | null) => {
    const q = (promptText ?? question).trim();
    if (!q || !city || sending) return;
    setSending(true);
    setChatError(null);
    if (!promptText) setQuestion("");

    const targetWardId =
      overrideWardId !== undefined
        ? overrideWardId
        : selectedWardId
          ? Number(selectedWardId)
          : null;

    try {
      const turn = await apiClient.sendAiChat({
        session_id: sessionId,
        city_id: city.city_id,
        ward_id: targetWardId,
        question: q,
      });
      setTurns((prev) => [...prev, turn]);
    } catch (err) {
      setChatError(err instanceof Error ? err.message : "Failed to query AI Urban Advisor");
    } finally {
      setSending(false);
    }
  };

  useEffect(() => {
    if (!city || !pendingQuestion) return;
    if (lastConsumedQuestionIdRef.current === pendingQuestion.id) return;
    lastConsumedQuestionIdRef.current = pendingQuestion.id;
    if (pendingQuestion.wardId) {
      setSelectedWardId(pendingQuestion.wardId);
    }
    onConsumePendingQuestion?.();
    void handleSend(pendingQuestion.text, pendingQuestion.wardId ?? null);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [city, pendingQuestion]);

  const handleClearSession = async () => {
    await apiClient.clearAiHistory(sessionId).catch(() => undefined);
    const nextSession = `uh-${Date.now()}`;
    localStorage.setItem("urbanheat_ai_session", nextSession);
    setSessionId(nextSession);
    setTurns([]);
    setChatError(null);
  };

  const handleRunStructuredAnalysis = async () => {
    if (!city || analyzing) return;
    setAnalyzing(true);
    setAnalyzeError(null);
    try {
      const res = await apiClient.runAiAnalyze({
        city_id: city.city_id,
        ward_id: selectedWardId ? Number(selectedWardId) : null,
      });
      setAnalysis(res);
    } catch (err) {
      setAnalyzeError(
        err instanceof Error ? err.message : "Failed to compute ward recommendations"
      );
    } finally {
      setAnalyzing(false);
    }
  };

  if (!city) {
    return (
      <Card>
        <CardContent className="p-6 text-sm text-slate-600">
          Select a city from the top navigation bar to start analyzing environmental data with UrbanHeat AI.
        </CardContent>
      </Card>
    );
  }

  return (
    <div className="space-y-6">
      {/* Header */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-2xl font-bold tracking-tight text-slate-900">
              AI Urban Advisor
            </h1>
            <Badge variant={aiStatus?.configured ? "default" : "warning"}>
              {aiStatus?.configured
                ? `${aiStatus.provider ?? "LLM"} Ready (${aiStatus.model})`
                : "LLM Provider Not Configured"}
            </Badge>
            <Badge variant="secondary">
              {city.city_name}
            </Badge>
          </div>
          <p className="mt-1 text-sm text-slate-500">
            Ask unrestricted natural-language questions. The assistant dynamically invokes verified backend analytical tools—never arbitrary SQL.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Select
            aria-label="Focus Ward Context"
            value={selectedWardId}
            onChange={(e) => setSelectedWardId(e.target.value ? Number(e.target.value) : "")}
            className="h-9 text-xs"
          >
            <option value="">Context: Whole City</option>
            {wards.map((w) => (
              <option key={w.ward_id} value={w.ward_id}>
                Focus Ward: {w.ward_name}
              </option>
            ))}
          </Select>

          <Button type="button" variant="outline" size="sm" onClick={handleClearSession}>
            <Trash2 className="h-3.5 w-3.5" />
            New Session
          </Button>
        </div>
      </div>

      {!aiStatus?.configured && (
        <Card className="border-amber-200 bg-amber-50/80">
          <CardContent className="flex items-start gap-3 p-4 text-xs text-amber-900">
            <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
            <div>
              <p className="font-semibold">Gemini API Key Required for Live Conversational Advisor</p>
              <p className="mt-0.5">
                Add <code className="rounded bg-amber-100 px-1 py-0.5">GEMINI_API_KEY</code> in{" "}
                <code className="rounded bg-amber-100 px-1 py-0.5">.env</code> to unlock live Google Gemini synthesis and multi-turn Q&amp;A. Verified analytical briefs and deterministic cooling priorities remain active below.
              </p>
            </div>
          </CardContent>
        </Card>
      )}

      <CityAIBriefingCard
        cityId={city.city_id}
        compact
        onInspectWard={onInspectWardOnMap}
        onAskAi={(q, wId) => {
          if (wId) setSelectedWardId(wId);
          void handleSend(q, wId ?? null);
        }}
      />

      <div className="grid gap-6 lg:grid-cols-3">
        {/* Main Conversational Chat */}
        <Card className="flex h-[520px] flex-col sm:h-[640px] lg:col-span-2">
          <CardHeader className="border-b border-slate-100 pb-3">
            <CardTitle className="flex items-center gap-2">
              <Bot className="h-4 w-4 text-emerald-600" />
              Conversational Analytical Workspace
            </CardTitle>
            <CardDescription>
              Maintains session memory across follow-up questions (e.g., &ldquo;Compare it with the coolest ward&rdquo;).
            </CardDescription>
          </CardHeader>

          <CardContent className="flex min-h-0 flex-1 flex-col justify-between p-4">
            <div className="flex-1 space-y-4 overflow-y-auto pr-1">
              {turns.length === 0 ? (
                <div className="space-y-4 py-6">
                  <div className="rounded-xl border border-slate-200 bg-slate-50 p-4 text-xs text-slate-600">
                    <p className="font-semibold text-slate-800">Suggested Questions to Start</p>
                    <p className="mt-1 text-slate-500">
                      Click any prompt below or type your own environmental question:
                    </p>
                    <div className="mt-3 flex flex-wrap gap-2">
                      {SUGGESTED_QUESTIONS.map((q) => (
                        <button
                          key={q}
                          type="button"
                          onClick={() => handleSend(q)}
                          className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-left text-xs text-slate-700 transition-colors hover:border-emerald-300 hover:bg-emerald-50"
                        >
                          {q}
                        </button>
                      ))}
                    </div>
                  </div>
                </div>
              ) : (
                turns.map((turn, idx) => (
                  <div key={turn.conversation_id} className="space-y-2.5">
                    <div className="flex justify-end">
                      <div className="max-w-[85%] rounded-2xl rounded-br-sm bg-emerald-600 px-4 py-2.5 text-xs text-white shadow-sm">
                        {turn.user_question}
                      </div>
                    </div>

                    <div className="flex justify-start">
                      <div className="max-w-[92%] space-y-2 rounded-2xl rounded-bl-sm border border-slate-200 bg-white px-4 py-3 text-xs text-slate-800 shadow-sm">
                        <SimpleMarkdown content={turn.ai_response} />

                        {turn.tools_used && turn.tools_used.length > 0 && (
                          <div className="border-t border-slate-100 pt-2">
                            <div className="flex flex-wrap items-center gap-1.5">
                              <span className="flex items-center gap-1 text-[10px] font-semibold uppercase tracking-wide text-slate-400">
                                <Wrench className="h-3 w-3" /> Tools Used:
                              </span>
                              {turn.tools_used.map((t) => (
                                <Badge key={t} variant="secondary" className="text-[10px]">
                                  {t}()
                                </Badge>
                              ))}
                              {turn.tool_evidence && turn.tool_evidence.length > 0 && (
                                <button
                                  type="button"
                                  onClick={() =>
                                    setExpandedEvidenceIdx(expandedEvidenceIdx === idx ? null : idx)
                                  }
                                  className="ml-auto inline-flex items-center gap-1 text-[11px] font-medium text-sky-700 hover:underline"
                                >
                                  {expandedEvidenceIdx === idx ? (
                                    <>
                                      Hide Data <ChevronUp className="h-3 w-3" />
                                    </>
                                  ) : (
                                    <>
                                      Inspect Data <ChevronDown className="h-3 w-3" />
                                    </>
                                  )}
                                </button>
                              )}
                            </div>

                            {expandedEvidenceIdx === idx && turn.tool_evidence && (
                              <pre className="mt-2 max-h-48 overflow-auto rounded bg-slate-900 p-2.5 text-[10px] text-slate-100">
                                {JSON.stringify(turn.tool_evidence, null, 2)}
                              </pre>
                            )}
                          </div>
                        )}

                        {turn.referenced_wards && turn.referenced_wards.length > 0 && onInspectWardOnMap && (
                          <div className="flex flex-wrap items-center gap-1.5 pt-1">
                            <span className="text-[10px] font-medium text-slate-400">Jump to map:</span>
                            {turn.referenced_wards.map((rw) => (
                              <button
                                key={rw.ward_id}
                                type="button"
                                onClick={() => onInspectWardOnMap(rw.ward_id)}
                                className="inline-flex items-center gap-1 rounded-full border border-sky-200 bg-sky-50 px-2 py-0.5 text-[10px] font-medium text-sky-800 hover:bg-sky-100"
                              >
                                <MapPin className="h-2.5 w-2.5" />
                                {rw.ward_name}
                              </button>
                            ))}
                          </div>
                        )}
                      </div>
                    </div>
                  </div>
                ))
              )}

              {sending && (
                <div className="flex items-center gap-2 rounded-lg border border-slate-200 bg-slate-50 px-3.5 py-2.5 text-xs text-slate-600">
                  <Loader2 className="h-4 w-4 animate-spin text-emerald-600" />
                  <span>Querying backend analytical tools and synthesizing response...</span>
                </div>
              )}

              {chatError && (
                <div className="rounded-lg border border-red-200 bg-red-50 px-3.5 py-2.5 text-xs text-red-800">
                  {chatError}
                </div>
              )}
              <div ref={chatEndRef} />
            </div>

            <form
              onSubmit={(e) => {
                e.preventDefault();
                handleSend();
              }}
              className="mt-3 flex gap-2 border-t border-slate-100 pt-3"
            >
              <Input
                placeholder={`Ask anything about ${city.city_name} (e.g., "Compare the hottest and coolest wards")...`}
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                disabled={sending}
              />
              <Button type="submit" disabled={sending || !question.trim()}>
                <Send className="h-4 w-4" />
                Ask
              </Button>
            </form>
          </CardContent>
        </Card>

        {/* Tailored Recommendations & Tool Directory */}
        <div className="space-y-4">
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2">
                <Sparkles className="h-4 w-4 text-sky-600" />
                Tailored Cooling Priorities
              </CardTitle>
              <CardDescription>
                Generates ward-specific recommendations grounded in actual LST, NDVI, and land use.
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-3">
              <Button
                type="button"
                variant="secondary"
                className="w-full"
                disabled={analyzing}
                onClick={handleRunStructuredAnalysis}
              >
                {analyzing ? "Computing..." : "Generate Ward Recommendations"}
              </Button>

              {analyzeError && (
                <div className="rounded-lg border border-red-200 bg-red-50 p-2.5 text-xs text-red-800">
                  {analyzeError}
                </div>
              )}

              {analysis && (
                <div className="space-y-2.5 text-xs">
                  {analysis.ai_narrative ? (
                    <div className="rounded-lg border border-emerald-200 bg-emerald-50/70 p-3 text-slate-800">
                      <p className="mb-1 text-[11px] font-semibold uppercase tracking-wide text-emerald-800">
                        LLM Environmental Synthesis
                      </p>
                      <SimpleMarkdown content={analysis.ai_narrative} />
                    </div>
                  ) : (
                    analysis.ai_narrative_status &&
                    analysis.ai_narrative_status !== "generated" && (
                      <p className="rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1.5 text-[11px] text-slate-500">
                        LLM narrative unavailable ({analysis.ai_narrative_status}); showing deterministic analytical priorities below.
                      </p>
                    )
                  )}
                  {analysis.vegetation_correlation && (
                    <p className="rounded-lg border border-sky-100 bg-sky-50 p-2.5 text-sky-900">
                      {analysis.vegetation_correlation}
                    </p>
                  )}
                  <div className="max-h-72 space-y-2 overflow-y-auto pr-1">
                    {analysis.recommendations.map((rec) => (
                      <div
                        key={rec.ward_name}
                        className="rounded-lg border border-slate-200 bg-slate-50 p-3"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold text-slate-900">{rec.ward_name}</span>
                          <Badge
                            variant={
                              rec.priority_level === "Critical"
                                ? "danger"
                                : rec.priority_level === "High"
                                  ? "warning"
                                  : "default"
                            }
                          >
                            {rec.priority_level}
                          </Badge>
                        </div>
                        <p className="mt-1 text-[11px] font-medium text-slate-700">
                          {rec.supporting_evidence}
                        </p>
                        <p className="mt-1 text-slate-600">{rec.suggested_action}</p>
                      </div>
                    ))}
                  </div>
                </div>
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="text-xs uppercase tracking-wider text-slate-500">
                Available Backend Analytical Tools
              </CardTitle>
            </CardHeader>
            <CardContent className="flex flex-wrap gap-1.5">
              {(aiStatus?.tools_available ?? []).map((t) => (
                <Badge key={t} variant="outline" className="text-[10px]">
                  {t}()
                </Badge>
              ))}
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}
