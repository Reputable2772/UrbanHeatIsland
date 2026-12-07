import { useEffect, useState } from "react";
import {
  AlertCircle,
  CheckCircle2,
  Database,
  FileSpreadsheet,
  Map as MapIcon,
  Plus,
  RefreshCw,
  Satellite,
  Upload,
} from "lucide-react";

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
import type {
  CityOut,
  DatasetPreviewResponse,
  DatasetUploadOut,
  DatasetUploadResult,
  SatelliteConnectorOut,
} from "@/types/api";

interface DataManagementPageProps {
  cities: CityOut[];
  selectedCityId: number | null;
  onDataUpdated: () => Promise<void>;
}

const REQUIRED_CSV_FIELDS = [
  "ward_name",
  "observation_date",
  "average_lst",
  "maximum_lst",
  "minimum_lst",
  "ndvi",
  "vegetation_percentage",
];

export function DataManagementPage({
  cities,
  selectedCityId,
  onDataUpdated,
}: DataManagementPageProps) {
  const [targetCityId, setTargetCityId] = useState<number | "">(selectedCityId ?? "");
  const [uploads, setUploads] = useState<DatasetUploadOut[]>([]);
  const [connectors, setConnectors] = useState<SatelliteConnectorOut[]>([]);
  const [actionMsg, setActionMsg] = useState<string | null>(null);
  const [actionErr, setActionErr] = useState<string | null>(null);
  const [seeding, setSeeding] = useState(false);

  // New city state
  const [newCityName, setNewCityName] = useState("");
  const [newCityState, setNewCityState] = useState("");
  const [newCityCountry, setNewCityCountry] = useState("");

  // GeoJSON upload state
  const [geojsonFile, setGeojsonFile] = useState<File | null>(null);
  const [wardNameProp, setWardNameProp] = useState("ward_name");
  const [wardCodeProp, setWardCodeProp] = useState("ward_code");
  const [geojsonSource, setGeojsonSource] = useState("Municipal GeoJSON Upload");
  const [geojsonResult, setGeojsonResult] = useState<DatasetUploadResult | null>(null);
  const [geojsonUploading, setGeojsonUploading] = useState(false);

  // CSV upload state
  const [csvFile, setCsvFile] = useState<File | null>(null);
  const [csvPreview, setCsvPreview] = useState<DatasetPreviewResponse | null>(null);
  const [columnMapping, setColumnMapping] = useState<Record<string, string>>({});
  const [csvSource, setCsvSource] = useState("Uploaded Satellite/Field CSV");
  const [csvSensor, setCsvSensor] = useState("Landsat 8/9 + Sentinel-2");
  const [csvIsDemo, setCsvIsDemo] = useState(false);
  const [csvResult, setCsvResult] = useState<DatasetUploadResult | null>(null);
  const [csvBusy, setCsvBusy] = useState(false);

  useEffect(() => {
    if (selectedCityId && !targetCityId) {
      setTargetCityId(selectedCityId);
    }
  }, [selectedCityId, targetCityId]);

  const refreshLists = async () => {
    try {
      const [u, c] = await Promise.all([
        apiClient.listDatasets(),
        apiClient.getSatelliteConnectors(),
      ]);
      setUploads(u);
      setConnectors(c);
    } catch {
      // ignore transient error
    }
  };

  useEffect(() => {
    refreshLists();
  }, []);

  const handleSeedDefault = async (reset: boolean) => {
    setSeeding(true);
    setActionErr(null);
    setActionMsg(null);
    try {
      const res = await apiClient.seedDefaultCities(reset);
      setActionMsg(
        `Default real-world cities ${res.status}: ${res.city_count} cities (${res.total_wards} wards, ${res.total_observations} observations).`
      );
      await onDataUpdated();
      await refreshLists();
    } catch (err) {
      setActionErr(err instanceof Error ? err.message : "Failed to reload default real-world cities");
    } finally {
      setSeeding(false);
    }
  };

  const handleCreateCity = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!newCityName.trim() || !newCityState.trim() || !newCityCountry.trim()) return;
    setActionErr(null);
    setActionMsg(null);
    try {
      const created = await apiClient.createCity({
        city_name: newCityName.trim(),
        state: newCityState.trim(),
        country: newCityCountry.trim(),
        is_demonstration: false,
      });
      setNewCityName("");
      setNewCityState("");
      setNewCityCountry("");
      setTargetCityId(created.city_id);
      setActionMsg(`Created city '${created.city_name}'. Upload ward GeoJSON boundaries next.`);
      await onDataUpdated();
    } catch (err) {
      setActionErr(err instanceof Error ? err.message : "Failed to create city");
    }
  };

  const handleGeojsonUpload = async () => {
    if (!targetCityId || !geojsonFile) return;
    setGeojsonUploading(true);
    setGeojsonResult(null);
    try {
      const res = await apiClient.uploadGeojsonBoundaries({
        cityId: Number(targetCityId),
        file: geojsonFile,
        wardNameProperty: wardNameProp,
        wardCodeProperty: wardCodeProp,
        dataSource: geojsonSource,
        isDemonstration: false,
      });
      setGeojsonResult(res);
      await onDataUpdated();
      await refreshLists();
    } catch (err) {
      setActionErr(err instanceof Error ? err.message : "GeoJSON upload failed");
    } finally {
      setGeojsonUploading(false);
    }
  };

  const handleCsvSelect = async (file: File | null) => {
    setCsvFile(file);
    setCsvPreview(null);
    setCsvResult(null);
    if (!file) return;
    setCsvBusy(true);
    try {
      const preview = await apiClient.previewCsvDataset(file);
      setCsvPreview(preview);
      const initialMap: Record<string, string> = {};
      REQUIRED_CSV_FIELDS.forEach((field) => {
        if (preview.suggested_mapping[field]) {
          initialMap[field] = preview.suggested_mapping[field] as string;
        }
      });
      setColumnMapping(initialMap);
    } catch (err) {
      setActionErr(err instanceof Error ? err.message : "CSV preview failed");
    } finally {
      setCsvBusy(false);
    }
  };

  const handleCsvSubmit = async (dryRun: boolean) => {
    if (!targetCityId || !csvFile) return;
    setCsvBusy(true);
    setCsvResult(null);
    try {
      const res = await apiClient.uploadCsvDataset({
        cityId: Number(targetCityId),
        file: csvFile,
        dataSource: csvSource,
        satelliteSensor: csvSensor,
        isDemonstration: csvIsDemo,
        dryRun,
        columnMapping,
      });
      setCsvResult(res);
      if (!dryRun && res.valid_rows > 0) {
        await onDataUpdated();
        await refreshLists();
      }
    } catch (err) {
      setActionErr(err instanceof Error ? err.message : "CSV upload failed");
    } finally {
      setCsvBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900">Data Management</h1>
          <p className="mt-1 text-sm text-slate-500">
            Manage GeoJSON ward boundaries, CSV environmental observations, validation rules, and satellite connectors.
          </p>
        </div>

        <div className="flex flex-wrap gap-2">
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={seeding}
            onClick={() => handleSeedDefault(true)}
          >
            <RefreshCw className={`h-3.5 w-3.5 ${seeding ? "animate-spin" : ""}`} />
            Reload Default Cities
          </Button>
          <a
            href="/api/datasets/template-csv"
            download="urbanheat_template.csv"
            className="inline-flex h-8 items-center gap-1.5 rounded-md border border-slate-200 bg-white px-3 text-xs font-medium text-slate-700 hover:bg-slate-50"
          >
            <FileSpreadsheet className="h-3.5 w-3.5 text-emerald-600" />
            CSV Template
          </a>
        </div>
      </div>

      {actionMsg && (
        <div className="flex items-center gap-2 rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-800">
          <CheckCircle2 className="h-4 w-4 shrink-0" />
          <span>{actionMsg}</span>
        </div>
      )}
      {actionErr && (
        <div className="flex items-center gap-2 rounded-lg border border-red-200 bg-red-50 p-3 text-xs text-red-800">
          <AlertCircle className="h-4 w-4 shrink-0" />
          <span>{actionErr}</span>
        </div>
      )}

      {/* Target City Selector + Create City */}
      <div className="grid gap-6 lg:grid-cols-2">
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Database className="h-4 w-4 text-sky-600" />
              Target City for Uploads
            </CardTitle>
            <CardDescription>Select an existing city before uploading GeoJSON or CSV files</CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            <Select
              value={targetCityId}
              onChange={(e) => setTargetCityId(e.target.value ? Number(e.target.value) : "")}
              className="w-full"
            >
              <option value="">-- Select Target City --</option>
              {cities.map((c) => (
                <option key={c.city_id} value={c.city_id}>
                  {c.city_name} ({c.ward_count} wards · {c.is_demonstration ? "Synthetic Demo" : "Satellite / Uploaded"})
                </option>
              ))}
            </Select>
          </CardContent>
        </Card>

        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <Plus className="h-4 w-4 text-emerald-600" />
              Register New City
            </CardTitle>
            <CardDescription>Create a city container for your own municipal GeoJSON &amp; LST datasets</CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleCreateCity} className="grid gap-2 sm:grid-cols-4">
              <Input
                placeholder="City name"
                value={newCityName}
                onChange={(e) => setNewCityName(e.target.value)}
                required
              />
              <Input
                placeholder="State / Region"
                value={newCityState}
                onChange={(e) => setNewCityState(e.target.value)}
                required
              />
              <Input
                placeholder="Country"
                value={newCityCountry}
                onChange={(e) => setNewCityCountry(e.target.value)}
                required
              />
              <Button type="submit">Create City</Button>
            </form>
          </CardContent>
        </Card>
      </div>

      {/* GeoJSON + CSV Upload */}
      <div className="grid gap-6 lg:grid-cols-2">
        {/* GeoJSON Ward Boundaries */}
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <MapIcon className="h-4 w-4 text-sky-600" />
              Upload GeoJSON Ward Boundaries
            </CardTitle>
            <CardDescription>
              Validates Polygon/MultiPolygon topology, WGS84 coordinates, and computes ward area (km²).
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 text-xs">
            <Input
              type="file"
              accept=".geojson,.json"
              onChange={(e) => setGeojsonFile(e.target.files?.[0] ?? null)}
            />
            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="mb-1 block font-medium text-slate-600">Ward Name Property</label>
                <Input value={wardNameProp} onChange={(e) => setWardNameProp(e.target.value)} />
              </div>
              <div>
                <label className="mb-1 block font-medium text-slate-600">Ward Code Property</label>
                <Input value={wardCodeProp} onChange={(e) => setWardCodeProp(e.target.value)} />
              </div>
            </div>
            <div>
              <label className="mb-1 block font-medium text-slate-600">Source Label</label>
              <Input value={geojsonSource} onChange={(e) => setGeojsonSource(e.target.value)} />
            </div>
            <Button
              type="button"
              disabled={!targetCityId || !geojsonFile || geojsonUploading}
              onClick={handleGeojsonUpload}
            >
              <Upload className="h-3.5 w-3.5" />
              {geojsonUploading ? "Validating & Importing..." : "Validate & Import GeoJSON"}
            </Button>

            {geojsonResult && <ValidationResultBox result={geojsonResult} />}
          </CardContent>
        </Card>

        {/* CSV Environmental Observations */}
        <Card>
          <CardHeader>
            <CardTitle className="flex items-center gap-2">
              <FileSpreadsheet className="h-4 w-4 text-emerald-600" />
              Upload CSV Environmental Dataset
            </CardTitle>
            <CardDescription>
              Preview columns, map fields, validate missing/duplicate/invalid rows, and import observations.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3 text-xs">
            <Input
              type="file"
              accept=".csv"
              onChange={(e) => handleCsvSelect(e.target.files?.[0] ?? null)}
            />

            <div className="grid grid-cols-2 gap-2">
              <div>
                <label className="mb-1 block font-medium text-slate-600">Data Source</label>
                <Input value={csvSource} onChange={(e) => setCsvSource(e.target.value)} />
              </div>
              <div>
                <label className="mb-1 block font-medium text-slate-600">Satellite / Sensor</label>
                <Input value={csvSensor} onChange={(e) => setCsvSensor(e.target.value)} />
              </div>
            </div>

            <label className="flex items-center gap-2 text-slate-700">
              <input
                type="checkbox"
                checked={csvIsDemo}
                onChange={(e) => setCsvIsDemo(e.target.checked)}
              />
              Mark uploaded records as synthetic / demonstration data
            </label>

            {csvPreview && (
              <div className="space-y-3 rounded-lg border border-slate-200 bg-slate-50 p-3">
                <div className="flex items-center justify-between">
                  <span className="font-semibold text-slate-800">
                    Preview: {csvPreview.filename} ({csvPreview.row_count} rows)
                  </span>
                  <Badge variant="outline">{csvPreview.columns.length} columns</Badge>
                </div>

                <div className="grid grid-cols-2 gap-2">
                  {REQUIRED_CSV_FIELDS.map((field) => (
                    <div key={field}>
                      <label className="mb-0.5 block text-[11px] font-medium text-slate-600">
                        {field}
                      </label>
                      <Select
                        value={columnMapping[field] ?? ""}
                        onChange={(e) =>
                          setColumnMapping((prev) => ({ ...prev, [field]: e.target.value }))
                        }
                        className="h-8 w-full text-xs"
                      >
                        <option value="">-- Select column --</option>
                        {csvPreview.columns.map((col) => (
                          <option key={col} value={col}>
                            {col}
                          </option>
                        ))}
                      </Select>
                    </div>
                  ))}
                </div>

                {csvPreview.sample_rows.length > 0 && (
                  <div className="max-h-36 overflow-auto rounded border border-slate-200 bg-white">
                    <table className="w-full text-[11px]">
                      <thead className="bg-slate-100">
                        <tr>
                          {csvPreview.columns.slice(0, 6).map((c) => (
                            <th key={c} className="px-2 py-1 text-left font-medium text-slate-600">
                              {c}
                            </th>
                          ))}
                        </tr>
                      </thead>
                      <tbody>
                        {csvPreview.sample_rows.slice(0, 3).map((r, i) => (
                          <tr key={i} className="border-t border-slate-100">
                            {csvPreview.columns.slice(0, 6).map((c) => (
                              <td key={c} className="px-2 py-1 text-slate-700">
                                {String(r[c] ?? "")}
                              </td>
                            ))}
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  </div>
                )}
              </div>
            )}

            <div className="flex flex-wrap gap-2">
              <Button
                type="button"
                variant="outline"
                disabled={!targetCityId || !csvFile || csvBusy}
                onClick={() => handleCsvSubmit(true)}
              >
                Dry-Run Validate
              </Button>
              <Button
                type="button"
                disabled={!targetCityId || !csvFile || csvBusy}
                onClick={() => handleCsvSubmit(false)}
              >
                <Upload className="h-3.5 w-3.5" />
                Validate &amp; Import CSV
              </Button>
            </div>

            {csvResult && <ValidationResultBox result={csvResult} />}
          </CardContent>
        </Card>
      </div>

      {/* Dataset History Table */}
      <Card>
        <CardHeader>
          <CardTitle>Imported Datasets &amp; Provenance Log</CardTitle>
          <CardDescription>Audit trail of uploaded GeoJSON boundaries and CSV observation imports</CardDescription>
        </CardHeader>
        <CardContent>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>File</TableHead>
                <TableHead>Type</TableHead>
                <TableHead>Source</TableHead>
                <TableHead>Provenance</TableHead>
                <TableHead>Records</TableHead>
                <TableHead>Validation</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {uploads.length === 0 ? (
                <TableRow>
                  <TableCell colSpan={6} className="text-center text-xs text-slate-500">
                    No dataset uploads logged yet.
                  </TableCell>
                </TableRow>
              ) : (
                uploads.map((u) => (
                  <TableRow key={u.upload_id}>
                    <TableCell className="font-medium text-slate-900">{u.filename}</TableCell>
                    <TableCell className="uppercase text-xs">{u.file_type}</TableCell>
                    <TableCell className="text-xs">{u.data_source}</TableCell>
                    <TableCell>
                      <Badge variant={u.is_demonstration ? "warning" : "info"}>
                        {u.is_demonstration ? "Synthetic Demo" : "Satellite / Uploaded"}
                      </Badge>
                    </TableCell>
                    <TableCell>{u.record_count}</TableCell>
                    <TableCell>
                      <Badge variant={u.validation_status === "valid" ? "default" : "warning"}>
                        {u.validation_status}
                      </Badge>
                    </TableCell>
                  </TableRow>
                ))
              )}
            </TableBody>
          </Table>
        </CardContent>
      </Card>

      {/* Satellite Connector Readiness */}
      <Card>
        <CardHeader>
          <CardTitle className="flex items-center gap-2">
            <Satellite className="h-4 w-4 text-sky-600" />
            Satellite &amp; Earth Observation Connectors
          </CardTitle>
          <CardDescription>
            Live satellite scenes are only retrieved when external service credentials are configured in <code className="text-slate-700">.env</code>.
          </CardDescription>
        </CardHeader>
        <CardContent className="grid gap-3 md:grid-cols-2">
          {connectors.map((conn) => (
            <div key={conn.id} className="rounded-lg border border-slate-200 p-4 text-xs">
              <div className="flex flex-wrap items-center justify-between gap-2">
                <p className="font-semibold text-slate-900">{conn.name}</p>
                <Badge variant={conn.configured ? "default" : "secondary"}>
                  {conn.configured ? "Ready" : "Credentials Needed"}
                </Badge>
              </div>
              <div className="mt-2 flex flex-wrap gap-1.5">
                <Badge variant={conn.provides_lst ? "warning" : "outline"}>
                  {conn.provides_lst ? "Provides Thermal LST" : "No Thermal LST"}
                </Badge>
                <Badge variant={conn.provides_ndvi ? "default" : "outline"}>
                  {conn.provides_ndvi ? "Provides NDVI" : "No NDVI"}
                </Badge>
              </div>
              <p className="mt-2 text-slate-600">{conn.scientific_notes}</p>
              <p className="mt-1.5 text-[11px] text-slate-500">{conn.status_message}</p>
            </div>
          ))}
        </CardContent>
      </Card>
    </div>
  );
}

function ValidationResultBox({ result }: { result: DatasetUploadResult }) {
  const isFailure = result.validation_status === "failed";
  return (
    <div
      className={`space-y-2 rounded-lg border p-3 text-xs ${
        isFailure
          ? "border-red-200 bg-red-50 text-red-900"
          : result.issues.length > 0
            ? "border-amber-200 bg-amber-50 text-amber-900"
            : "border-emerald-200 bg-emerald-50 text-emerald-900"
      }`}
    >
      <p className="font-semibold">{result.message}</p>
      <p>
        Total: {result.total_rows} &middot; Valid: {result.valid_rows} &middot; Inserted:{" "}
        {result.inserted_rows} &middot; Updated: {result.updated_rows} &middot; Skipped:{" "}
        {result.skipped_rows}
      </p>
      {result.issues.length > 0 && (
        <ul className="max-h-36 list-disc space-y-1 overflow-y-auto pl-4 text-[11px]">
          {result.issues.map((issue, idx) => (
            <li key={idx}>
              {issue.row_number ? `Row ${issue.row_number}` : "File"}{" "}
              {issue.field ? `[${issue.field}]` : ""}: {issue.message}
            </li>
          ))}
        </ul>
      )}
    </div>
  );
}
