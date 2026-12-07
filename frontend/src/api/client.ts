import type {
  AIAnalyzeResponse,
  AIConversationTurn,
  AIStatusResponse,
  CanopySimulationResponse,
  CityBriefingResponse,
  CityOut,
  CompareWardsResponse,
  DashboardResponse,
  DatasetPreviewResponse,
  DatasetUploadOut,
  DatasetUploadResult,
  ExplainTrendsResponse,
  HeatmapResponse,
  HistoricalAnalysisResponse,
  HotspotsResponse,
  ReportOut,
  SatelliteConnectorOut,
  SystemStatusResponse,
  VegetationCorrelationResponse,
  WardDetailResponse,
  WardPrescriptionResponse,
  WardSummaryOut,
} from "@/types/api";

const API_BASE = "/api";

async function fetchJson<T>(path: string, init?: RequestInit): Promise<T> {
  const isFormData = init?.body instanceof FormData;
  const response = await fetch(`${API_BASE}${path}`, {
    headers: isFormData
      ? init?.headers
      : {
          "Content-Type": "application/json",
          ...(init?.headers ?? {}),
        },
    ...init,
  });

  if (!response.ok) {
    let detail = `Request failed (${response.status})`;
    try {
      const payload = await response.json();
      if (payload?.detail) {
        detail = typeof payload.detail === "string" ? payload.detail : JSON.stringify(payload.detail);
      }
    } catch {
      // ignore non-JSON error body
    }
    throw new Error(detail);
  }

  return response.json() as Promise<T>;
}

export const apiClient = {
  getCities: (): Promise<CityOut[]> => fetchJson<CityOut[]>("/cities"),

  getCityWards: (cityId: number): Promise<WardSummaryOut[]> =>
    fetchJson<WardSummaryOut[]>(`/cities/${cityId}/wards`),

  createCity: (payload: {
    city_name: string;
    state: string;
    country: string;
    is_demonstration: boolean;
    description?: string;
  }): Promise<CityOut> =>
    fetchJson<CityOut>("/cities", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  deleteCity: (cityId: number): Promise<{ deleted: boolean; city_id: number; city_name: string }> =>
    fetchJson<{ deleted: boolean; city_id: number; city_name: string }>(`/cities/${cityId}`, {
      method: "DELETE",
    }),

  getDashboard: (
    cityId: number,
    params?: { startDate?: string; endDate?: string }
  ): Promise<DashboardResponse> => {
    const search = new URLSearchParams();
    if (params?.startDate) search.set("start_date", params.startDate);
    if (params?.endDate) search.set("end_date", params.endDate);
    const qs = search.toString();
    return fetchJson<DashboardResponse>(`/dashboard/${cityId}${qs ? `?${qs}` : ""}`);
  },

  getHeatmap: (
    cityId: number,
    params?: {
      observationDate?: string;
      year?: string;
      wardId?: number | null;
      hotspotOnly?: boolean;
      startDate?: string;
      endDate?: string;
    }
  ): Promise<HeatmapResponse> => {
    const search = new URLSearchParams();
    if (params?.observationDate) search.set("observation_date", params.observationDate);
    if (params?.year) search.set("year", params.year);
    if (params?.wardId) search.set("ward_id", String(params.wardId));
    if (params?.hotspotOnly) search.set("hotspot_only", "true");
    if (params?.startDate) search.set("start_date", params.startDate);
    if (params?.endDate) search.set("end_date", params.endDate);
    const qs = search.toString();
    return fetchJson<HeatmapResponse>(`/heatmap/${cityId}${qs ? `?${qs}` : ""}`);
  },

  getWardDetail: (wardId: number): Promise<WardDetailResponse> =>
    fetchJson<WardDetailResponse>(`/wards/${wardId}`),

  compareWards: (
    wardIds: number[],
    params?: { startDate?: string; endDate?: string }
  ): Promise<CompareWardsResponse> =>
    fetchJson<CompareWardsResponse>("/compare-wards", {
      method: "POST",
      body: JSON.stringify({
        ward_ids: wardIds,
        start_date: params?.startDate || null,
        end_date: params?.endDate || null,
      }),
    }),

  getHotspots: (
    cityId: number,
    params?: {
      observationDate?: string;
      minLst?: number;
      maxLst?: number;
      threshold?: number;
    }
  ): Promise<HotspotsResponse> => {
    const search = new URLSearchParams();
    if (params?.observationDate) search.set("observation_date", params.observationDate);
    if (params?.minLst !== undefined) search.set("min_lst", String(params.minLst));
    if (params?.maxLst !== undefined) search.set("max_lst", String(params.maxLst));
    if (params?.threshold !== undefined) search.set("threshold", String(params.threshold));
    const qs = search.toString();
    return fetchJson<HotspotsResponse>(`/analytics/${cityId}/hotspots${qs ? `?${qs}` : ""}`);
  },

  getVegetationCorrelation: (
    cityId: number,
    params?: { startDate?: string; endDate?: string }
  ): Promise<VegetationCorrelationResponse> => {
    const search = new URLSearchParams();
    if (params?.startDate) search.set("start_date", params.startDate);
    if (params?.endDate) search.set("end_date", params.endDate);
    const qs = search.toString();
    return fetchJson<VegetationCorrelationResponse>(
      `/analytics/${cityId}/vegetation-correlation${qs ? `?${qs}` : ""}`
    );
  },

  getMultiWardHistory: (
    cityId: number,
    params?: { wardIds?: number[]; startDate?: string; endDate?: string }
  ): Promise<HistoricalAnalysisResponse> => {
    const search = new URLSearchParams();
    if (params?.wardIds && params.wardIds.length > 0) {
      search.set("ward_ids", params.wardIds.join(","));
    }
    if (params?.startDate) search.set("start_date", params.startDate);
    if (params?.endDate) search.set("end_date", params.endDate);
    const qs = search.toString();
    return fetchJson<HistoricalAnalysisResponse>(
      `/analytics/${cityId}/history${qs ? `?${qs}` : ""}`
    );
  },

  getSystemStatus: (): Promise<SystemStatusResponse> =>
    fetchJson<SystemStatusResponse>("/settings/status"),

  listDatasets: (cityId?: number): Promise<DatasetUploadOut[]> =>
    fetchJson<DatasetUploadOut[]>(`/datasets${cityId ? `?city_id=${cityId}` : ""}`),

  seedDefaultCities: (reset = false): Promise<{
    status: string;
    city_count: number;
    total_wards: number;
    total_observations: number;
  }> =>
    fetchJson(`/datasets/seed-default?reset=${reset}`, {
      method: "POST",
    }),

  previewCsvDataset: (file: File): Promise<DatasetPreviewResponse> => {
    const fd = new FormData();
    fd.append("file", file);
    return fetchJson<DatasetPreviewResponse>("/datasets/preview", {
      method: "POST",
      body: fd,
    });
  },

  uploadCsvDataset: (params: {
    cityId: number;
    file: File;
    dataSource: string;
    satelliteSensor?: string;
    isDemonstration: boolean;
    dryRun: boolean;
    columnMapping: Record<string, string>;
  }): Promise<DatasetUploadResult> => {
    const fd = new FormData();
    fd.append("city_id", String(params.cityId));
    fd.append("data_source", params.dataSource);
    if (params.satelliteSensor) fd.append("satellite_sensor", params.satelliteSensor);
    fd.append("is_demonstration", String(params.isDemonstration));
    fd.append("dry_run", String(params.dryRun));
    fd.append("column_mapping", JSON.stringify(params.columnMapping));
    fd.append("file", params.file);
    return fetchJson<DatasetUploadResult>("/datasets/upload", {
      method: "POST",
      body: fd,
    });
  },

  uploadGeojsonBoundaries: (params: {
    cityId: number;
    file: File;
    wardNameProperty: string;
    wardCodeProperty: string;
    dataSource: string;
    isDemonstration: boolean;
  }): Promise<DatasetUploadResult> => {
    const fd = new FormData();
    fd.append("city_id", String(params.cityId));
    fd.append("ward_name_property", params.wardNameProperty);
    fd.append("ward_code_property", params.wardCodeProperty);
    fd.append("data_source", params.dataSource);
    fd.append("is_demonstration", String(params.isDemonstration));
    fd.append("file", params.file);
    return fetchJson<DatasetUploadResult>("/datasets/upload-geojson", {
      method: "POST",
      body: fd,
    });
  },

  getSatelliteConnectors: (): Promise<SatelliteConnectorOut[]> =>
    fetchJson<SatelliteConnectorOut[]>("/datasets/satellite-connectors"),

  getAiStatus: (): Promise<AIStatusResponse> => fetchJson<AIStatusResponse>("/ai/status"),

  getAiHistory: (sessionId: string): Promise<AIConversationTurn[]> =>
    fetchJson<AIConversationTurn[]>(`/ai/history/${encodeURIComponent(sessionId)}`),

  clearAiHistory: (sessionId: string): Promise<{ deleted_turns: number }> =>
    fetchJson<{ deleted_turns: number }>(`/ai/history/${encodeURIComponent(sessionId)}`, {
      method: "DELETE",
    }),

  sendAiChat: (payload: {
    session_id: string;
    city_id: number;
    ward_id?: number | null;
    question: string;
  }): Promise<AIConversationTurn> =>
    fetchJson<AIConversationTurn>("/ai/chat", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  runAiAnalyze: (payload: { city_id: number; ward_id?: number | null }): Promise<AIAnalyzeResponse> =>
    fetchJson<AIAnalyzeResponse>("/ai/analyze", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  getAiBriefing: (cityId: number, refresh = false): Promise<CityBriefingResponse> =>
    fetchJson<CityBriefingResponse>(`/ai/briefing/${cityId}${refresh ? "?refresh=true" : ""}`),

  getWardPrescription: (wardId: number, refresh = false): Promise<WardPrescriptionResponse> =>
    fetchJson<WardPrescriptionResponse>(
      `/ai/ward-prescription/${wardId}${refresh ? "?refresh=true" : ""}`,
      { method: "POST" }
    ),

  simulateCanopy: (payload: {
    city_id: number;
    vegetation_increase_pct: number;
    ward_ids?: number[];
    include_ai_strategy?: boolean;
  }): Promise<CanopySimulationResponse> =>
    fetchJson<CanopySimulationResponse>("/ai/simulate-canopy", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  explainTrends: (payload: {
    city_id: number;
    ward_ids?: number[];
    start_date?: string;
    end_date?: string;
  }): Promise<ExplainTrendsResponse> =>
    fetchJson<ExplainTrendsResponse>("/ai/explain-trends", {
      method: "POST",
      body: JSON.stringify(payload),
    }),

  listReports: (cityId?: number): Promise<ReportOut[]> =>
    fetchJson<ReportOut[]>(`/reports${cityId ? `?city_id=${cityId}` : ""}`),

  generateReport: (payload: {
    city_id: number;
    report_type: "city" | "single_ward" | "multi_ward";
    ward_ids?: number[];
    start_date?: string;
    end_date?: string;
    title?: string;
    include_ai_narrative?: boolean;
  }): Promise<ReportOut> =>
    fetchJson<ReportOut>("/reports/generate", {
      method: "POST",
      body: JSON.stringify(payload),
    }),
};
