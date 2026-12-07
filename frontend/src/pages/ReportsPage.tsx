import { useEffect, useState } from "react";
import { CheckCircle2, Download, FileText, Loader2 } from "lucide-react";

import { apiClient } from "@/api/client";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import type { CityOut, ReportOut, WardSummaryOut } from "@/types/api";

interface ReportsPageProps {
  city: CityOut | null;
  globalStartDate: string;
  globalEndDate: string;
}

export function ReportsPage({ city, globalStartDate, globalEndDate }: ReportsPageProps) {
  const [wards, setWards] = useState<WardSummaryOut[]>([]);
  const [reports, setReports] = useState<ReportOut[]>([]);

  const [reportType, setReportType] = useState<"city" | "single_ward" | "multi_ward">("city");
  const [selectedWardIds, setSelectedWardIds] = useState<number[]>([]);
  const [startDate, setStartDate] = useState(globalStartDate);
  const [endDate, setEndDate] = useState(globalEndDate);
  const [customTitle, setCustomTitle] = useState("");
  const [includeAiNarrative, setIncludeAiNarrative] = useState(false);

  const [generating, setGenerating] = useState(false);
  const [latestReport, setLatestReport] = useState<ReportOut | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    setStartDate(globalStartDate);
    setEndDate(globalEndDate);
  }, [globalStartDate, globalEndDate]);

  const loadData = async (cityId: number) => {
    const [wardList, reportList] = await Promise.all([
      apiClient.getCityWards(cityId),
      apiClient.listReports(cityId),
    ]);
    setWards(wardList);
    setReports(reportList);
    if (wardList.length > 0) {
      setSelectedWardIds([wardList[0].ward_id]);
    }
  };

  useEffect(() => {
    if (!city) {
      setWards([]);
      setReports([]);
      return;
    }
    loadData(city.city_id).catch(() => undefined);
  }, [city]);

  const toggleWard = (wardId: number) => {
    if (reportType === "single_ward") {
      setSelectedWardIds([wardId]);
      return;
    }
    setSelectedWardIds((prev) =>
      prev.includes(wardId) ? prev.filter((id) => id !== wardId) : [...prev, wardId]
    );
  };

  const handleGenerate = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!city || generating) return;
    if (reportType !== "city" && selectedWardIds.length === 0) {
      setError("Please select at least one ward for a ward-level report.");
      return;
    }

    setGenerating(true);
    setError(null);
    try {
      const created = await apiClient.generateReport({
        city_id: city.city_id,
        report_type: reportType,
        ward_ids: reportType === "city" ? undefined : selectedWardIds,
        start_date: startDate || undefined,
        end_date: endDate || undefined,
        title: customTitle.trim() || undefined,
        include_ai_narrative: includeAiNarrative,
      });
      setLatestReport(created);
      const updated = await apiClient.listReports(city.city_id);
      setReports(updated);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to generate PDF report");
    } finally {
      setGenerating(false);
    }
  };

  if (!city) {
    return (
      <Card>
        <CardContent className="p-6 text-sm text-slate-600">
          Select a city from the top navigation bar to generate automated PDF environmental reports.
        </CardContent>
      </Card>
    );
  }

  return (
    <div className="space-y-6">
      <div>
        <div className="flex flex-wrap items-center gap-2">
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">
            Automated Environmental Reports
          </h1>
          <Badge variant={city.is_demonstration ? "warning" : "info"}>{city.city_name}</Badge>
        </div>
        <p className="mt-1 text-sm text-slate-500">
          Compile comprehensive 10-section PDF briefs with embedded choropleth maps, charts, hotspot tables, and mitigation plans.
        </p>
      </div>

      <div className="grid gap-6 lg:grid-cols-3">
        <Card className="lg:col-span-2">
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <FileText className="h-4 w-4 text-emerald-600" />
              Configure &amp; Generate PDF Report
            </CardTitle>
            <CardDescription>
              All statistics, charts, and ward comparisons are computed dynamically from stored database records.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleGenerate} className="space-y-4 text-xs">
              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block font-medium text-slate-700">Report Scope</label>
                  <Select
                    value={reportType}
                    onChange={(e) => {
                      const next = e.target.value as "city" | "single_ward" | "multi_ward";
                      setReportType(next);
                      if (next === "single_ward" && selectedWardIds.length > 1) {
                        setSelectedWardIds([selectedWardIds[0]]);
                      }
                    }}
                    className="w-full"
                  >
                    <option value="city">Entire City ({city.ward_count} wards)</option>
                    <option value="single_ward">Individual Ward</option>
                    <option value="multi_ward">Multiple Wards Comparison</option>
                  </Select>
                </div>

                <div>
                  <label className="mb-1 block font-medium text-slate-700">
                    Custom Report Title (optional)
                  </label>
                  <Input
                    placeholder={`UrbanHeat Environmental Report – ${city.city_name}`}
                    value={customTitle}
                    onChange={(e) => setCustomTitle(e.target.value)}
                  />
                </div>
              </div>

              <div className="grid gap-3 sm:grid-cols-2">
                <div>
                  <label className="mb-1 block font-medium text-slate-700">Start Date</label>
                  <Input
                    type="date"
                    value={startDate}
                    onChange={(e) => setStartDate(e.target.value)}
                  />
                </div>
                <div>
                  <div className="mb-1 flex items-center justify-between">
                    <label className="block font-medium text-slate-700">End Date</label>
                    {(startDate || endDate) && (
                      <button
                        type="button"
                        onClick={() => {
                          setStartDate("");
                          setEndDate("");
                        }}
                        className="text-[11px] font-medium text-sky-700 hover:underline"
                      >
                        Clear Dates
                      </button>
                    )}
                  </div>
                  <Input
                    type="date"
                    value={endDate}
                    onChange={(e) => setEndDate(e.target.value)}
                  />
                </div>
              </div>

              <label className="flex items-center gap-2 text-slate-700">
                <input
                  type="checkbox"
                  checked={includeAiNarrative}
                  onChange={(e) => setIncludeAiNarrative(e.target.checked)}
                />
                <span>
                  Include LLM-written AI narrative in Section 8 (unchecked = instant ~1.5s PDF with analytical insights; check to run Ollama/OpenAI summary)
                </span>
              </label>

              {reportType !== "city" && (
                <div>
                  <label className="mb-1.5 block font-medium text-slate-700">
                    {reportType === "single_ward" ? "Select Ward" : "Select Wards (2+ recommended)"}
                  </label>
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
                              ? "border-emerald-600 bg-emerald-600 text-white"
                              : "border-slate-200 bg-white text-slate-700 hover:bg-slate-50"
                          }`}
                        >
                          {w.ward_name}
                        </button>
                      );
                    })}
                  </div>
                </div>
              )}

              {error && (
                <div className="rounded-lg border border-red-200 bg-red-50 p-3 text-red-800">
                  {error}
                </div>
              )}

              <Button type="submit" disabled={generating}>
                {generating ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    Rendering Charts, Map &amp; PDF...
                  </>
                ) : (
                  <>
                    <FileText className="h-4 w-4" />
                    Generate PDF Report
                  </>
                )}
              </Button>
            </form>

            {latestReport && (
              <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-lg border border-emerald-200 bg-emerald-50 p-3.5 text-xs text-emerald-900">
                <div className="flex items-center gap-2">
                  <CheckCircle2 className="h-4 w-4 text-emerald-600" />
                  <span>
                    Report ready: <b>{latestReport.title}</b>
                  </span>
                </div>
                <a
                  href={latestReport.download_url}
                  className="inline-flex items-center gap-1.5 rounded-md bg-emerald-600 px-3 py-1.5 font-medium text-white hover:bg-emerald-700"
                >
                  <Download className="h-3.5 w-3.5" />
                  Download PDF
                </a>
              </div>
            )}
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle>Included Report Sections</CardTitle>
            <CardDescription>Standard 10-part decision-support structure</CardDescription>
          </CardHeader>
          <CardContent>
            <ol className="list-decimal space-y-1.5 pl-4 text-xs text-slate-600">
              <li>Executive Summary</li>
              <li>City &amp; Ward Details + Embedded Map</li>
              <li>Land Surface Temperature Statistics</li>
              <li>Vegetation &amp; NDVI Correlation Charts</li>
              <li>Heat Hotspot Identification</li>
              <li>Historical Trends &amp; Missing Periods</li>
              <li>Ward-to-Ward Comparisons</li>
              <li>AI Analytical Insights</li>
              <li>Tailored Mitigation Recommendations</li>
              <li>Data Sources &amp; Scientific Limitations</li>
            </ol>
          </CardContent>
        </Card>
      </div>

      {/* Report History */}
      <Card>
        <CardHeader>
          <CardTitle>Generated Reports History</CardTitle>
          <CardDescription>Download previously compiled PDF environmental reports</CardDescription>
        </CardHeader>
        <CardContent>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>ID</TableHead>
                <TableHead>Title</TableHead>
                <TableHead>Scope</TableHead>
                <TableHead>Wards</TableHead>
                <TableHead>Generated At</TableHead>
                <TableHead>Action</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {reports.length === 0 ? (
                <TableRow>
                  <TableCell colSpan={6} className="text-center text-xs text-slate-500">
                    No reports generated for this city yet.
                  </TableCell>
                </TableRow>
              ) : (
                reports.map((rep) => (
                  <TableRow key={rep.report_id}>
                    <TableCell className="font-medium text-slate-500">#{rep.report_id}</TableCell>
                    <TableCell className="font-medium text-slate-900">{rep.title}</TableCell>
                    <TableCell>
                      <Badge variant="outline">{rep.report_type}</Badge>
                    </TableCell>
                    <TableCell className="text-xs">
                      {rep.parameters.ward_ids?.length ?? 0} ward(s)
                    </TableCell>
                    <TableCell className="text-xs text-slate-500">
                      {rep.generated_at ? new Date(rep.generated_at).toLocaleString() : "—"}
                    </TableCell>
                    <TableCell>
                      <a
                        href={rep.download_url}
                        className="inline-flex items-center gap-1 rounded-md border border-slate-200 bg-white px-2.5 py-1 text-xs font-medium text-slate-700 hover:bg-slate-50"
                      >
                        <Download className="h-3.5 w-3.5 text-emerald-600" />
                        PDF
                      </a>
                    </TableCell>
                  </TableRow>
                ))
              )}
            </TableBody>
          </Table>
        </CardContent>
      </Card>
    </div>
  );
}
