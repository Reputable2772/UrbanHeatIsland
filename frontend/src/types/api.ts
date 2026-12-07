export type NavPageId =
  | "overview"
  | "heatmap"
  | "wards"
  | "historical"
  | "ai-analyst"
  | "reports"
  | "data-management"
  | "settings";

export interface CityOut {
  city_id: number;
  city_name: string;
  state: string;
  country: string;
  is_demonstration: boolean;
  description: string | null;
  center_lat: number | null;
  center_lon: number | null;
  ward_count: number;
  observation_count: number;
  latest_observation_date: string | null;
}

export interface TemperatureBucket {
  range_label: string;
  category: string;
  ward_count: number;
}

export interface HotspotBucket {
  category: string;
  count: number;
  color_token: string;
}

export interface WardChartMetric {
  ward_id: number;
  ward_name: string;
  average_lst: number;
  maximum_lst: number;
  minimum_lst: number;
  vegetation_percentage: number;
  ndvi: number;
  heat_category: string;
  hotspot_status: boolean;
}

export interface HistoricalTrendPoint {
  period: string;
  average_lst: number;
  maximum_lst: number;
  minimum_lst: number;
  average_vegetation_percentage: number;
  average_ndvi: number;
  observation_count: number;
}

export interface DashboardStats {
  average_lst: number | null;
  highest_lst: number | null;
  highest_lst_ward: string | null;
  lowest_lst: number | null;
  lowest_lst_ward: string | null;
  total_wards_analyzed: number;
  hotspot_count: number;
  average_vegetation_percentage: number | null;
  average_ndvi: number | null;
  latest_observation_date: string | null;
  earliest_observation_date: string | null;
  total_observations: number;
}

export interface DashboardResponse {
  city: CityOut;
  has_data: boolean;
  data_provenance: string[];
  date_filter_start: string | null;
  date_filter_end: string | null;
  stats: DashboardStats;
  temperature_distribution: TemperatureBucket[];
  hotspot_distribution: HotspotBucket[];
  vegetation_chart: WardChartMetric[];
  historical_trend: HistoricalTrendPoint[];
  ward_ranking: WardChartMetric[];
  environmental_insights: string[];
}

export interface CredentialStatus {
  service: string;
  configured: boolean;
  role: string;
  notes: string;
}

export interface SystemNotification {
  id: string;
  severity: "info" | "warning" | "error";
  title: string;
  message: string;
}

export interface SystemStatusResponse {
  status: string;
  database_backend: string;
  postgis_active: boolean;
  thresholds_celsius: Record<string, number>;
  credentials: CredentialStatus[];
  notifications: SystemNotification[];
}

export interface WardFeatureProperties {
  ward_id: number;
  ward_code: string | null;
  ward_name: string;
  land_use_type: string | null;
  area_sq_km: number | null;
  population_density: number | null;
  average_lst: number | null;
  maximum_lst: number | null;
  minimum_lst: number | null;
  ndvi: number | null;
  vegetation_percentage: number | null;
  heat_category: string;
  hotspot_status: boolean;
  observation_date: string | null;
  data_source: string | null;
  satellite_sensor: string | null;
  is_demonstration: boolean;
}

export interface WardGeoJSONFeature {
  type: "Feature";
  id: number;
  properties: WardFeatureProperties;
  geometry: GeoJSON.Geometry;
}

export interface HeatmapResponse {
  city: CityOut;
  selected_date: string | null;
  available_dates: string[];
  thresholds_celsius: Record<string, number>;
  feature_collection: {
    type: "FeatureCollection";
    features: WardGeoJSONFeature[];
  };
  ward_count: number;
  hotspot_count: number;
}

export interface WardDetailResponse {
  ward_id: number;
  city_id: number;
  city_name: string | null;
  ward_code: string | null;
  ward_name: string;
  area_sq_km: number | null;
  population_density: number | null;
  land_use_type: string | null;
  has_boundary: boolean;
  latest_observation: {
    observation_date: string;
    average_lst: number;
    maximum_lst: number;
    minimum_lst: number;
    ndvi: number;
    vegetation_percentage: number;
    heat_category: string;
    hotspot_status: boolean;
    data_source: string;
    satellite_sensor: string | null;
    is_demonstration: boolean;
  } | null;
  history: Array<{
    observation_date: string;
    average_lst: number;
    maximum_lst: number;
    minimum_lst: number;
    ndvi: number;
    vegetation_percentage: number;
    data_source: string;
  }>;
}

export interface ValidationIssue {
  row_number: number | null;
  field: string | null;
  severity: string;
  message: string;
}

export interface DatasetPreviewResponse {
  filename: string;
  file_type: string;
  row_count: number;
  columns: string[];
  suggested_mapping: Record<string, string | null>;
  sample_rows: Array<Record<string, unknown>>;
  issues: ValidationIssue[];
}

export interface DatasetUploadResult {
  upload_id: number | null;
  filename: string;
  file_type: string;
  validation_status: string;
  total_rows: number;
  valid_rows: number;
  inserted_rows: number;
  updated_rows: number;
  skipped_rows: number;
  issues: ValidationIssue[];
  message: string;
}

export interface DatasetUploadOut {
  upload_id: number;
  city_id: number | null;
  filename: string;
  file_type: string;
  data_source: string;
  is_demonstration: boolean;
  record_count: number;
  validation_status: string;
  validation_summary: Record<string, unknown> | null;
  uploaded_at: string;
}

export interface SatelliteConnectorOut {
  id: string;
  name: string;
  provider: string;
  provides_lst: boolean;
  provides_ndvi: boolean;
  configured: boolean;
  status_message: string;
  setup_env_vars: string[];
  scientific_notes: string;
}


export interface WardSummaryOut {
  ward_id: number;
  city_id: number;
  ward_code: string | null;
  ward_name: string;
  area_sq_km: number | null;
  population_density: number | null;
  land_use_type: string | null;
  has_boundary: boolean;
  latest_average_lst: number | null;
  latest_maximum_lst: number | null;
  latest_minimum_lst: number | null;
  latest_ndvi: number | null;
  latest_vegetation_percentage: number | null;
  heat_category: string | null;
  hotspot_status: boolean | null;
  latest_observation_date: string | null;
}

export interface HotspotWardItem {
  ward_id: number;
  ward_code: string | null;
  ward_name: string;
  land_use_type: string | null;
  population_density?: number | null;
  observation_date: string;
  average_lst: number;
  maximum_lst: number;
  minimum_lst: number;
  vegetation_percentage: number;
  ndvi: number;
  heat_category: string;
  hotspot_status: boolean;
  priority_score: number;
  delta_vs_city_mean: number;
  reasons: string[];
  data_source: string;
  is_demonstration: boolean;
  temperature_rank: number;
}

export interface HotspotsResponse {
  city_id: number;
  city_name: string;
  is_demonstration: boolean;
  observation_date: string | null;
  hot_threshold_celsius: number;
  city_mean_lst: number;
  total_wards_evaluated: number;
  hotspot_count: number;
  hotspots: HotspotWardItem[];
  all_wards_ranked: HotspotWardItem[];
  scientific_caveat: string;
}

export interface VegetationCorrelationResponse {
  city_id: number;
  city_name: string;
  is_demonstration: boolean;
  relationship: {
    sample_size_wards: number;
    pearson_r_vegetation_lst: number;
    r_squared_vegetation_lst: number;
    pearson_r_ndvi_lst: number;
    slope_lst_per_1pct_veg: number;
    estimated_lst_change_per_10pct_veg: number;
    intercept_lst: number;
    interpretation: string;
    scatter_points: Array<{
      ward_id: number;
      ward_name: string;
      vegetation_percentage: number;
      ndvi: number;
      average_lst: number;
      maximum_lst: number;
    }>;
  };
  vegetation_statistics: {
    ward_count: number;
    insufficient_threshold_pct: number;
    mean_vegetation_percentage: number;
    mean_ndvi: number;
    insufficient_vegetation_count: number;
    insufficient_vegetation_wards: Array<{
      ward_id: number;
      ward_name: string;
      vegetation_percentage: number;
      ndvi: number;
      average_lst: number;
    }>;
  };
}

export interface CompareWardsResponse {
  compared_count: number;
  wards: Array<{
    ward_id: number;
    ward_name: string;
    land_use_type: string | null;
    latest_average_lst: number;
    latest_maximum_lst: number;
    latest_minimum_lst: number;
    latest_vegetation_percentage: number;
    latest_ndvi: number;
    heat_category: string;
    hotspot_status: boolean;
    historical_mean_lst: number;
  }>;
  comparison_summary: {
    hottest_ward: string;
    hottest_latest_lst: number;
    coolest_ward: string;
    coolest_latest_lst: number;
    temperature_difference_celsius: number;
    highest_vegetation_ward: string;
    highest_vegetation_pct: number;
    lowest_vegetation_ward: string;
    lowest_vegetation_pct: number;
    vegetation_gap_pct: number;
  };
}

export interface HistoricalAnalysisResponse {
  has_data: boolean;
  wards: Array<{ ward_id: number; ward_name: string }>;
  earliest_observation_date?: string;
  latest_observation_date?: string;
  total_observations?: number;
  monthly_series: HistoricalTrendPoint[];
  yearly_series: Array<{
    year: number;
    average_lst: number;
    maximum_lst: number;
    minimum_lst: number;
    average_vegetation_percentage: number;
    average_ndvi: number;
    observation_count: number;
    months_observed: string[];
  }>;
  ward_comparison_timeline: Array<Record<string, number | string>>;
  ward_summaries: Array<{
    ward_id: number;
    ward_name: string;
    observation_count: number;
    earliest_date: string;
    latest_date: string;
    earliest_lst: number;
    latest_lst: number;
    lst_change: number;
    earliest_vegetation_pct: number;
    latest_vegetation_pct: number;
    vegetation_change_pct: number;
  }>;
  missing_months: string[];
  missing_periods_note?: string;
}


export interface AIStatusResponse {
  configured: boolean;
  provider?: string;
  base_url?: string;
  model: string;
  tools_available: string[];
}

export interface AIConversationTurn {
  conversation_id: number;
  session_id: string;
  city_id: number | null;
  ward_id: number | null;
  user_question: string;
  ai_response: string;
  tools_used: string[];
  referenced_wards?: Array<{
    ward_id: number;
    ward_name: string;
  }>;
  provider?: string;
  model?: string;
  tool_evidence?: Array<{
    tool: string;
    arguments: Record<string, unknown>;
    output: Record<string, unknown>;
  }>;
  created_at: string | null;
}

export interface CityBriefingResponse {
  city_id: number;
  city_name: string;
  has_data: boolean;
  ai_powered: boolean;
  provider: string;
  model: string;
  headline: string;
  situation_summary: string;
  key_findings: Array<{
    title: string;
    detail: string;
    severity: "critical" | "warning" | "info";
    ward_id?: number | null;
  }>;
  priority_actions: Array<{
    title: string;
    detail: string;
    target_ward: string;
  }>;
  suggested_questions: string[];
  top_hotspots: Array<{
    ward_id: number;
    ward_name: string;
    average_lst: number;
    vegetation_percentage: number;
    population_density?: number | null;
    priority_score: number;
  }>;
  cooling_slope_per_10pct_veg?: number | null;
  pearson_r_vegetation_lst?: number | null;
}

export interface WardPrescriptionResponse {
  ward_id: number;
  city_id: number;
  ward_name: string;
  ai_powered: boolean;
  provider: string;
  model: string;
  diagnosis: string;
  primary_drivers: string[];
  interventions: Array<{
    title: string;
    detail: string;
    priority: string;
  }>;
  follow_up_prompts: string[];
}

export interface CanopySimulationResponse {
  city_id: number;
  vegetation_increase_pct: number;
  pearson_r_vegetation_lst: number | null;
  r_squared_vegetation_lst: number | null;
  slope_lst_per_1pct_veg: number;
  estimated_lst_change_per_10pct_veg: number | null;
  scenarios: Array<{
    ward_id: number;
    ward_name: string;
    population_density?: number | null;
    current_vegetation_pct: number;
    projected_vegetation_pct: number;
    current_lst: number;
    projected_lst: number;
    estimated_cooling_celsius: number;
  }>;
  ai_powered: boolean;
  ai_strategy: {
    strategy_summary: string;
    highest_leverage_ward: string;
    implementation_steps: string[];
  } | null;
  methodology_note: string;
  error?: string;
}

export interface ExplainTrendsResponse {
  city_id: number;
  has_data: boolean;
  ai_powered: boolean;
  provider?: string;
  model?: string;
  headline: string;
  explanation: string;
  key_shifts?: string[];
}

export interface AIRecommendationItem {
  ward_name: string;
  identified_problem: string;
  supporting_evidence: string;
  suggested_action: string;
  expected_benefit: string;
  priority_level: string;
}

export interface AIAnalyzeResponse {
  city_id: number;
  ward_id: number | null;
  ai_narrative_status: string;
  ai_narrative: string | null;
  hotspots_summary: {
    hotspot_count: number;
    city_mean_lst: number | null;
    top_hotspots: string[];
  };
  vegetation_correlation: string | null;
  recommendations: AIRecommendationItem[];
}


export interface ReportOut {
  report_id: number;
  city_id: number;
  generated_at: string | null;
  report_type: string;
  title: string;
  parameters: {
    ward_ids?: number[];
    start_date?: string | null;
    end_date?: string | null;
  };
  download_url: string;
}
