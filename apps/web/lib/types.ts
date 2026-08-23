export type SiteType =
  | "tailings_facility"
  | "mine"
  | "river_segment"
  | "lake"
  | "landfill"
  | "forest_zone"
  | "other";

export type OperationalStatus = "active" | "inactive" | "closed" | "unknown";

export type DataQuality = "verified" | "provisional" | "synthetic";

export type GeoJSONGeometry = {
  type: string;
  coordinates: unknown;
};

export type MonitoringSiteProperties = {
  name: string;
  slug: string;
  site_type: SiteType;
  operational_status: OperationalStatus;
  marz: string;
  municipality: string | null;
  boundary: GeoJSONGeometry | null;
  source_name: string | null;
  source_url: string | null;
  data_quality: DataQuality;
  supporting_source_count: number;
  last_verified_at: string | null;
  is_demo: boolean;
  created_at: string;
  updated_at: string;
};

export type MonitoringSiteFeature = {
  type: "Feature";
  id: string;
  geometry: GeoJSONGeometry | null;
  properties: MonitoringSiteProperties;
};

export type MonitoringSiteFeatureCollection = {
  type: "FeatureCollection";
  features: MonitoringSiteFeature[];
};

export type HealthResponse = {
  status: string;
  service: string;
};

export type ReadyResponse = {
  status: string;
  database: string;
  postgis: string;
};

export type DataSourceRead = {
  id: string;
  name: string;
  organization: string;
  source_url: string;
  license_name: string | null;
  license_url: string | null;
  retrieved_at: string;
  publication_date: string | null;
  source_type: string;
  geographic_scope: string;
  notes: string | null;
  checksum: string | null;
  created_at: string;
  updated_at: string;
};

export type MonitoringSiteSourceRead = {
  data_source: DataSourceRead;
  source_record_id: string | null;
  evidence_url: string | null;
  verification_notes: string | null;
  verified_at: string | null;
};

export type MonitoringSiteSourceList = {
  monitoring_site_id: string;
  sources: MonitoringSiteSourceRead[];
};

export type SatelliteSceneRead = {
  id: string;
  provider: string;
  collection: string;
  external_item_id: string;
  platform: string | null;
  constellation: string | null;
  acquisition_datetime: string;
  bbox: number[];
  cloud_cover: number | null;
  orbit_direction: string | null;
  relative_orbit: number | null;
  processing_level: string | null;
  asset_names: string[];
  source_url: string | null;
  discovered_at: string;
  checksum: string;
  suitable_for_analysis: boolean | null;
};

export type SatelliteSceneList = {
  monitoring_site_id: string;
  total: number;
  limit: number;
  offset: number;
  scenes: SatelliteSceneRead[];
};

export type SceneQualityAssessmentRead = {
  id: string;
  monitoring_site_id: string;
  satellite_scene_id: string;
  assessment_type: string;
  algorithm_name: string;
  algorithm_version: string;
  aoi_label: string;
  source_provider: string;
  matched_provider_item_id: string | null;
  match_method: string;
  match_confidence: string;
  scl_asset_url: string | null;
  total_pixels: number | null;
  valid_pixels: number | null;
  class_counts: Record<string, number>;
  no_data_fraction: number | null;
  cloud_shadow_fraction: number | null;
  medium_cloud_fraction: number | null;
  high_cloud_fraction: number | null;
  cirrus_fraction: number | null;
  snow_ice_fraction: number | null;
  combined_obstructed_fraction: number | null;
  clear_observation_fraction: number | null;
  bytes_read: number;
  status: string;
  error_message: string | null;
  assessed_at: string;
};

export type SceneQualitySummary = {
  monitoring_site_id: string;
  aoi_label: string | null;
  total_catalogued_scenes: number;
  assessed_scene_count: number;
  technically_suitable_count: number;
  unassessed_scene_count: number;
  failed_count: number;
  latest_assessed_acquisition: string | null;
  best_scene_id: string | null;
  best_clear_observation_fraction: number | null;
  assessments: SceneQualityAssessmentRead[];
};

// --- Exploratory spectral comparison (Milestone 5C-2) --------------------
//
// Descriptive statistics and derived-preview metadata only. Never an
// environmental, pollution, stability, leakage, or safety conclusion --
// see docs/spectral-comparison.md.

export type SpectralIndexName = "NDVI" | "NDWI" | "MNDWI" | "NDMI" | "NBR";

export type SpectralDescriptiveStats = {
  valid_pixel_count: number;
  median: number | null;
  mean: number | null;
  std: number | null;
  p5: number | null;
  p25: number | null;
  p75: number | null;
  p95: number | null;
};

export type SpectralIndexComparison = {
  name: SpectralIndexName;
  formula: string;
  before: SpectralDescriptiveStats;
  after: SpectralDescriptiveStats;
  median_difference: number | null;
  robust_effect_size: number | null;
  label: string;
  denominator_zero_count_before: number;
  denominator_zero_count_after: number;
};

export type SpectralValidPixelStats = {
  square_grid_pixel_count: number;
  circular_aoi_pixel_count: number;
  before_valid_count: number;
  after_valid_count: number;
  intersection_valid_count: number;
};

export type SpectralResultSummary = {
  indices: Partial<Record<SpectralIndexName, SpectralIndexComparison>>;
  valid_pixel_stats: SpectralValidPixelStats;
  aoi_disclaimer: string;
  no_environmental_conclusion_disclaimer: string;
  scientific_limitations: string[];
  before_acquisition_datetime: string;
  after_acquisition_datetime: string;
};

export type SpectralComparisonRunRead = {
  id: string;
  monitoring_site_id: string;
  before_scene_id: string;
  after_scene_id: string;
  control_scene_id: string | null;
  algorithm_name: string;
  algorithm_version: string;
  aoi_label: string;
  target_resolution_m: number;
  mask_definition: Record<string, unknown>;
  band_definitions: Record<string, unknown>;
  processing_parameters: {
    target_crs?: string;
    aoi_pixel_inclusion_rule?: string;
    [key: string]: unknown;
  };
  status: string;
  result_summary: SpectralResultSummary;
  bytes_read: number;
  started_at: string;
  completed_at: string | null;
  error_message: string | null;
};

export type SpectralComparisonRunList = {
  monitoring_site_id: string;
  runs: SpectralComparisonRunRead[];
};

export type SpectralComparisonArtifactRead = {
  id: string;
  comparison_run_id: string;
  artifact_type: string;
  media_type: string;
  sha256: string;
  width: number;
  height: number;
  file_size_bytes: number;
  created_at: string;
};

export type SpectralComparisonArtifactList = {
  comparison_run_id: string;
  artifacts: SpectralComparisonArtifactRead[];
};
