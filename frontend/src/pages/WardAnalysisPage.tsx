import { useEffect, useMemo, useState } from "react";
import {
  AlertTriangle,
  BarChart3,
  Flame,
  GitCompare,
  Info,
  Search,
  Trees,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  ComposedChart,
  Legend,
  Line,
  ResponsiveContainer,
  Scatter,
  Tooltip,
  XAxis,
  YAxis,
  ZAxis,
} from "recharts";

import { apiClient } from "@/api/client";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { WardMultiSelect } from "@/components/ui/WardMultiSelect";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { formatPercent, formatTemperature, heatCategoryBadgeClasses } from "@/lib/utils";
import type {
  CompareWardsResponse,
  HotspotsResponse,
  VegetationCorrelationResponse,
  WardSummaryOut,
} from "@/types/api";

interface WardAnalysisPageProps {
  cityId: number | null;
  globalStartDate: string;
  globalEndDate: string;
  focusedWardId?: number | null;
}

export function WardAnalysisPage({
  cityId,
  globalStartDate,
  globalEndDate,
  focusedWardId,
}: WardAnalysisPageProps) {
  const [wards, setWards] = useState<WardSummaryOut[]>([]);
  const [hotspots, setHotspots] = useState<HotspotsResponse | null>(null);
  const [correlation, setCorrelation] = useState<VegetationCorrelationResponse | null>(null);
  const [comparison, setComparison] = useState<CompareWardsResponse | null>(null);

  const [selectedCompareIds, setSelectedCompareIds] = useState<number[]>([]);
  const [obsDateFilter, setObsDateFilter] = useState("");
  const [minLstFilter, setMinLstFilter] = useState("");
  const [maxLstFilter, setMaxLstFilter] = useState("");
  const [thresholdFilter, setThresholdFilter] = useState("");
  const [wardSearch, setWardSearch] = useState("");
  const [sortBy, setSortBy] = useState<"rank" | "priority" | "density">("rank");

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!cityId) return;
    let active = true;
    setLoading(true);
    setError(null);

    Promise.all([
      apiClient.getCityWards(cityId),
      apiClient.getHotspots(cityId, {
        observationDate: obsDateFilter || undefined,
        minLst: minLstFilter ? Number(minLstFilter) : undefined,
        maxLst: maxLstFilter ? Number(maxLstFilter) : undefined,
        threshold: thresholdFilter ? Number(thresholdFilter) : undefined,
      }),
      apiClient.getVegetationCorrelation(cityId, {
        startDate: globalStartDate || undefined,
        endDate: globalEndDate || undefined,
      }),
    ])
      .then(([wardList, hotspotData, corrData]) => {
        if (!active) return;
        setWards(wardList);
        setHotspots(hotspotData);
        setCorrelation(corrData);
        if (wardList.length >= 2) {
          setSelectedCompareIds((prev) => {
            const validPrev = prev.filter((id) => wardList.some((w) => w.ward_id === id));
            const sorted = [...wardList].sort(
              (a, b) => (b.latest_average_lst ?? 0) - (a.latest_average_lst ?? 0)
            );
            const hasFocus = focusedWardId && wardList.some((w) => w.ward_id === focusedWardId);
            if (hasFocus) {
              const partner = sorted.find((w) => w.ward_id !== focusedWardId)?.ward_id;
              const base = validPrev.filter((id) => id !== focusedWardId);
              const next = [focusedWardId, ...(base.length > 0 ? base : partner ? [partner] : [])];
              return next.slice(0, 5);
            }
            if (validPrev.length >= 2) return validPrev;
            return [sorted[0].ward_id, sorted[sorted.length - 1].ward_id];
          });
        }
      })
      .catch((err) => {
        if (!active) return;
        setError(err instanceof Error ? err.message : "Failed to load ward analytics");
      })
      .finally(() => {
        if (active) setLoading(false);
      });

    return () => {
      active = false;
    };
  }, [cityId, obsDateFilter, minLstFilter, maxLstFilter, thresholdFilter, globalStartDate, globalEndDate, focusedWardId]);

  useEffect(() => {
    if (selectedCompareIds.length < 2) {
      setComparison(null);
      return;
    }
    let active = true;
    apiClient
      .compareWards(selectedCompareIds, {
        startDate: globalStartDate || undefined,
        endDate: globalEndDate || undefined,
      })
      .then((res) => {
        if (active) setComparison(res);
      })
      .catch(() => {
        if (active) setComparison(null);
      });
    return () => {
      active = false;
    };
  }, [selectedCompareIds, globalStartDate, globalEndDate]);

  const toggleCompareWard = (wardId: number) => {
    setSelectedCompareIds((prev) =>
      prev.includes(wardId) ? prev.filter((id) => id !== wardId) : [...prev, wardId].slice(0, 5)
    );
  };

  const filteredHotspotRows = useMemo(() => {
    const rows = hotspots?.all_wards_ranked ?? [];
    const q = wardSearch.trim().toLowerCase();
    const filtered = q
      ? rows.filter(
          (r) =>
            r.ward_name.toLowerCase().includes(q) ||
            (r.ward_code && r.ward_code.toLowerCase().includes(q))
        )
      : [...rows];
    if (sortBy === "priority") {
      filtered.sort((a, b) => b.priority_score - a.priority_score);
    } else if (sortBy === "density") {
      filtered.sort((a, b) => (b.population_density ?? -1) - (a.population_density ?? -1));
    }
    return filtered;
  }, [hotspots?.all_wards_ranked, wardSearch, sortBy]);

  const scatterWithTrend = useMemo(() => {
    const rel = correlation?.relationship;
    if (!rel) return [];
    const slope = rel.slope_lst_per_1pct_veg;
    const intercept = rel.intercept_lst;
    return rel.scatter_points.map((pt) => ({
      ...pt,
      trend_lst: Number((slope * pt.vegetation_percentage + intercept).toFixed(2)),
    }));
  }, [correlation]);

  if (!cityId) {
    return (
      <Card>
        <CardContent className="p-6 text-sm text-slate-600">
          Select a city from the top bar to inspect ward-level analytics and hotspots.
        </CardContent>
      </Card>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-2xl font-bold tracking-tight text-slate-900">
              Ward Analysis &amp; Heat Hotspot Prioritization
            </h1>
            {hotspots && (
              <Badge variant={hotspots.is_demonstration ? "warning" : "info"}>
                {hotspots.is_demonstration ? "Synthetic Demo" : "Satellite / Uploaded"}
              </Badge>
            )}
          </div>
          <p className="mt-1 text-sm text-slate-500">
            Rank heat hotspots, compare wards side-by-side, and quantify the vegetation–LST cooling relationship.
          </p>
        </div>
      </div>

      {error && (
        <Card className="border-red-200 bg-red-50">
          <CardContent className="flex items-center gap-2 p-4 text-xs text-red-800">
            <AlertTriangle className="h-4 w-4" />
            <span>{error}</span>
          </CardContent>
        </Card>
      )}

      {/* Scientific Caveat Banner */}
      {hotspots?.scientific_caveat && (
        <Card className="border-sky-200 bg-sky-50/70">
          <CardContent className="flex items-start gap-2.5 p-4 text-xs text-sky-900">
            <Info className="mt-0.5 h-4 w-4 shrink-0 text-sky-700" />
            <p>{hotspots.scientific_caveat}</p>
          </CardContent>
        </Card>
      )}

      {/* Hotspot Filters & Ranked Table */}
      <Card>
        <CardHeader>
          <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
            <div>
              <CardTitle className="flex items-center gap-2">
                <Flame className="h-4 w-4 text-orange-600" />
                Heat Hotspot Identification &amp; Prioritization
              </CardTitle>
              <CardDescription>
                Combines surface temperature severity and vegetation deficit (threshold:{" "}
                {hotspots?.hot_threshold_celsius ?? 38}°C, city mean:{" "}
                {formatTemperature(hotspots?.city_mean_lst)}).
              </CardDescription>
            </div>
            <div className="flex flex-wrap items-center gap-2 text-xs">
              {(hotspots?.all_wards_ranked?.length ?? 0) > 16 && (
                <div className="relative">
                  <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-400" />
                  <Input
                    type="text"
                    placeholder="Filter ward..."
                    value={wardSearch}
                    onChange={(e) => setWardSearch(e.target.value)}
                    className="h-8 w-[140px] pl-8 text-xs"
                  />
                </div>
              )}
              <Select
                aria-label="Sort hotspot table"
                value={sortBy}
                onChange={(e) => setSortBy(e.target.value as "rank" | "priority" | "density")}
                className="h-8 text-xs"
              >
                <option value="rank">Sort: Temp Rank</option>
                <option value="priority">Sort: Priority Score</option>
                <option value="density">Sort: Pop. Density</option>
              </Select>
              <Input
                type="date"
                aria-label="Filter hotspot date"
                value={obsDateFilter}
                onChange={(e) => setObsDateFilter(e.target.value)}
                className="h-8 w-[140px] text-xs"
              />
              <Input
                type="number"
                step="0.5"
                placeholder="Min LST °C"
                value={minLstFilter}
                onChange={(e) => setMinLstFilter(e.target.value)}
                className="h-8 w-[105px] text-xs"
              />
              <Input
                type="number"
                step="0.5"
                placeholder="Max LST °C"
                value={maxLstFilter}
                onChange={(e) => setMaxLstFilter(e.target.value)}
                className="h-8 w-[105px] text-xs"
              />
              <Input
                type="number"
                step="0.5"
                placeholder="Hot Threshold"
                value={thresholdFilter}
                onChange={(e) => setThresholdFilter(e.target.value)}
                className="h-8 w-[115px] text-xs"
              />
              {(obsDateFilter || minLstFilter || maxLstFilter || thresholdFilter) && (
                <Button
                  type="button"
                  size="sm"
                  variant="ghost"
                  onClick={() => {
                    setObsDateFilter("");
                    setMinLstFilter("");
                    setMaxLstFilter("");
                    setThresholdFilter("");
                  }}
                >
                  Clear
                </Button>
              )}
            </div>
          </div>
        </CardHeader>
        <CardContent>
          {loading ? (
            <div className="h-48 animate-pulse rounded-lg bg-slate-100" />
          ) : (
            <div className="max-h-[440px] overflow-y-auto rounded-lg border border-slate-100">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Rank</TableHead>
                    <TableHead>Ward</TableHead>
                    <TableHead>Mean LST</TableHead>
                    <TableHead>Max LST</TableHead>
                    <TableHead>Vegetation</TableHead>
                    <TableHead>Priority Score</TableHead>
                    <TableHead>Classification</TableHead>
                    <TableHead>Diagnostic Explanation</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {filteredHotspotRows.map((item) => (
                    <TableRow key={item.ward_id}>
                      <TableCell className="font-semibold text-slate-500">
                        #{item.temperature_rank}
                      </TableCell>
                      <TableCell>
                        <p className="font-medium text-slate-900">{item.ward_name}</p>
                        <p className="text-[11px] text-slate-500">
                          {item.land_use_type ?? item.ward_code ?? "—"}
                          {item.population_density != null
                            ? ` · ${item.population_density.toLocaleString()}/km²`
                            : ""}
                        </p>
                      </TableCell>
                      <TableCell className="font-semibold">
                        {formatTemperature(item.average_lst)}
                        <span className="block text-[11px] font-normal text-slate-500">
                          {item.delta_vs_city_mean >= 0 ? "+" : ""}
                          {item.delta_vs_city_mean.toFixed(1)}°C vs mean
                        </span>
                      </TableCell>
                      <TableCell>{formatTemperature(item.maximum_lst)}</TableCell>
                      <TableCell>
                        {formatPercent(item.vegetation_percentage)}
                        <span className="block text-[11px] text-slate-500">
                          NDVI {item.ndvi.toFixed(3)}
                        </span>
                      </TableCell>
                      <TableCell className="font-semibold text-slate-900">
                        {item.priority_score.toFixed(1)} / 100
                      </TableCell>
                      <TableCell>
                        <span
                          className={`inline-flex rounded-full border px-2 py-0.5 text-xs font-medium ${heatCategoryBadgeClasses(
                            item.heat_category
                          )}`}
                        >
                          {item.heat_category}
                        </span>
                      </TableCell>
                      <TableCell className="max-w-md text-xs text-slate-600">
                        <ul className="list-disc space-y-0.5 pl-4">
                          {item.reasons.slice(0, 2).map((reason, idx) => (
                            <li key={idx}>{reason}</li>
                          ))}
                        </ul>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Multi-Ward Comparison */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <GitCompare className="h-4 w-4 text-sky-600" />
            Multi-Ward Side-by-Side Comparison
          </CardTitle>
          <CardDescription>
            Select 2 to 5 wards below to compare surface temperature, vegetation coverage, and thermal spreads.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <WardMultiSelect
            wards={wards}
            selectedIds={selectedCompareIds}
            onToggle={toggleCompareWard}
            maxSelected={5}
            accent="emerald"
          />

          {comparison && (
            <div className="space-y-4">
              <div className="grid gap-3 sm:grid-cols-3">
                <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs">
                  <p className="text-slate-500">Hottest vs. Coolest Delta</p>
                  <p className="mt-1 text-lg font-bold text-orange-600">
                    {comparison.comparison_summary.temperature_difference_celsius.toFixed(2)}°C
                  </p>
                  <p className="mt-0.5 text-[11px] text-slate-600">
                    {comparison.comparison_summary.hottest_ward} vs.{" "}
                    {comparison.comparison_summary.coolest_ward}
                  </p>
                </div>
                <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs">
                  <p className="text-slate-500">Vegetation Coverage Gap</p>
                  <p className="mt-1 text-lg font-bold text-emerald-700">
                    {comparison.comparison_summary.vegetation_gap_pct.toFixed(1)}%
                  </p>
                  <p className="mt-0.5 text-[11px] text-slate-600">
                    {comparison.comparison_summary.highest_vegetation_ward} vs.{" "}
                    {comparison.comparison_summary.lowest_vegetation_ward}
                  </p>
                </div>
                <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs">
                  <p className="text-slate-500">Wards Compared</p>
                  <p className="mt-1 text-lg font-bold text-slate-900">
                    {comparison.compared_count}
                  </p>
                  <p className="mt-0.5 text-[11px] text-slate-600">Click chips above to adjust</p>
                </div>
              </div>

              <div className="h-72 w-full">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={comparison.wards}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                    <XAxis dataKey="ward_name" tick={{ fontSize: 11 }} />
                    <YAxis yAxisId="temp" unit="°C" tick={{ fontSize: 11 }} />
                    <YAxis yAxisId="veg" orientation="right" unit="%" domain={[0, 100]} tick={{ fontSize: 11 }} />
                    <Tooltip />
                    <Legend />
                    <Bar
                      yAxisId="temp"
                      dataKey="latest_average_lst"
                      name="Mean LST (°C)"
                      fill="#f97316"
                      radius={[4, 4, 0, 0]}
                    />
                    <Bar
                      yAxisId="temp"
                      dataKey="latest_maximum_lst"
                      name="Max LST (°C)"
                      fill="#dc2626"
                      radius={[4, 4, 0, 0]}
                    />
                    <Bar
                      yAxisId="veg"
                      dataKey="latest_vegetation_percentage"
                      name="Vegetation (%)"
                      fill="#10b981"
                      radius={[4, 4, 0, 0]}
                    />
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>
          )}
        </CardContent>
      </Card>

      {/* Vegetation vs Temperature Correlation */}
      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <BarChart3 className="h-4 w-4 text-emerald-600" />
              Vegetation Coverage vs. Land Surface Temperature
            </CardTitle>
            <CardDescription>
              {correlation?.relationship.interpretation ??
                "Quantifying cooling impact of vegetative canopy across wards."}
            </CardDescription>
          </CardHeader>
          <CardContent className="h-80">
            <ResponsiveContainer width="100%" height="100%">
              <ComposedChart data={scatterWithTrend} margin={{ top: 10, right: 20, bottom: 10, left: 0 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis
                  type="number"
                  dataKey="vegetation_percentage"
                  name="Vegetation"
                  unit="%"
                  tick={{ fontSize: 12 }}
                />
                <YAxis
                  type="number"
                  dataKey="average_lst"
                  name="Mean LST"
                  unit="°C"
                  domain={["auto", "auto"]}
                  tick={{ fontSize: 12 }}
                />
                <ZAxis type="category" dataKey="ward_name" name="Ward" />
                <Tooltip cursor={{ strokeDasharray: "3 3" }} />
                <Legend />
                <Scatter
                  name="Wards"
                  dataKey="average_lst"
                  fill="#0284c7"
                />
                <Line
                  type="linear"
                  dataKey="trend_lst"
                  name="Linear Cooling Trend"
                  stroke="#dc2626"
                  strokeWidth={2}
                  strokeDasharray="5 4"
                  dot={false}
                />
              </ComposedChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Trees className="h-4 w-4 text-emerald-600" />
              Vegetation Deficit Diagnostics
            </CardTitle>
            <CardDescription>
              Wards below {correlation?.vegetation_statistics.insufficient_threshold_pct ?? 15}% green cover
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 text-xs">
            <div className="grid grid-cols-2 gap-2">
              <div className="rounded-lg border border-slate-100 bg-slate-50 p-3">
                <p className="text-slate-500">Pearson r (Veg vs LST)</p>
                <p className="mt-1 text-lg font-bold text-slate-900">
                  {correlation?.relationship.pearson_r_vegetation_lst.toFixed(3) ?? "—"}
                </p>
              </div>
              <div className="rounded-lg border border-slate-100 bg-slate-50 p-3">
                <p className="text-slate-500">Cooling / +10% Veg</p>
                <p className="mt-1 text-lg font-bold text-emerald-700">
                  {correlation
                    ? `${correlation.relationship.estimated_lst_change_per_10pct_veg.toFixed(2)}°C`
                    : "—"}
                </p>
              </div>
            </div>

            <div className="space-y-2">
              <p className="font-semibold text-slate-800">
                Insufficient Vegetation Wards (
                {correlation?.vegetation_statistics.insufficient_vegetation_count ?? 0})
              </p>
              {(correlation?.vegetation_statistics.insufficient_vegetation_wards ?? []).length === 0 ? (
                <p className="text-slate-500">No wards below the 15% threshold.</p>
              ) : (
                <ul className="max-h-64 space-y-1.5 overflow-y-auto pr-1">
                  {correlation?.vegetation_statistics.insufficient_vegetation_wards.map((w) => (
                    <li
                      key={w.ward_id}
                      className="flex items-center justify-between rounded-lg border border-orange-100 bg-orange-50/70 px-3 py-2"
                    >
                      <span className="font-medium text-slate-900">{w.ward_name}</span>
                      <span className="text-orange-800">
                        {w.vegetation_percentage.toFixed(1)}% ({w.average_lst.toFixed(1)}°C)
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </div>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
