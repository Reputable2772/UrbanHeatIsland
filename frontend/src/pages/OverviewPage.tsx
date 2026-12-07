import { useMemo, useState } from "react";
import {
  AlertTriangle,
  CalendarClock,
  Flame,
  Info,
  Layers,
  Search,
  Thermometer,
  ThermometerSnowflake,
  ThermometerSun,
  Trees,
} from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Cell,
  Legend,
  Line,
  LineChart,
  Pie,
  PieChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { formatPercent, formatTemperature, heatCategoryBadgeClasses } from "@/lib/utils";
import type { DashboardResponse } from "@/types/api";

interface OverviewPageProps {
  dashboard: DashboardResponse | null;
  loading: boolean;
  error: string | null;
  onGoToSettings: () => void;
  onGoToDataManagement?: () => void;
  onInspectWardOnMap?: (wardId: number) => void;
  onResetDates?: () => void;
}

const HOTSPOT_COLORS: Record<string, string> = {
  green: "#10b981",
  amber: "#f59e0b",
  orange: "#f97316",
  red: "#dc2626",
};

export function OverviewPage({
  dashboard,
  loading,
  error,
  onGoToSettings,
  onGoToDataManagement,
  onInspectWardOnMap,
  onResetDates,
}: OverviewPageProps) {
  const [wardQuery, setWardQuery] = useState("");

  const vegetationBarData = useMemo(() => {
    const items = dashboard?.vegetation_chart ?? [];
    if (items.length <= 24) return items;
    return [...items.slice(0, 12), ...items.slice(-12)];
  }, [dashboard?.vegetation_chart]);

  const filteredRanking = useMemo(() => {
    const rows = dashboard?.ward_ranking ?? [];
    const q = wardQuery.trim().toLowerCase();
    if (!q) return rows;
    return rows.filter((w) => w.ward_name.toLowerCase().includes(q));
  }, [dashboard?.ward_ranking, wardQuery]);

  if (loading) {
    return (
      <div className="space-y-4">
        <div className="h-24 animate-pulse rounded-xl bg-slate-200/70" />
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          {[1, 2, 3, 4].map((idx) => (
            <div key={idx} className="h-28 animate-pulse rounded-xl bg-slate-200/70" />
          ))}
        </div>
      </div>
    );
  }

  if (error) {
    return (
      <Card className="border-red-200 bg-red-50/60">
        <CardContent className="flex items-start gap-3 p-5">
          <AlertTriangle className="mt-0.5 h-5 w-5 text-red-600" />
          <div>
            <p className="text-sm font-semibold text-red-900">Unable to load dashboard data</p>
            <p className="mt-1 text-xs text-red-700">{error}</p>
          </div>
        </CardContent>
      </Card>
    );
  }

  if (!dashboard || !dashboard.has_data) {
    const isFilteredOut = Boolean(dashboard && dashboard.city.observation_count > 0);
    return (
      <div className="space-y-6">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            {dashboard ? `${dashboard.city.city_name} – Overview` : "City Overview"}
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            Urban Heat Island monitoring &amp; environmental decision support.
          </p>
        </div>

        <Card className="border-sky-200 bg-sky-50/50">
          <CardContent className="flex flex-col gap-3 p-6 sm:flex-row sm:items-center sm:justify-between">
            <div className="flex items-start gap-3">
              <Info className="mt-0.5 h-5 w-5 shrink-0 text-sky-700" />
              <div>
                <h2 className="text-sm font-semibold text-slate-900">
                  {isFilteredOut
                    ? "No Observations Match the Selected Date Filter"
                    : "No Environmental Datasets Loaded Yet"}
                </h2>
                <p className="mt-1 max-w-2xl text-xs leading-relaxed text-slate-600">
                  {isFilteredOut && dashboard
                    ? `${dashboard.city.city_name} has ${dashboard.city.observation_count} stored observations (latest observation date: ${dashboard.city.latest_observation_date ?? "—"}), but none fall within ${dashboard.date_filter_start ?? "earliest"} to ${dashboard.date_filter_end ?? "latest"}. Clear the top-bar date filter to inspect all records.`
                    : "Upload ward GeoJSON boundaries and CSV observations in Data Management, or reload the default real-world cities."}
                </p>
              </div>
            </div>
            <div className="flex shrink-0 flex-wrap gap-2">
              {isFilteredOut && onResetDates ? (
                <button
                  type="button"
                  onClick={onResetDates}
                  className="rounded-lg bg-emerald-600 px-3.5 py-2 text-xs font-medium text-white hover:bg-emerald-700"
                >
                  Reset Date Filter
                </button>
              ) : onGoToDataManagement ? (
                <button
                  type="button"
                  onClick={onGoToDataManagement}
                  className="rounded-lg bg-emerald-600 px-3.5 py-2 text-xs font-medium text-white hover:bg-emerald-700"
                >
                  Open Data Management
                </button>
              ) : null}
              <button
                type="button"
                onClick={onGoToSettings}
                className="rounded-lg border border-sky-300 bg-white px-3.5 py-2 text-xs font-medium text-sky-800 hover:bg-sky-50"
              >
                Inspect System Status
              </button>
            </div>
          </CardContent>
        </Card>

        <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
          {[
            { label: "Average LST", value: "—", icon: Thermometer },
            { label: "Highest Recorded LST", value: "—", icon: ThermometerSun },
            { label: "Lowest Recorded LST", value: "—", icon: ThermometerSnowflake },
            { label: "Wards Analyzed", value: "0", icon: Layers },
            { label: "Heat Hotspots", value: "0", icon: Flame },
            { label: "Avg Vegetation Coverage", value: "—", icon: Trees },
            { label: "Latest Observation Date", value: "—", icon: CalendarClock },
          ].map((kpi) => {
            const Icon = kpi.icon;
            return (
              <Card key={kpi.label}>
                <CardContent className="flex items-center justify-between p-5">
                  <div>
                    <p className="text-xs font-medium text-slate-500">{kpi.label}</p>
                    <p className="mt-1 text-2xl font-bold text-slate-900">{kpi.value}</p>
                  </div>
                  <div className="rounded-lg bg-slate-100 p-2.5 text-slate-500">
                    <Icon className="h-5 w-5" />
                  </div>
                </CardContent>
              </Card>
            );
          })}
        </div>
      </div>
    );
  }

  const { city, stats } = dashboard;

  return (
    <div className="space-y-6">
      {/* Page Title & Provenance Banner */}
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <h1 className="text-2xl font-bold tracking-tight text-slate-900">
              {city.city_name} – Overview
            </h1>
            <Badge variant={city.is_demonstration ? "warning" : "info"}>
              {city.is_demonstration ? "Synthetic Demonstration Dataset" : "Uploaded Satellite/Field Data"}
            </Badge>
          </div>
          <p className="mt-1 text-sm text-slate-500">
            {city.state}, {city.country} &middot; Sources: {dashboard.data_provenance.join(", ")}
          </p>
        </div>
        <div className="rounded-lg border border-slate-200 bg-white px-3.5 py-2 text-xs text-slate-600 shadow-sm">
          <span className="font-medium text-slate-800">Observations:</span>{" "}
          {stats.total_observations} records ({stats.earliest_observation_date ?? "—"} to{" "}
          {stats.latest_observation_date ?? "—"})
        </div>
      </div>

      {/* 7 Required KPI Cards */}
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <Card>
          <CardContent className="flex items-center justify-between p-5">
            <div>
              <p className="text-xs font-medium text-slate-500">Average Land Surface Temp</p>
              <p className="mt-1 text-2xl font-bold text-slate-900">
                {formatTemperature(stats.average_lst)}
              </p>
              <p className="mt-1 text-[11px] text-slate-500">Mean across analyzed wards</p>
            </div>
            <div className="rounded-lg bg-orange-50 p-2.5 text-orange-600">
              <Thermometer className="h-5 w-5" />
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="flex items-center justify-between p-5">
            <div>
              <p className="text-xs font-medium text-slate-500">Highest Recorded LST</p>
              <p className="mt-1 text-2xl font-bold text-red-600">
                {formatTemperature(stats.highest_lst)}
              </p>
              <p className="mt-1 text-[11px] text-slate-500">
                {stats.highest_lst_ward ?? "—"}
              </p>
            </div>
            <div className="rounded-lg bg-red-50 p-2.5 text-red-600">
              <ThermometerSun className="h-5 w-5" />
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="flex items-center justify-between p-5">
            <div>
              <p className="text-xs font-medium text-slate-500">Lowest Recorded LST</p>
              <p className="mt-1 text-2xl font-bold text-sky-700">
                {formatTemperature(stats.lowest_lst)}
              </p>
              <p className="mt-1 text-[11px] text-slate-500">
                {stats.lowest_lst_ward ?? "—"}
              </p>
            </div>
            <div className="rounded-lg bg-sky-50 p-2.5 text-sky-600">
              <ThermometerSnowflake className="h-5 w-5" />
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="flex items-center justify-between p-5">
            <div>
              <p className="text-xs font-medium text-slate-500">Total Wards Analyzed</p>
              <p className="mt-1 text-2xl font-bold text-slate-900">
                {stats.total_wards_analyzed}
              </p>
              <p className="mt-1 text-[11px] text-slate-500">With valid LST records</p>
            </div>
            <div className="rounded-lg bg-slate-100 p-2.5 text-slate-700">
              <Layers className="h-5 w-5" />
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="flex items-center justify-between p-5">
            <div>
              <p className="text-xs font-medium text-slate-500">Heat Hotspots</p>
              <p className="mt-1 text-2xl font-bold text-orange-600">{stats.hotspot_count}</p>
              <p className="mt-1 text-[11px] text-slate-500">Wards in Hot / Extremely Hot</p>
            </div>
            <div className="rounded-lg bg-orange-50 p-2.5 text-orange-600">
              <Flame className="h-5 w-5" />
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardContent className="flex items-center justify-between p-5">
            <div>
              <p className="text-xs font-medium text-slate-500">Avg Vegetation Coverage</p>
              <p className="mt-1 text-2xl font-bold text-emerald-700">
                {formatPercent(stats.average_vegetation_percentage)}
              </p>
              <p className="mt-1 text-[11px] text-slate-500">
                Mean NDVI: {stats.average_ndvi !== null ? stats.average_ndvi.toFixed(3) : "—"}
              </p>
            </div>
            <div className="rounded-lg bg-emerald-50 p-2.5 text-emerald-600">
              <Trees className="h-5 w-5" />
            </div>
          </CardContent>
        </Card>

        <Card className="sm:col-span-2">
          <CardContent className="flex items-center justify-between p-5">
            <div>
              <p className="text-xs font-medium text-slate-500">Latest Dataset Observation Date</p>
              <p className="mt-1 text-2xl font-bold text-slate-900">
                {stats.latest_observation_date ?? "—"}
              </p>
              <p className="mt-1 text-[11px] text-slate-500">
                All KPIs computed dynamically from stored database records
              </p>
            </div>
            <div className="rounded-lg bg-sky-50 p-2.5 text-sky-600">
              <CalendarClock className="h-5 w-5" />
            </div>
          </CardContent>
        </Card>
      </div>

      {/* Charts Row 1 */}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>City Temperature Distribution</CardTitle>
            <CardDescription>Number of wards by latest mean LST threshold band</CardDescription>
          </CardHeader>
          <CardContent className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={dashboard.temperature_distribution}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="range_label" tick={{ fontSize: 12 }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 12 }} />
                <Tooltip />
                <Bar dataKey="ward_count" name="Wards" radius={[6, 6, 0, 0]} fill="#0284c7" />
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Heat Hotspot Distribution</CardTitle>
            <CardDescription>Share of wards across thermal severity classifications</CardDescription>
          </CardHeader>
          <CardContent className="h-72">
            <ResponsiveContainer width="100%" height="100%">
              <PieChart>
                <Pie
                  data={dashboard.hotspot_distribution}
                  dataKey="count"
                  nameKey="category"
                  cx="50%"
                  cy="50%"
                  innerRadius={55}
                  outerRadius={90}
                  paddingAngle={3}
                >
                  {dashboard.hotspot_distribution.map((entry) => (
                    <Cell
                      key={entry.category}
                      fill={HOTSPOT_COLORS[entry.color_token] ?? "#64748b"}
                    />
                  ))}
                </Pie>
                <Tooltip />
                <Legend />
              </PieChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
      </div>

      {/* Charts Row 2 */}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle>Vegetation Coverage by Ward</CardTitle>
            <CardDescription>
              {dashboard.vegetation_chart.length > 24
                ? `Showing 12 highest & 12 lowest vegetation wards of ${dashboard.vegetation_chart.length}`
                : "Canopy & green cover percentage alongside mean LST"}
            </CardDescription>
          </CardHeader>
          <CardContent className="h-80">
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={vegetationBarData} margin={{ bottom: 24 }}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis
                  dataKey="ward_name"
                  tick={{ fontSize: 11 }}
                  angle={-25}
                  textAnchor="end"
                  height={60}
                />
                <YAxis tick={{ fontSize: 12 }} unit="%" />
                <Tooltip />
                <Bar
                  dataKey="vegetation_percentage"
                  name="Vegetation %"
                  fill="#10b981"
                  radius={[6, 6, 0, 0]}
                />
              </BarChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Historical Temperature Trend</CardTitle>
            <CardDescription>City-wide monthly mean, max, and min LST</CardDescription>
          </CardHeader>
          <CardContent className="h-80">
            <ResponsiveContainer width="100%" height="100%">
              <LineChart data={dashboard.historical_trend}>
                <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                <XAxis dataKey="period" tick={{ fontSize: 11 }} />
                <YAxis tick={{ fontSize: 12 }} unit="°C" />
                <Tooltip />
                <Legend />
                <Line
                  type="monotone"
                  dataKey="maximum_lst"
                  name="Max LST (°C)"
                  stroke="#dc2626"
                  strokeWidth={2}
                  dot={false}
                />
                <Line
                  type="monotone"
                  dataKey="average_lst"
                  name="Mean LST (°C)"
                  stroke="#f97316"
                  strokeWidth={2.5}
                  dot={{ r: 3 }}
                />
                <Line
                  type="monotone"
                  dataKey="minimum_lst"
                  name="Min LST (°C)"
                  stroke="#0284c7"
                  strokeWidth={2}
                  dot={false}
                />
              </LineChart>
            </ResponsiveContainer>
          </CardContent>
        </Card>
      </div>

      {/* Ward Ranking & Insights */}
      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader className="flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
            <div>
              <CardTitle>Ward Temperature Ranking</CardTitle>
              <CardDescription>
                Ordered from highest to lowest mean LST ({filteredRanking.length} of{" "}
                {dashboard.ward_ranking.length} wards · click a row to inspect on map)
              </CardDescription>
            </div>
            {dashboard.ward_ranking.length > 16 && (
              <div className="relative w-full sm:w-56">
                <Search className="pointer-events-none absolute left-2.5 top-2.5 h-3.5 w-3.5 text-slate-400" />
                <Input
                  type="text"
                  value={wardQuery}
                  onChange={(e) => setWardQuery(e.target.value)}
                  placeholder="Filter wards..."
                  className="h-8 pl-8 text-xs"
                />
              </div>
            )}
          </CardHeader>
          <CardContent>
            <div className="max-h-[420px] overflow-y-auto rounded-lg border border-slate-100">
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Rank</TableHead>
                    <TableHead>Ward</TableHead>
                    <TableHead>Mean LST</TableHead>
                    <TableHead>Max LST</TableHead>
                    <TableHead>Vegetation</TableHead>
                    <TableHead>NDVI</TableHead>
                    <TableHead>Category</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {filteredRanking.map((ward, idx) => (
                    <TableRow
                      key={ward.ward_id}
                      onClick={() => onInspectWardOnMap?.(ward.ward_id)}
                      className={onInspectWardOnMap ? "cursor-pointer hover:bg-emerald-50/60" : undefined}
                    >
                      <TableCell className="font-medium text-slate-500">#{idx + 1}</TableCell>
                      <TableCell className="font-medium text-slate-900">{ward.ward_name}</TableCell>
                      <TableCell className="font-semibold">{formatTemperature(ward.average_lst)}</TableCell>
                      <TableCell>{formatTemperature(ward.maximum_lst)}</TableCell>
                      <TableCell>{formatPercent(ward.vegetation_percentage)}</TableCell>
                      <TableCell>{ward.ndvi.toFixed(3)}</TableCell>
                      <TableCell>
                        <span
                          className={`inline-flex rounded-full border px-2 py-0.5 text-xs font-medium ${heatCategoryBadgeClasses(
                            ward.heat_category
                          )}`}
                        >
                          {ward.heat_category}
                        </span>
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </div>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Environmental Insights Summary</CardTitle>
            <CardDescription>Automatically derived from stored ward metrics</CardDescription>
          </CardHeader>
          <CardContent>
            <ul className="space-y-3 text-xs leading-relaxed text-slate-700">
              {dashboard.environmental_insights.map((insight, index) => (
                <li
                  key={index}
                  className="rounded-lg border border-slate-100 bg-slate-50 p-3"
                >
                  {insight}
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
