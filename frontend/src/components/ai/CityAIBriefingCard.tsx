import { useEffect, useState } from "react";
import { AlertTriangle, Bot, Flame, MapPin, RefreshCw, Sparkles } from "lucide-react";
import { apiClient } from "@/api/client";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { renderInlineMarkdown, SimpleMarkdown } from "@/components/ui/SimpleMarkdown";
import type { CityBriefingResponse } from "@/types/api";

interface CityAIBriefingCardProps {
  cityId: number | null;
  onAskAi?: (prompt: string, wardId?: number | null) => void;
  onInspectWard?: (wardId: number) => void;
  compact?: boolean;
}

export function CityAIBriefingCard({
  cityId,
  onAskAi,
  onInspectWard,
  compact = false,
}: CityAIBriefingCardProps) {
  const [briefing, setBriefing] = useState<CityBriefingResponse | null>(null);
  const [loading, setLoading] = useState(false);

  const loadBriefing = async (id: number, refresh = false) => {
    setLoading(true);
    try {
      const data = await apiClient.getAiBriefing(id, refresh);
      setBriefing(data);
    } catch {
      setBriefing(null);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    if (!cityId) {
      setBriefing(null);
      return;
    }
    void loadBriefing(cityId, false);
  }, [cityId]);

  if (!cityId) return null;

  if (loading && !briefing) {
    return (
      <Card className="border-emerald-200 bg-gradient-to-r from-emerald-50/70 via-white to-sky-50/70">
        <CardContent className="p-5">
          <div className="h-20 animate-pulse rounded-lg bg-slate-200/60" />
        </CardContent>
      </Card>
    );
  }

  if (!briefing || !briefing.has_data) return null;

  return (
    <Card className="border-emerald-200/90 bg-gradient-to-br from-emerald-50/80 via-white to-sky-50/70 shadow-sm">
      <CardHeader className="pb-3">
        <div className="flex flex-wrap items-start justify-between gap-2">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <div className="flex h-7 w-7 items-center justify-center rounded-lg bg-emerald-600 text-white">
                <Bot className="h-4 w-4" />
              </div>
              <CardTitle className="text-base">{briefing.headline}</CardTitle>
              <Badge variant={briefing.ai_powered ? "default" : "secondary"} className="text-[10px]">
                <Sparkles className="mr-1 h-2.5 w-2.5" />
                {briefing.ai_powered ? "AI Synthesis" : "Verified Metrics Brief"}
              </Badge>
            </div>
            <CardDescription className="mt-1.5 text-xs leading-relaxed text-slate-700">
              {renderInlineMarkdown(briefing.situation_summary)}
            </CardDescription>
          </div>

          <Button
            type="button"
            variant="ghost"
            size="sm"
            disabled={loading}
            onClick={() => void loadBriefing(cityId, true)}
            className="h-8 text-xs text-slate-600"
          >
            <RefreshCw className={`h-3.5 w-3.5 ${loading ? "animate-spin" : ""}`} />
            Refresh
          </Button>
        </div>
      </CardHeader>

      <CardContent className="space-y-4">
        {briefing.key_findings.length > 0 && (
          <div className={`grid gap-2.5 ${compact ? "md:grid-cols-3" : "md:grid-cols-3"}`}>
            {briefing.key_findings.slice(0, 3).map((finding, idx) => (
              <div
                key={idx}
                className="flex flex-col justify-between rounded-lg border border-slate-200/90 bg-white/95 p-3 text-xs shadow-sm"
              >
                <div>
                  <div className="flex items-center gap-1.5 font-semibold text-slate-900">
                    {finding.severity === "critical" ? (
                      <Flame className="h-3.5 w-3.5 shrink-0 text-red-600" />
                    ) : (
                      <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-amber-500" />
                    )}
                    <span>{finding.title}</span>
                  </div>
                  <div className="mt-1">
                    <SimpleMarkdown content={finding.detail} />
                  </div>
                </div>

                {finding.ward_id && (onInspectWard || onAskAi) && (
                  <div className="mt-2.5 flex flex-wrap gap-1.5 border-t border-slate-100 pt-2">
                    {onInspectWard && (
                      <button
                        type="button"
                        onClick={() => onInspectWard(finding.ward_id!)}
                        className="inline-flex items-center gap-1 text-[11px] font-medium text-sky-700 hover:underline"
                      >
                        <MapPin className="h-3 w-3" />
                        Inspect Map
                      </button>
                    )}
                    {onAskAi && (
                      <button
                        type="button"
                        onClick={() =>
                          onAskAi(`Diagnose heat risk and mitigation options for ${finding.title}`, finding.ward_id)
                        }
                        className="ml-auto inline-flex items-center gap-1 text-[11px] font-medium text-emerald-700 hover:underline"
                      >
                        <Bot className="h-3 w-3" />
                        Ask AI
                      </button>
                    )}
                  </div>
                )}
              </div>
            ))}
          </div>
        )}

        {briefing.suggested_questions.length > 0 && onAskAi && (
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="text-[11px] font-medium text-slate-500">Investigate next:</span>
            {briefing.suggested_questions.map((q) => (
              <button
                key={q}
                type="button"
                onClick={() => onAskAi(q)}
                className="rounded-full border border-emerald-200 bg-white px-2.5 py-1 text-[11px] text-slate-700 transition-colors hover:border-emerald-400 hover:bg-emerald-50 hover:text-emerald-900"
              >
                {q}
              </button>
            ))}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
