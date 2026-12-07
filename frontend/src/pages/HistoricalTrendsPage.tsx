import { useEffect, useState } from "react";
import { AlertCircle, CalendarRange, TrendingUp } from "lucide-react";
import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { apiClient } from "@/api/client";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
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
import { formatPercent, formatTemperature } from "@/lib/utils";
import type { HistoricalAnalysisResponse, WardSummaryOut } from "@/types/api";

interface HistoricalTrendsPageProps {
  cityId: number | null;
  globalStartDate: string;
  globalEndDate: string;
}

const LINE_PALETTE = ["#dc2626", "#0284c7", "#10b981", "#f59e0b", "#7c3aed"];

export function HistoricalTrendsPage({
  cityId,
  globalStartDate,
  globalEndDate,
}: HistoricalTrendsPageProps) {
  const [wards, setWards] = useState<WardSummaryOut[]>([]);
  const [selectedWardIds, setSelectedWardIds] = useState<number[]>([]);
  const [startDate, setStartDate] = useState(globalStartDate);
  const [endDate, setEndDate] = useState(globalEndDate);
  const [granularity, setGranularity] = useState<"monthly" | "yearly">("monthly");

  const [history, setHistory] = useState<HistoricalAnalysisResponse | null>(null);
  const [loading, setLoading] = useState(false);

  useEffect(() => {
    setStartDate(globalStartDate);
    setEndDate(globalEndDate);
  }, [globalStartDate, globalEndDate]);

  useEffect(() => {
    if (!cityId) return;
    let active = true;
    apiClient.getCityWards(cityId).then((list) => {
      if (!active) return;
      setWards(list);
      if (list.length >= 2) {
        const sorted = [...list].sort(
          (a, b) => (b.latest_average_lst ?? 0) - (a.latest_average_lst ?? 0)
        );
        setSelectedWardIds([sorted[0].ward_id, sorted[sorted.length - 1].ward_id]);
      } else if (list.length === 1) {
        setSelectedWardIds([list[0].ward_id]);
      }
    });
    return () => {
      active = false;
    };
  }, [cityId]);

  useEffect(() => {
    if (!cityId) return;
    let active = true;
    setLoading(true);
    apiClient
      .getMultiWardHistory(cityId, {
        wardIds: selectedWardIds.length > 0 ? selectedWardIds : undefined,
        startDate: startDate || undefined,
        endDate: endDate || undefined,
      })
      .then((res) => {
        if (active) setHistory(res);
      })
      .finally(() => {
        if (active) setLoading(false);
      });
    return () => {
      active = false;
    };
  }, [cityId, selectedWardIds, startDate, endDate]);

  const toggleWard = (wardId: number) => {
    setSelectedWardIds((prev) =>
      prev.includes(wardId) ? prev.filter((id) => id !== wardId) : [...prev, wardId].slice(0, 5)
    );
  };

  if (!cityId) {
    return (
      <Card>
        <CardContent className="p-6 text-sm text-slate-600">
          Select a city from the top bar to inspect historical temperature and vegetation records.
        </CardContent>
      </Card>
    );
  }

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            Historical Temperature &amp; Vegetation Trends
          </h1>
          <p className="mt-1 text-sm text-slate-500">
            Compare monthly and yearly observations across wards. Missing periods are flagged explicitly and never fabricated.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Button
            type="button"
            size="sm"
            variant={granularity === "monthly" ? "default" : "outline"}
            onClick={() => setGranularity("monthly")}
          >
            Monthly Series
          </Button>
          <Button
            type="button"
            size="sm"
            variant={granularity === "yearly" ? "default" : "outline"}
            onClick={() => setGranularity("yearly")}
          >
            Yearly Averages
          </Button>
        </div>
      </div>

      {/* Filters & Ward Selector */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <CalendarRange className="h-4 w-4 text-sky-600" />
            Ward &amp; Date Range Selection
          </CardTitle>
          <CardDescription>
            Select individual or multiple wards (up to 5) or clear selection to view city-wide averages.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          <div className="flex flex-wrap items-center gap-2">
            <Input
              type="date"
              value={startDate}
              onChange={(e) => setStartDate(e.target.value)}
              className="h-8 w-[145px] text-xs"
            />
            <span className="text-xs text-slate-400">to</span>
            <Input
              type="date"
              value={endDate}
              onChange={(e) => setEndDate(e.target.value)}
              className="h-8 w-[145px] text-xs"
            />
            {(startDate || endDate) && (
              <Button
                type="button"
                size="sm"
                variant="ghost"
                onClick={() => {
                  setStartDate("");
                  setEndDate("");
                }}
              >
                Reset Dates
              </Button>
            )}
            {selectedWardIds.length > 0 && (
              <Button
                type="button"
                size="sm"
                variant="outline"
                onClick={() => setSelectedWardIds([])}
              >
                Show All Wards (City Mean)
              </Button>
            )}
          </div>

          <div className="flex flex-wrap gap-2">
            {wards.map((w) => {
              const active = selectedWardIds.includes(w.ward_id);
              return (
                <button
                  key={w.ward_id}
                  type="button"
                  onClick={() => toggleWard(w.ward_id)}
                  className={`rounded-full border px-3 py-1 text-xs font-medium transition-colors ${
                    active
                      ? "border-sky-600 bg-sky-600 text-white"
                      : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
                  }`}
                >
                  {w.ward_name}
                </button>
              );
            })}
          </div>
        </CardContent>
      </Card>

      {/* Missing Observation Periods Warning */}
      {history && history.missing_months.length > 0 && (
        <Card className="border-amber-200 bg-amber-50/70">
          <CardContent className="flex items-start gap-2.5 p-4 text-xs text-amber-900">
            <AlertCircle className="mt-0.5 h-4 w-4 shrink-0 text-amber-600" />
            <div>
              <p className="font-semibold">Missing Observation Periods Detected</p>
              <p className="mt-0.5">{history.missing_periods_note}</p>
              <div className="mt-2 flex flex-wrap gap-1.5">
                {history.missing_months.map((m) => (
                  <Badge key={m} variant="warning">
                    {m}
                  </Badge>
                ))}
              </div>
            </div>
          </CardContent>
        </Card>
      )}

      {loading ? (
        <div className="h-80 animate-pulse rounded-xl bg-slate-200/70" />
      ) : !history || !history.has_data ? (
        <Card>
          <CardContent className="p-6 text-sm text-slate-600">
            No historical observations match the selected wards and date range.
          </CardContent>
        </Card>
      ) : (
        <>
          {/* Multi-ward or Aggregate Charts */}
          <div className="grid gap-6 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2">
                  <TrendingUp className="h-4 w-4 text-orange-600" />
                  {granularity === "monthly"
                    ? "Observed LST Trajectory by Ward / Period"
                    : "Yearly Average LST Comparison"}
                </CardTitle>
                <CardDescription>
                  Observed dates from {history.earliest_observation_date} to{" "}
                  {history.latest_observation_date} ({history.total_observations} records)
                </CardDescription>
              </CardHeader>
              <CardContent className="h-80">
                <ResponsiveContainer width="100%" height="100%">
                  {granularity === "yearly" ? (
                    <BarChart data={history.yearly_series}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis dataKey="year" tick={{ fontSize: 12 }} />
                      <YAxis unit="°C" tick={{ fontSize: 12 }} />
                      <Tooltip />
                      <Legend />
                      <Bar dataKey="average_lst" name="Mean LST (°C)" fill="#f97316" radius={[4, 4, 0, 0]} />
                      <Bar dataKey="maximum_lst" name="Peak LST (°C)" fill="#dc2626" radius={[4, 4, 0, 0]} />
                      <Bar dataKey="minimum_lst" name="Min LST (°C)" fill="#0284c7" radius={[4, 4, 0, 0]} />
                    </BarChart>
                  ) : selectedWardIds.length > 0 ? (
                    <LineChart data={history.ward_comparison_timeline}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis dataKey="observation_date" tick={{ fontSize: 11 }} />
                      <YAxis unit="°C" tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Legend />
                      {history.wards.map((w, idx) => (
                        <Line
                          key={w.ward_id}
                          type="monotone"
                          dataKey={`lst_${w.ward_id}`}
                          name={w.ward_name}
                          stroke={LINE_PALETTE[idx % LINE_PALETTE.length]}
                          strokeWidth={2}
                          dot={{ r: 3 }}
                          connectNulls={false}
                        />
                      ))}
                    </LineChart>
                  ) : (
                    <LineChart data={history.monthly_series}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis dataKey="period" tick={{ fontSize: 11 }} />
                      <YAxis unit="°C" tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Legend />
                      <Line type="monotone" dataKey="maximum_lst" name="Max LST" stroke="#dc2626" strokeWidth={2} />
                      <Line type="monotone" dataKey="average_lst" name="Mean LST" stroke="#f97316" strokeWidth={2.5} />
                      <Line type="monotone" dataKey="minimum_lst" name="Min LST" stroke="#0284c7" strokeWidth={2} />
                    </LineChart>
                  )}
                </ResponsiveContainer>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle>
                  {granularity === "monthly"
                    ? "Vegetation Coverage Trajectory (%)"
                    : "Yearly Average Vegetation (%)"}
                </CardTitle>
                <CardDescription>
                  Tracks vegetative greenness changes over actual observation dates
                </CardDescription>
              </CardHeader>
              <CardContent className="h-80">
                <ResponsiveContainer width="100%" height="100%">
                  {granularity === "yearly" ? (
                    <BarChart data={history.yearly_series}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis dataKey="year" tick={{ fontSize: 12 }} />
                      <YAxis unit="%" tick={{ fontSize: 12 }} />
                      <Tooltip />
                      <Legend />
                      <Bar
                        dataKey="average_vegetation_percentage"
                        name="Mean Vegetation (%)"
                        fill="#10b981"
                        radius={[4, 4, 0, 0]}
                      />
                    </BarChart>
                  ) : selectedWardIds.length > 0 ? (
                    <LineChart data={history.ward_comparison_timeline}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis dataKey="observation_date" tick={{ fontSize: 11 }} />
                      <YAxis unit="%" tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Legend />
                      {history.wards.map((w, idx) => (
                        <Line
                          key={w.ward_id}
                          type="monotone"
                          dataKey={`veg_${w.ward_id}`}
                          name={w.ward_name}
                          stroke={LINE_PALETTE[idx % LINE_PALETTE.length]}
                          strokeWidth={2}
                          dot={{ r: 3 }}
                          connectNulls={false}
                        />
                      ))}
                    </LineChart>
                  ) : (
                    <LineChart data={history.monthly_series}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#e2e8f0" />
                      <XAxis dataKey="period" tick={{ fontSize: 11 }} />
                      <YAxis unit="%" tick={{ fontSize: 11 }} />
                      <Tooltip />
                      <Legend />
                      <Line
                        type="monotone"
                        dataKey="average_vegetation_percentage"
                        name="Mean Vegetation %"
                        stroke="#10b981"
                        strokeWidth={2.5}
                      />
                    </LineChart>
                  )}
                </ResponsiveContainer>
              </CardContent>
            </Card>
          </div>

          {/* Earliest-to-Latest Observed Ward Changes */}
          <Card>
            <CardHeader>
              <CardTitle>Observed Period-over-Period Ward Changes</CardTitle>
              <CardDescription>
                Compares each ward&apos;s earliest recorded observation against its latest observation in the selected window
              </CardDescription>
            </CardHeader>
            <CardContent>
              <Table>
                <TableHeader>
                  <TableRow>
                    <TableHead>Ward</TableHead>
                    <TableHead>Records</TableHead>
                    <TableHead>Earliest Obs</TableHead>
                    <TableHead>Latest Obs</TableHead>
                    <TableHead>LST Change</TableHead>
                    <TableHead>Vegetation Change</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {history.ward_summaries.map((ws) => (
                    <TableRow key={ws.ward_id}>
                      <TableCell className="font-medium text-slate-900">{ws.ward_name}</TableCell>
                      <TableCell>{ws.observation_count}</TableCell>
                      <TableCell className="text-xs">
                        {formatTemperature(ws.earliest_lst)} ({ws.earliest_date})
                      </TableCell>
                      <TableCell className="text-xs">
                        {formatTemperature(ws.latest_lst)} ({ws.latest_date})
                      </TableCell>
                      <TableCell
                        className={`font-semibold ${
                          ws.lst_change > 0 ? "text-red-600" : "text-emerald-700"
                        }`}
                      >
                        {ws.lst_change >= 0 ? "+" : ""}
                        {ws.lst_change.toFixed(2)}°C
                      </TableCell>
                      <TableCell
                        className={`font-semibold ${
                          ws.vegetation_change_pct < 0 ? "text-orange-600" : "text-emerald-700"
                        }`}
                      >
                        {ws.vegetation_change_pct >= 0 ? "+" : ""}
                        {formatPercent(ws.vegetation_change_pct)}
                      </TableCell>
                    </TableRow>
                  ))}
                </TableBody>
              </Table>
            </CardContent>
          </Card>
        </>
      )}
    </div>
  );
}
