export type RoleCode = 'FIELD_OFFICER' | 'SUPERVISOR' | 'FORENSIC_REVIEWER' | 'SYSTEM_ADMINISTRATOR';

export interface RoleInfo {
  id: string;
  code: RoleCode;
  name: string;
  permissions: string[];
}

export interface UnitInfo {
  id: string;
  code: string;
  name: string;
  zone: string;
  city: string;
  state: string;
  is_active?: boolean;
}

export interface UserProfile {
  id: string;
  operator_id: string;
  email: string;
  full_name: string;
  badge_number?: string | null;
  designation?: string | null;
  phone?: string | null;
  status: string;
  role: RoleInfo;
  unit?: UnitInfo | null;
  last_login_at?: string | null;
  created_at?: string | null;
}

export interface ReferencePatch {
  id?: string;
  patch_index: number;
  patch_code: string;
  label: string;
  role: string;
  expected_r: number;
  expected_g: number;
  expected_b: number;
  expected_l: number;
  expected_a: number;
  expected_b_lab: number;
  delta_e_tolerance?: number | null;
}

export interface ProfileVersion {
  id: string;
  profile_id: string;
  version_number: number;
  version_label: string;
  validation_status: string;
  approval_status: string;
  validation_doc_note?: string | null;
  effective_date: string;
  supported_outcomes: string[];
  calibration_requirements: Record<string, any>;
  classification_parameters: Record<string, any>;
  reference_patches: ReferencePatch[];
  created_at: string;
}

export interface KitProfile {
  id: string;
  profile_code: string;
  name: string;
  description?: string | null;
  is_demo_profile: boolean;
  active_version_id?: string | null;
  active_version?: ProfileVersion | null;
  version_count: number;
  versions: ProfileVersion[];
}

export interface TestingKit {
  id: string;
  kit_code: string;
  name: string;
  manufacturer?: string | null;
  reagent_family: string;
  description?: string | null;
  target_class_note?: string | null;
  default_batch_number?: string | null;
  is_demo_kit: boolean;
  is_active: boolean;
  profiles: KitProfile[];
}

export interface QualityWarning {
  id?: string;
  code: string;
  severity: 'INFO' | 'WARNING' | 'CRITICAL' | string;
  message: string;
  remediation?: string | null;
}

export interface ImageRecord {
  id: string;
  image_role: 'ORIGINAL' | 'CALIBRATED' | 'ROI_CROP' | string;
  url: string;
  original_filename?: string | null;
  mime_type: string;
  file_size_bytes: number;
  width_px: number;
  height_px: number;
  sha256_hash: string;
  capture_source: string;
  is_immutable: boolean;
  quality_score?: number | null;
  quality_status?: string | null;
  quality_report?: {
    status: string;
    quality_score: number;
    is_blocking: boolean;
    metrics: Record<string, any>;
    warnings: QualityWarning[];
  } | null;
  captured_at: string;
}

export interface ObservedPatch {
  patch_code: string;
  label: string;
  expected_rgb: { r: number; g: number; b: number };
  observed_rgb_before: { r: number; g: number; b: number };
  observed_rgb_after: { r: number; g: number; b: number };
  expected_lab: { L: number; a: number; b: number };
  observed_lab_before: { L: number; a: number; b: number };
  observed_lab_after: { L: number; a: number; b: number };
  delta_e_before: number;
  delta_e_after: number;
}

export interface CalibrationReport {
  id: string;
  original_image_id: string;
  calibrated_image_id?: string | null;
  calibrated_image_url?: string | null;
  detection_mode: string;
  card_detected: boolean;
  card_corners?: number[][] | null;
  patches_detected_count: number;
  patches_expected_count: number;
  observed_patches?: ObservedPatch[];
  mean_delta_e_before?: number | null;
  mean_delta_e_after?: number | null;
  max_delta_e_after?: number | null;
  calibration_quality: string;
  illumination_summary?: Record<string, any> | null;
  correction_matrix?: Record<string, any> | null;
  warnings: QualityWarning[];
  created_at: string;
}

export interface ROIBox {
  x: number;
  y: number;
  w: number;
  h: number;
}

export interface ReactionRegionReport {
  id: string;
  source_image_id: string;
  roi_crop_image_id?: string | null;
  roi_crop_url?: string | null;
  selection_mode: string;
  bbox: ROIBox;
  background_removed_ratio?: number | null;
  region_quality_status: string;
  sampled_rgb?: { r: number; g: number; b: number } | null;
  sampled_lab?: { L: number; a: number; b: number } | null;
  std_lab?: { L: number; a: number; b: number } | null;
  pixel_count_used?: number | null;
  created_at: string;
}

export interface ReferenceComparison {
  outcome_label: string;
  description: string;
  reference_lab: { L: number; a: number; b: number };
  reference_rgb?: { r: number; g: number; b: number };
  delta_e_2000: number;
  max_delta_e_threshold: number;
  within_boundary: boolean;
}

export interface AnalysisReport {
  id: string;
  calibration_id?: string | null;
  region_id?: string | null;
  profile_version_id?: string | null;
  algorithm_version: string;
  classifier_mode: string;
  outcome: string;
  confidence_score?: number | null;
  uncertainty_score?: number | null;
  image_quality_status: string;
  calibration_status: string;
  measured_lab?: { L: number; a: number; b: number } | null;
  measured_rgb?: { r: number; g: number; b: number } | null;
  reference_comparisons: ReferenceComparison[];
  decision_rationale: string;
  scientific_disclaimer: string;
  is_latest: boolean;
  warnings: QualityWarning[];
  created_at: string;
}

export interface TestSummary {
  id: string;
  evidence_id: string;
  case_id: string;
  case_number: string;
  sample_reference_id?: string | null;
  officer_id: string;
  officer_operator_id: string;
  officer_name: string;
  unit_id?: string | null;
  unit_code?: string | null;
  unit_name?: string | null;
  testing_date: string;
  location_name: string;
  location_source: string;
  kit_id: string;
  kit_code: string;
  kit_name: string;
  kit_batch_number?: string | null;
  profile_version_label?: string | null;
  profile_validation_status: string;
  workflow_step: number;
  status: string;
  review_status: string;
  sync_status: string;
  machine_outcome?: string | null;
  human_reviewed_outcome?: string | null;
  is_signed: boolean;
  integrity_status: string;
  is_demo_record: boolean;
  record_version: number;
  submitted_at?: string | null;
  created_at: string;
}

export interface AuditEntry {
  sequence_number: number;
  event_id: string;
  actor_operator_id?: string | null;
  action: string;
  resource_type: string;
  resource_id: string;
  details: Record<string, any>;
  ip_address?: string | null;
  occurred_at: string;
  previous_hash: string;
  entry_hash: string;
}

export interface ReviewItem {
  id: string;
  status: string;
  decision?: string | null;
  reviewed_outcome?: string | null;
  comments?: string | null;
  expert_annotations: Array<{
    author_operator_id: string;
    author_name: string;
    author_role: string;
    type: string;
    comment: string;
    created_at: string;
  }>;
  reviewer_name?: string | null;
  reviewer_operator_id?: string | null;
  assigned_at: string;
  reviewed_at?: string | null;
  test?: TestSummary | null;
}

export interface VerificationReport {
  evidence_id: string;
  case_number?: string;
  overall_status: string;
  verified_at: string;
  public_key_id?: string;
  public_key_fingerprint?: string;
  is_simulation?: boolean;
  error?: string;
  checks?: {
    image_hash?: Record<string, any>;
    manifest_hash?: Record<string, any>;
    signature?: Record<string, any>;
    audit_chain?: Record<string, any>;
    record_version?: Record<string, any>;
  };
  manifest_payload?: Record<string, any>;
  limitations: string;
  is_demo_record?: boolean;
}

export interface OfflineDraft {
  id: string; // client idempotency key
  created_at: string;
  sync_status: 'PENDING' | 'SYNCING' | 'FAILED' | 'COMPLETED';
  attempts: number;
  last_error?: string;
  server_evidence_id?: string;
  case_data: {
    reference_number?: string;
    location_name: string;
    location_source: string;
    latitude?: number | null;
    longitude?: number | null;
    gps_accuracy_m?: number | null;
    sample_reference_id: string;
    sample_description?: string;
    notes?: string;
  };
  kit_id: string;
  kit_name: string;
  kit_batch_number?: string;
  image_base64?: string;
  image_mime_type?: string;
  image_filename?: string;
  preliminary_note?: string;
  officer_observations?: string;
  request_manual_review?: boolean;
}
