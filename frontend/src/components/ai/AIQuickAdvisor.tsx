import { useState } from "react";
import { Bot, Send, Sparkles } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";

interface AIQuickAdvisorProps {
  cityName: string;
  wardId?: number | null;
  wardName?: string | null;
  onAskAi: (prompt: string, wardId?: number | null) => void;
}

export function AIQuickAdvisor({
  cityName,
  wardId = null,
  wardName = null,
  onAskAi,
}: AIQuickAdvisorProps) {
  const [prompt, setPrompt] = useState("");

  const quickPrompts = wardName
    ? [
        `Why is ${wardName} experiencing elevated surface temperatures?`,
        `Suggest a tailored cooling and plantation plan for ${wardName}.`,
        `Compare ${wardName} against the coolest wards in ${cityName}.`,
      ]
    : [
        `Which wards in ${cityName} have the most severe heat hotspots?`,
        `Prioritize wards in ${cityName} for urgent tree plantation.`,
        `Summarize heat vs vegetation trends across ${cityName}.`,
      ];

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    const trimmed = prompt.trim();
    if (!trimmed) return;
    setPrompt("");
    onAskAi(trimmed, wardId);
  };

  return (
    <Card className="border-emerald-200/90 bg-gradient-to-r from-emerald-50/90 via-white to-sky-50/70 shadow-sm">
      <CardContent className="space-y-3 p-4">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
          <div className="flex items-start gap-2.5">
            <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-emerald-600 text-white shadow-sm">
              <Bot className="h-4 w-4" />
            </div>
            <div>
              <div className="flex items-center gap-1.5">
                <span className="text-sm font-semibold text-slate-900">AI Urban Advisor</span>
                <span className="inline-flex items-center gap-1 rounded-full bg-emerald-100 px-2 py-0.5 text-[10px] font-semibold text-emerald-800">
                  <Sparkles className="h-2.5 w-2.5" />
                  {wardName ? `Context: ${wardName}` : `Context: ${cityName}`}
                </span>
              </div>
              <p className="text-xs text-slate-600">
                Ask natural-language questions backed directly by ward thermal, vegetation, and hotspot metrics.
              </p>
            </div>
          </div>

          <form onSubmit={handleSubmit} className="flex w-full flex-1 items-center gap-2 lg:max-w-xl">
            <Input
              value={prompt}
              onChange={(e) => setPrompt(e.target.value)}
              placeholder={
                wardName
                  ? `Ask AI Urban Advisor about ${wardName}...`
                  : `Ask AI Urban Advisor about ${cityName}...`
              }
              className="h-9 bg-white text-xs"
            />
            <Button type="submit" size="sm" disabled={!prompt.trim()} className="h-9 shrink-0">
              <Send className="h-3.5 w-3.5" />
              Ask AI
            </Button>
          </form>
        </div>

        <div className="flex flex-wrap items-center gap-1.5">
          <span className="text-[11px] font-medium text-slate-500">Quick prompts:</span>
          {quickPrompts.map((q) => (
            <button
              key={q}
              type="button"
              onClick={() => onAskAi(q, wardId)}
              className="rounded-full border border-emerald-200 bg-white px-2.5 py-1 text-[11px] text-slate-700 transition-colors hover:border-emerald-400 hover:bg-emerald-50 hover:text-emerald-900"
            >
              {q}
            </button>
          ))}
        </div>
      </CardContent>
    </Card>
  );
}
