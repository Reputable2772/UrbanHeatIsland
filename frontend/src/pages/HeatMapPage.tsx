import { useEffect, useMemo, useState } from "react";
import {
  Bot,
  Flame,
  GitCompare,
  Info,
  Layers,
  MapPin,
  RotateCcw,
  Sparkles,
  Thermometer,
  Trees,
} from "lucide-react";
import {
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { apiClient } from "@/api/client";
import { AIQuickAdvisor } from "@/components/ai/AIQuickAdvisor";
import { UrbanHeatMap, type MapLayerMode } from "@/components/map/UrbanHeatMap";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Select } from "@/components/ui/select";
import { renderInlineMarkdown, SimpleMarkdown } from "@/components/ui/SimpleMarkdown";
import { formatPercent, formatTemperature, heatCategoryBadgeClasses } from "@/lib/utils";
import type {
  HeatmapResponse,
  WardDetailResponse,
  WardPrescriptionResponse,
  WardSummaryOut,
} from "@/types/api";

interface HeatMapPageProps {
  cityId: number | null;
  initialWardId?: number | null;
  onCompareWard?: (wardId: number) => void;
  onAskAiAboutWard?: (wardId: number) => void;
  onAskAi?: (prompt: string, wardId?: number | null) => void;
}

const LAYER_OPTIONS: Array<{ id: MapLayerMode; label: string }> = [
  { id: "lst", label: "Temperature (LST)" },
  { id: "boundaries", label: "Ward Boundaries" },
  { id: "vegetation", label: "Vegetation %" },
  { id: "ndvi", label: "NDVI" },
  { id: "hotspots", label: "Hotspots" },
];

export function HeatMapPage({
  cityId,
  initialWardId,
  onCompareWard,
  onAskAiAboutWard,
  onAskAi,
}: HeatMapPageProps) {
  const [heatmap, setHeatmap] = useState<HeatmapResponse | null>(null);
  const [cityWards, setCityWards] = useState<WardSummaryOut[]>([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [layerMode, setLayerMode] = useState<MapLayerMode>("lst");
  const [showThermalCircles, setShowThermalCircles] = useState(true);
  const [selectedDate, setSelectedDate] = useState("");
  const [selectedYear, setSelectedYear] = useState("");
  const [filterWardId, setFilterWardId] = useState<number | null>(null);
  const [hotspotOnly, setHotspotOnly] = useState(false);

  const [selectedWardId, setSelectedWardId] = useState<number | null>(initialWardId ?? null);
  const [wardDetail, setWardDetail] = useState<WardDetailResponse | null>(null);
  const [wardLoading, setWardLoading] = useState(false);
  const [wardPrescription, setWardPrescription] = useState<WardPrescriptionResponse | null>(null);
  const [rxLoading, setRxLoading] = useState(false);

  useEffect(() => {
    setSelectedWardId(initialWardId ?? null);
    setWardDetail(null);
    setFilterWardId(null);
    setHotspotOnly(false);
    setSelectedDate("");
    setSelectedYear("");
    if (!cityId) {
      setCityWards([]);
      return;
    }
    let active = true;
    apiClient
      .getCityWards(cityId)
      .then((list) => {
        if (active) setCityWards(list);
      })
      .catch(() => {
        if (active) setCityWards([]);
      });
    return () => {
      active = false;
    };
  }, [cityId, initialWardId]);

  useEffect(() => {
    if (!cityId) {
      setHeatmap(null);
      return;
    }
    let active = true;
    setLoading(true);
    setError(null);
    apiClient
      .getHeatmap(cityId, {
        observationDate: selectedDate || undefined,
        year: !selectedDate && selectedYear ? selectedYear : undefined,
        wardId: filterWardId,
        hotspotOnly,
      })
      .then((res) => {
        if (!active) return;
        setHeatmap(res);
        setSelectedWardId((prev) => {
          if (!prev) return null;
          const stillVisible = res.feature_collection.features.some(
            (f) => f.properties.ward_id === prev
          );
          return stillVisible ? prev : null;
        });
      })
      .catch((err) => {
        if (!active) return;
        setError(err instanceof Error ? err.message : "Failed to load heatmap");
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [cityId, selectedDate, selectedYear, filterWardId, hotspotOnly]);

  useEffect(() => {
    if (!selectedWardId) {
      setWardDetail(null);
      setWardPrescription(null);
      return;
    }
    let active = true;
    setWardLoading(true);
    setRxLoading(true);
    apiClient
      .getWardDetail(selectedWardId)
      .then((res) => {
        if (!active) return;
        setWardDetail(res);
      })
      .catch(() => {
        if (!active) return;
        setWardDetail(null);
      })
      .finally(() => {
        if (active) setWardLoading(false);
      });

    apiClient
      .getWardPrescription(selectedWardId)
      .then((rx) => {
        if (active) setWardPrescription(rx);
      })
      .catch(() => {
        if (active) setWardPrescription(null);
      })
      .finally(() => {
        if (active) setRxLoading(false);
      });

    return () => {
      active = false;
    };
  }, [selectedWardId]);

  const availableYears = useMemo(() => {
    const years = new Set<string>();
    (heatmap?.available_dates ?? []).forEach((d) => years.add(d.slice(0, 4)));
    return Array.from(years).sort((a, b) => b.localeCompare(a));
  }, [heatmap]);

  const filteredDates = useMemo(() => {
    const dates = heatmap?.available_dates ?? [];
    if (!selectedYear) return dates;
    return dates.filter((dt) => dt.startsWith(selectedYear));
  }, [heatmap, selectedYear]);

  const allWardOptions = useMemo(() => {
    if (cityWards.length > 0) {
      return cityWards.map((w) => ({
        ward_id: w.ward_id,
        ward_name: w.ward_name,
      }));
    }
    return (heatmap?.feature_collection.features ?? []).map((f) => ({
      ward_id: f.properties.ward_id,
      ward_name: f.properties.ward_name,
    }));
  }, [cityWards, heatmap]);

  const hasActiveFilters = Boolean(selectedYear || selectedDate || filterWardId || hotspotOnly);

  const resetFilters = () => {
    setSelectedYear("");
    setSelectedDate("");
    setFilterWardId(null);
    setHotspotOnly(false);
    setSelectedWardId(null);
  };

  if (!cityId) {
    return (
      <Card>
        <CardContent className="p-6 text-sm text-slate-600">
          Select or create a city in Data Management to explore its geographical heat map.
        </CardContent>
      </Card>
    );
  }

  return (
    <div className="space-y-5">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            Interactive Geographical Heat Map
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            Click any ward polygon to inspect Land Surface Temperature, NDVI, vegetation, and historical trends.
          </p>
        </div>

        <div className="flex items-center gap-2 text-xs text-slate-600">
          <span className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 shadow-sm">
            Showing <b>{heatmap?.ward_count ?? 0}</b> wards &middot;{" "}
            <b className="text-orange-600">{heatmap?.hotspot_count ?? 0}</b> hotspots
          </span>
        </div>
      </div>

      {onAskAi && heatmap?.city && (
        <AIQuickAdvisor
          cityName={heatmap.city.city_name}
          wardId={selectedWardId ?? filterWardId}
          wardName={
            allWardOptions.find((w) => w.ward_id === (selectedWardId ?? filterWardId))
              ?.ward_name ?? null
          }
          onAskAi={onAskAi}
        />
      )}

      {/* Controls & Layer Switcher */}
      <Card>
        <CardContent className="flex flex-wrap items-center justify-between gap-3 p-4">
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="mr-1 flex items-center gap-1 text-xs font-semibold text-slate-600">
              <Layers className="h-3.5 w-3.5" /> Layer:
            </span>
            {LAYER_OPTIONS.map((opt) => (
              <Button
                key={opt.id}
                type="button"
                size="sm"
                variant={layerMode === opt.id ? "default" : "outline"}
                onClick={() => setLayerMode(opt.id)}
              >
                {opt.label}
              </Button>
            ))}
            <Button
              type="button"
              size="sm"
              variant={showThermalCircles ? "secondary" : "outline"}
              onClick={() => setShowThermalCircles((prev) => !prev)}
            >
              {showThermalCircles ? "Thermal Overlays: On" : "Thermal Overlays: Off"}
            </Button>
          </div>

          <div className="flex flex-wrap items-center gap-2">
            <Select
              aria-label="Filter by Year"
              value={selectedYear}
              onChange={(e) => {
                const yr = e.target.value;
                setSelectedYear(yr);
                if (selectedDate && (!yr || !selectedDate.startsWith(yr))) {
                  setSelectedDate("");
                }
              }}
              className="h-8 text-xs"
            >
              <option value="">All Years</option>
              {availableYears.map((yr) => (
                <option key={yr} value={yr}>
                  Year {yr}
                </option>
              ))}
            </Select>

            <Select
              aria-label="Filter by Observation Date"
              value={selectedDate}
              onChange={(e) => {
                const dt = e.target.value;
                setSelectedDate(dt);
                if (dt) setSelectedYear(dt.slice(0, 4));
              }}
              className="h-8 text-xs"
            >
              <option value="">
                {selectedYear
                  ? `Latest in ${selectedYear} (${heatmap?.selected_date ?? "—"})`
                  : `Latest Snapshot (${heatmap?.selected_date ?? "—"})`}
              </option>
              {filteredDates.map((dt) => (
                <option key={dt} value={dt}>
                  {dt}
                </option>
              ))}
            </Select>

            <Select
              aria-label="Filter by Ward"
              value={filterWardId ?? ""}
              onChange={(e) => {
                const v = e.target.value ? Number(e.target.value) : null;
                setFilterWardId(v);
                setSelectedWardId(v);
              }}
              className="h-8 text-xs"
            >
              <option value="">All Wards</option>
              {allWardOptions.map((w) => (
                <option key={w.ward_id} value={w.ward_id}>
                  {w.ward_name}
                </option>
              ))}
            </Select>

            <Button
              type="button"
              size="sm"
              variant={hotspotOnly ? "destructive" : "outline"}
              onClick={() => setHotspotOnly((prev) => !prev)}
            >
              <Flame className="h-3.5 w-3.5" />
              {hotspotOnly ? "Hotspots Only" : "All Areas"}
            </Button>

            {hasActiveFilters && (
              <Button
                type="button"
                size="sm"
                variant="ghost"
                onClick={resetFilters}
                title="Reset all map filters"
              >
                <RotateCcw className="h-3.5 w-3.5" />
                Reset Filters
              </Button>
            )}
          </div>
        </CardContent>
      </Card>

      {error && (
        <Card className="border-red-200 bg-red-50">
          <CardContent className="p-4 text-xs text-red-700">{error}</CardContent>
        </Card>
      )}

      {!loading && heatmap && heatmap.feature_collection.features.length === 0 && hasActiveFilters && (
        <Card className="border-amber-200 bg-amber-50/70">
          <CardContent className="flex flex-wrap items-center justify-between gap-3 p-4 text-xs text-amber-900">
            <div className="flex items-center gap-2">
              <Info className="h-4 w-4 shrink-0 text-amber-600" />
              <span>
                No wards match the active filter combination
                {hotspotOnly ? " (Hotspots Only is enabled)" : ""}.
              </span>
            </div>
            <Button type="button" size="sm" variant="outline" onClick={resetFilters}>
              Reset Filters
            </Button>
          </CardContent>
        </Card>
      )}

      {/* Map + Legend + Clickable Ward Inspector */}
      <div className="grid gap-6 lg:grid-cols-3">
        <div className="space-y-3 lg:col-span-2">
          {loading ? (
            <div className="h-[380px] animate-pulse rounded-xl bg-slate-200/70 sm:h-[540px]" />
          ) : (
            <UrbanHeatMap
              features={heatmap?.feature_collection.features ?? []}
              centerLat={heatmap?.city.center_lat ?? 20.5}
              centerLon={heatmap?.city.center_lon ?? 78.5}
              layerMode={layerMode}
              showThermalCircles={showThermalCircles}
              selectedWardId={selectedWardId}
              thresholds={heatmap?.thresholds_celsius ?? {}}
              onSelectWard={setSelectedWardId}
            />
          )}

          {/* Legend */}
          <Card>
            <CardContent className="flex flex-wrap items-center justify-between gap-3 p-3.5 text-xs">
              {layerMode === "vegetation" ? (
                <div className="flex flex-wrap items-center gap-3">
                  <span className="font-semibold text-slate-700">Vegetation Coverage Legend:</span>
                  <span className="flex items-center gap-1.5">
                    <span className="h-3 w-3 rounded bg-amber-500" /> &lt;15% (Sparse)
                  </span>
                  <span className="flex items-center gap-1.5">
                    <span className="h-3 w-3 rounded bg-lime-500" /> 15–25%
                  </span>
                  <span className="flex items-center gap-1.5">
                    <span className="h-3 w-3 rounded bg-emerald-500" /> 25–40%
                  </span>
                  <span className="flex items-center gap-1.5">
                    <span className="h-3 w-3 rounded bg-emerald-700" /> &ge;40% (Dense)
                  </span>
                </div>
              ) : layerMode === "ndvi" ? (
                <div className="flex flex-wrap items-center gap-3">
                  <span className="font-semibold text-slate-700">NDVI Legend:</span>
                  <span className="flex items-center gap-1.5">
                    <span className="h-3 w-3 rounded bg-orange-600" /> &lt;0.18 (Barren/Built)
                  </span>
                  <span className="flex items-center gap-1.5">
                    <span className="h-3 w-3 rounded bg-yellow-400" /> 0.18–0.30
                  </span>
                  <span className="flex items-center gap-1.5">
                    <span className="h-3 w-3 rounded bg-emerald-500" /> 0.30–0.45
                  </span>
                  <span className="flex items-center gap-1.5">
                    <span className="h-3 w-3 rounded bg-emerald-800" /> &ge;0.45 (Healthy Canopy)
                  </span>
                </div>
              ) : (
                <div className="flex flex-wrap items-center gap-3">
                  <span className="font-semibold text-slate-700">Surface Temp (LST) Legend:</span>
                  <span className="flex items-center gap-1.5">
                    <span className="h-3 w-3 rounded bg-emerald-500" /> Cool (&lt;
                    {heatmap?.thresholds_celsius.moderately_warm ?? 34}°C)
                  </span>
                  <span className="flex items-center gap-1.5">
                    <span className="h-3 w-3 rounded bg-yellow-500" /> Moderately Warm (
                    {heatmap?.thresholds_celsius.moderately_warm ?? 34}–
                    {heatmap?.thresholds_celsius.hot ?? 38}°C)
                  </span>
                  <span className="flex items-center gap-1.5">
                    <span className="h-3 w-3 rounded bg-orange-500" /> Hot (
                    {heatmap?.thresholds_celsius.hot ?? 38}–
                    {heatmap?.thresholds_celsius.extremely_hot ?? 42}°C)
                  </span>
                  <span className="flex items-center gap-1.5">
                    <span className="h-3 w-3 rounded bg-red-600" /> Extremely Hot (&ge;
                    {heatmap?.thresholds_celsius.extremely_hot ?? 42}°C)
                  </span>
                </div>
              )}
              <span className="text-[11px] text-slate-500">
                Observation date: {heatmap?.selected_date ?? "—"}
              </span>
            </CardContent>
          </Card>
        </div>

        {/* Ward Inspector Side Panel */}
        <Card className="h-fit">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <MapPin className="h-4 w-4 text-sky-600" />
              {wardDetail ? wardDetail.ward_name : "Ward Environmental Inspector"}
            </CardTitle>
            <CardDescription>
              {wardDetail
                ? `${wardDetail.ward_code ?? ""} · ${wardDetail.land_use_type ?? "Urban Ward"}`
                : "Click a ward polygon on the map to view full surface & vegetation diagnostics."}
            </CardDescription>
          </CardHeader>
          <CardContent>
            {wardLoading ? (
              <div className="h-64 animate-pulse rounded-lg bg-slate-100" />
            ) : !wardDetail ? (
              <div className="rounded-lg border border-dashed border-slate-200 bg-slate-50 p-6 text-center text-xs text-slate-500">
                No ward selected yet. Hover for quick stats or click any boundary polygon on the map.
              </div>
            ) : !wardDetail.latest_observation ? (
              <div className="rounded-lg border border-slate-200 bg-slate-50 p-4 text-xs text-slate-600">
                Ward boundary is loaded, but no environmental observations exist for this ward yet.
              </div>
            ) : (
              <div className="space-y-4">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span
                    className={`inline-flex rounded-full border px-2.5 py-0.5 text-xs font-semibold ${heatCategoryBadgeClasses(
                      wardDetail.latest_observation.heat_category
                    )}`}
                  >
                    {wardDetail.latest_observation.heat_category}
                  </span>
                  <span className="text-[11px] text-slate-500">
                    Obs: {wardDetail.latest_observation.observation_date}
                  </span>
                </div>

                <div className="grid grid-cols-2 gap-2.5 text-xs">
                  <div className="rounded-lg border border-slate-100 bg-slate-50 p-3">
                    <p className="flex items-center gap-1 text-slate-500">
                      <Thermometer className="h-3.5 w-3.5 text-orange-500" /> Mean LST
                    </p>
                    <p className="mt-1 text-lg font-bold text-slate-900">
                      {formatTemperature(wardDetail.latest_observation.average_lst)}
                    </p>
                  </div>
                  <div className="rounded-lg border border-slate-100 bg-slate-50 p-3">
                    <p className="text-slate-500">Max / Min LST</p>
                    <p className="mt-1 text-sm font-bold text-slate-900">
                      {formatTemperature(wardDetail.latest_observation.maximum_lst)} /{" "}
                      {formatTemperature(wardDetail.latest_observation.minimum_lst)}
                    </p>
                  </div>
                  <div className="rounded-lg border border-slate-100 bg-slate-50 p-3">
                    <p className="flex items-center gap-1 text-slate-500">
                      <Trees className="h-3.5 w-3.5 text-emerald-600" /> Vegetation
                    </p>
                    <p className="mt-1 text-lg font-bold text-emerald-700">
                      {formatPercent(wardDetail.latest_observation.vegetation_percentage)}
                    </p>
                  </div>
                  <div className="rounded-lg border border-slate-100 bg-slate-50 p-3">
                    <p className="text-slate-500">Mean NDVI</p>
                    <p className="mt-1 text-lg font-bold text-slate-900">
                      {wardDetail.latest_observation.ndvi.toFixed(3)}
                    </p>
                  </div>
                </div>

                <div className="space-y-1 rounded-lg border border-slate-100 bg-slate-50 p-3 text-xs text-slate-600">
                  <p>
                    <b>Area:</b> {wardDetail.area_sq_km ? `${wardDetail.area_sq_km} km²` : "—"}
                  </p>
                  <p>
                    <b>Population Density:</b>{" "}
                    {wardDetail.population_density
                      ? `${wardDetail.population_density.toLocaleString()}/km²`
                      : "—"}
                  </p>
                </div>

                {(onCompareWard || onAskAiAboutWard) && (
                  <div className="flex flex-wrap gap-2">
                    {onCompareWard && (
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        className="flex-1 text-xs"
                        onClick={() => onCompareWard(wardDetail.ward_id)}
                      >
                        <GitCompare className="h-3.5 w-3.5 text-sky-600" />
                        Compare Ward
                      </Button>
                    )}
                    {onAskAiAboutWard && (
                      <Button
                        type="button"
                        size="sm"
                        variant="secondary"
                        className="flex-1 text-xs"
                        onClick={() => onAskAiAboutWard(wardDetail.ward_id)}
                      >
                        <Bot className="h-3.5 w-3.5 text-emerald-600" />
                        Ask AI
                      </Button>
                    )}
                  </div>
                )}

                {wardDetail.latest_observation.hotspot_status && (
                  <div className="flex items-start gap-2 rounded-lg border border-orange-200 bg-orange-50 p-3 text-[11px] text-orange-900">
                    <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-orange-600" />
                    <span>
                      Flagged as elevated surface temperature hotspot (LST &ge;{" "}
                      {heatmap?.thresholds_celsius.hot ?? 38}°C). Note: surface LST is distinct from
                      shaded pedestrian air temperature.
                    </span>
                  </div>
                )}

                {/* Inline AI Ward Diagnosis & Prescription */}
                <div className="space-y-2 rounded-lg border border-emerald-200 bg-emerald-50/60 p-3 text-xs">
                  <div className="flex items-center justify-between gap-2">
                    <span className="flex items-center gap-1.5 font-semibold text-emerald-950">
                      <Sparkles className="h-3.5 w-3.5 text-emerald-600" />
                      AI Ward Cooling Prescription
                    </span>
                    <span className="rounded bg-white px-1.5 py-0.5 text-[10px] font-medium text-emerald-700">
                      {wardPrescription?.ai_powered ? "AI Diagnosis" : "Data Grounded"}
                    </span>
                  </div>
                  {rxLoading ? (
                    <div className="h-12 animate-pulse rounded bg-emerald-100/70" />
                  ) : wardPrescription ? (
                    <div className="space-y-2 text-[11px] text-slate-700">
                      <SimpleMarkdown content={wardPrescription.diagnosis} />
                      {wardPrescription.interventions.slice(0, 2).map((item, idx) => (
                        <div key={idx} className="rounded border border-emerald-100 bg-white p-2">
                          <div className="flex items-center justify-between gap-1 font-semibold text-slate-900">
                            <span>{renderInlineMarkdown(item.title)}</span>
                            <span className="text-[10px] text-emerald-700">{item.priority}</span>
                          </div>
                          <p className="mt-0.5 text-slate-600">{renderInlineMarkdown(item.detail)}</p>
                        </div>
                      ))}
                      {onAskAi && wardPrescription.follow_up_prompts.length > 0 && (
                        <button
                          type="button"
                          onClick={() =>
                            onAskAi(wardPrescription.follow_up_prompts[0], wardDetail.ward_id)
                          }
                          className="text-[11px] font-medium text-emerald-700 hover:underline"
                        >
                          &rarr; {wardPrescription.follow_up_prompts[0]}
                        </button>
                      )}
                    </div>
                  ) : null}
                </div>

                <div>
                  <p className="mb-2 text-xs font-semibold text-slate-800">
                    Historical Mean LST Trend ({wardDetail.history.length} observations)
                  </p>
                  <div className="h-44 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <LineChart data={wardDetail.history}>
                        <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                        <XAxis dataKey="observation_date" tick={{ fontSize: 10 }} />
                        <YAxis tick={{ fontSize: 10 }} unit="°C" width={36} />
                        <Tooltip />
                        <Line
                          type="monotone"
                          dataKey="average_lst"
                          name="Mean LST"
                          stroke="#ea580c"
                          strokeWidth={2}
                          dot={{ r: 2.5 }}
                        />
                      </LineChart>
                    </ResponsiveContainer>
                  </div>
                </div>
              </div>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
