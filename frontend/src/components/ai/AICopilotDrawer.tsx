import { useEffect, useRef, useState } from "react";
import { Bot, Loader2, MapPin, Maximize2, Send, Trash2, Wrench, X } from "lucide-react";
import { apiClient } from "@/api/client";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { SimpleMarkdown } from "@/components/ui/SimpleMarkdown";
import type { AIConversationTurn, CityOut } from "@/types/api";

interface AICopilotDrawerProps {
  open: boolean;
  onClose: () => void;
  city: CityOut | null;
  focusedWardId?: number | null;
  devMode?: boolean;
  onOpenFullAdvisor: () => void;
  onInspectWard: (wardId: number) => void;
}

export function AICopilotDrawer({
  open,
  onClose,
  city,
  focusedWardId,
  devMode = false,
  onOpenFullAdvisor,
  onInspectWard,
}: AICopilotDrawerProps) {
  const [sessionId, setSessionId] = useState<string>(() => {
    const existing = localStorage.getItem("urbanheat_ai_session");
    if (existing) return existing;
    const generated = `uh-${Date.now()}`;
    localStorage.setItem("urbanheat_ai_session", generated);
    return generated;
  });
  const [turns, setTurns] = useState<AIConversationTurn[]>([]);
  const [question, setQuestion] = useState("");
  const [sending, setSending] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const endRef = useRef<HTMLDivElement | null>(null);

  useEffect(() => {
    if (!open) return;
    apiClient.getAiHistory(sessionId).then(setTurns).catch(() => setTurns([]));
  }, [open, sessionId]);

  useEffect(() => {
    endRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [turns, sending]);

  if (!open) return null;

  const handleSend = async (promptText?: string) => {
    const q = (promptText ?? question).trim();
    if (!q || !city || sending) return;
    setSending(true);
    setError(null);
    if (!promptText) setQuestion("");
    try {
      const turn = await apiClient.sendAiChat({
        session_id: sessionId,
        city_id: city.city_id,
        ward_id: focusedWardId ?? null,
        question: q,
      });
      setTurns((prev) => [...prev, turn]);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to query UrbanHeat AI");
    } finally {
      setSending(false);
    }
  };

  const handleReset = async () => {
    await apiClient.clearAiHistory(sessionId).catch(() => undefined);
    const next = `uh-${Date.now()}`;
    localStorage.setItem("urbanheat_ai_session", next);
    setSessionId(next);
    setTurns([]);
    setError(null);
  };

  return (
    <div className="fixed inset-0 z-50 flex justify-end bg-slate-900/30 backdrop-blur-[1px]">
      <div className="flex h-full w-full max-w-md flex-col border-l border-slate-200 bg-white shadow-2xl">
        {/* Header */}
        <div className="flex items-center justify-between border-b border-slate-200 px-4 py-3">
          <div className="flex items-center gap-2">
            <div className="flex h-8 w-8 items-center justify-center rounded-lg bg-emerald-600 text-white">
              <Bot className="h-4 w-4" />
            </div>
            <div>
              <p className="text-sm font-semibold text-slate-900">Gemini Heat Copilot</p>
              <p className="text-[11px] text-slate-500">
                {city ? `Active: ${city.city_name}` : "No city selected"}
              </p>
            </div>
          </div>

          <div className="flex items-center gap-1">
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={handleReset}
              title="New conversation"
              className="h-8 px-2 text-slate-500"
            >
              <Trash2 className="h-3.5 w-3.5" />
            </Button>
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={() => {
                onClose();
                onOpenFullAdvisor();
              }}
              title="Open AI Command Center"
              className="h-8 px-2 text-slate-500"
            >
              <Maximize2 className="h-3.5 w-3.5" />
            </Button>
            <button
              type="button"
              onClick={onClose}
              aria-label="Close Copilot"
              className="rounded-md p-1.5 text-slate-500 hover:bg-slate-100"
            >
              <X className="h-4 w-4" />
            </button>
          </div>
        </div>

        {/* Messages */}
        <div className="flex-1 space-y-3 overflow-y-auto bg-slate-50/70 p-4">
          {turns.length === 0 ? (
            <div className="space-y-2.5 rounded-xl border border-slate-200 bg-white p-4 text-xs text-slate-600">
              <p className="font-semibold text-slate-900">
                Ask contextual questions without leaving your current view:
              </p>
              {[
                city ? `Summarize the top 3 heat risks in ${city.city_name}.` : "Which ward is hottest?",
                "Which low-vegetation, high-density wards need trees most urgently?",
                "What cooling reduction comes from +10% urban vegetation?",
              ].map((q) => (
                <button
                  key={q}
                  type="button"
                  onClick={() => void handleSend(q)}
                  className="block w-full rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-left text-xs text-slate-700 hover:border-emerald-300 hover:bg-emerald-50"
                >
                  {q}
                </button>
              ))}
            </div>
          ) : (
            turns.map((turn) => (
              <div key={turn.conversation_id} className="space-y-2">
                <div className="flex justify-end">
                  <div className="max-w-[85%] rounded-2xl rounded-br-sm bg-emerald-600 px-3.5 py-2 text-xs text-white">
                    {turn.user_question}
                  </div>
                </div>
                <div className="rounded-2xl rounded-bl-sm border border-slate-200 bg-white p-3.5 text-xs text-slate-800 shadow-sm">
                  <SimpleMarkdown content={turn.ai_response} />
                  {devMode && turn.tools_used && turn.tools_used.length > 0 && (
                    <div className="mt-2 flex flex-wrap items-center gap-1 border-t border-slate-100 pt-2">
                      <Wrench className="h-3 w-3 text-slate-400" />
                      {turn.tools_used.map((t) => (
                        <Badge key={t} variant="secondary" className="text-[10px]">
                          {t}()
                        </Badge>
                      ))}
                    </div>
                  )}
                  {turn.referenced_wards && turn.referenced_wards.length > 0 && (
                    <div className="mt-2 flex flex-wrap gap-1.5">
                      {turn.referenced_wards.slice(0, 3).map((w) => (
                        <button
                          key={w.ward_id}
                          type="button"
                          onClick={() => {
                            onInspectWard(w.ward_id);
                            onClose();
                          }}
                          className="inline-flex items-center gap-1 rounded-full border border-sky-200 bg-sky-50 px-2 py-0.5 text-[10px] font-medium text-sky-800 hover:bg-sky-100"
                        >
                          <MapPin className="h-2.5 w-2.5" />
                          {w.ward_name}
                        </button>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            ))
          )}

          {sending && (
            <div className="flex items-center gap-2 rounded-lg border border-slate-200 bg-white p-3 text-xs text-slate-600">
              <Loader2 className="h-4 w-4 animate-spin text-emerald-600" />
              <span>Running analytical tools with Gemini...</span>
            </div>
          )}
          {error && (
            <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-800">{error}</div>
          )}
          <div ref={endRef} />
        </div>

        {/* Input */}
        <form
          onSubmit={(e) => {
            e.preventDefault();
            void handleSend();
          }}
          className="flex gap-2 border-t border-slate-200 bg-white p-3"
        >
          <Input
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            placeholder={city ? `Ask Gemini about ${city.city_name}...` : "Select a city first..."}
            disabled={!city || sending}
            className="text-xs"
          />
          <Button type="submit" size="sm" disabled={!city || sending || !question.trim()}>
            <Send className="h-3.5 w-3.5" />
          </Button>
        </form>
      </div>
    </div>
  );
}
