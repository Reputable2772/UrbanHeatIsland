import { useEffect, useState } from "react";
import { Loader2, Sparkles, Trees } from "lucide-react";
import { apiClient } from "@/api/client";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { renderInlineMarkdown, SimpleMarkdown } from "@/components/ui/SimpleMarkdown";
import { formatPercent, formatTemperature } from "@/lib/utils";
import type { CanopySimulationResponse } from "@/types/api";

interface CanopyCoolingSimulatorProps {
  cityId: number | null;
  selectedWardIds?: number[];
}

export function CanopyCoolingSimulator({ cityId, selectedWardIds }: CanopyCoolingSimulatorProps) {
  const [increasePct, setIncreasePct] = useState(10);
  const [sim, setSim] = useState<CanopySimulationResponse | null>(null);
  const [loading, setLoading] = useState(false);
  const [aiLoading, setAiLoading] = useState(false);

  const runSimulation = async (targetIncrease: number, withAiStrategy = false) => {
    if (!cityId) return;
    if (withAiStrategy) setAiLoading(true);
    else setLoading(true);
    try {
      const res = await apiClient.simulateCanopy({
        city_id: cityId,
        vegetation_increase_pct: targetIncrease,
        ward_ids: selectedWardIds && selectedWardIds.length > 0 ? selectedWardIds : undefined,
        include_ai_strategy: withAiStrategy,
      });
      setSim(res);
    } catch {
      setSim(null);
    } finally {
      setLoading(false);
      setAiLoading(false);
    }
  };

  useEffect(() => {
    if (!cityId) {
      setSim(null);
      return;
    }
    void runSimulation(increasePct, false);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [cityId, increasePct]);

  if (!cityId) return null;

  return (
    <Card className="border-emerald-200/80 bg-gradient-to-br from-white via-white to-emerald-50/40">
      <CardHeader>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <CardTitle className="flex items-center gap-2">
              <Trees className="h-4 w-4 text-emerald-600" />
              Interactive Canopy Cooling Simulator &amp; AI Planner
            </CardTitle>
            <CardDescription>
              Projects potential LST reduction from +vegetation interventions using this city&apos;s empirical regression slope
              {sim?.pearson_r_vegetation_lst !== null && sim?.pearson_r_vegetation_lst !== undefined
                ? ` (Pearson r = ${sim.pearson_r_vegetation_lst.toFixed(3)}, ${
                    sim.estimated_lst_change_per_10pct_veg?.toFixed(2) ?? "—"
                  }°C per +10% veg)`
                : ""}.
            </CardDescription>
          </div>

          <Button
            type="button"
            size="sm"
            disabled={aiLoading || loading || !sim || sim.scenarios.length === 0}
            onClick={() => void runSimulation(increasePct, true)}
          >
            {aiLoading ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Sparkles className="h-3.5 w-3.5" />}
            Generate AI Rollout Strategy
          </Button>
        </div>
      </CardHeader>

      <CardContent className="space-y-4">
        <div className="flex flex-wrap items-center gap-4 rounded-lg border border-slate-200 bg-slate-50/80 p-3.5">
          <div className="min-w-[210px] flex-1">
            <div className="mb-1 flex items-center justify-between text-xs font-medium text-slate-700">
              <span>Target Urban Vegetation Expansion</span>
              <Badge variant="default">+{increasePct}% green cover</Badge>
            </div>
            <input
              type="range"
              min={5}
              max={25}
              step={5}
              value={increasePct}
              onChange={(e) => setIncreasePct(Number(e.target.value))}
              className="w-full accent-emerald-600"
            />
            <div className="flex justify-between text-[10px] text-slate-400">
              <span>+5%</span>
              <span>+10%</span>
              <span>+15%</span>
              <span>+20%</span>
              <span>+25%</span>
            </div>
          </div>

          <p className="max-w-md text-[11px] text-slate-500">
            {sim?.methodology_note ??
              "Projections are anchored strictly to observed city-wide vegetation vs LST regression slopes."}
          </p>
        </div>

        {sim?.scenarios && sim.scenarios.length > 0 && (
          <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-5">
            {sim.scenarios.map((s) => (
              <div
                key={s.ward_id}
                className="rounded-lg border border-slate-200 bg-white p-3 text-xs shadow-sm"
              >
                <p className="truncate font-semibold text-slate-900" title={s.ward_name}>
                  {s.ward_name}
                </p>
                <p className="mt-1 text-[11px] text-slate-500">
                  Veg: {formatPercent(s.current_vegetation_pct)} &rarr;{" "}
                  <b className="text-emerald-700">{formatPercent(s.projected_vegetation_pct)}</b>
                </p>
                <div className="mt-2 flex items-baseline justify-between">
                  <span className="text-slate-600">
                    {formatTemperature(s.current_lst)} &rarr; <b>{formatTemperature(s.projected_lst)}</b>
                  </span>
                  <Badge variant={s.estimated_cooling_celsius >= 0.8 ? "default" : "secondary"}>
                    -{s.estimated_cooling_celsius.toFixed(2)}°C
                  </Badge>
                </div>
              </div>
            ))}
          </div>
        )}

        {sim?.ai_strategy && (
          <div className="rounded-lg border border-emerald-200 bg-emerald-50/70 p-4 text-xs text-slate-800">
            <div className="flex flex-wrap items-center gap-2">
              <Sparkles className="h-4 w-4 text-emerald-600" />
              <span className="font-semibold text-emerald-950">
                AI Phased Cooling Strategy &middot; Highest Leverage: {sim.ai_strategy.highest_leverage_ward}
              </span>
            </div>
            <div className="mt-1.5">
              <SimpleMarkdown content={sim.ai_strategy.strategy_summary} />
            </div>
            <ul className="mt-2 list-disc space-y-1 pl-4 text-slate-700">
              {sim.ai_strategy.implementation_steps.map((step, i) => (
                <li key={i}>{renderInlineMarkdown(step)}</li>
              ))}
            </ul>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
