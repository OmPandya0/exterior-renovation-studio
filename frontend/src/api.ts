import axios from "axios";

export const apiClient = axios.create({
  baseURL: import.meta.env.VITE_API_BASE_URL ?? "http://127.0.0.1:8000",
  timeout: 4000,
});

export type HealthResponse = {
  status: string;
  service: string;
};

export type ProjectStatus = "draft" | "in_progress" | "completed";

export type Project = {
  id: string;
  name: string;
  description: string | null;
  property_location: string | null;
  status: ProjectStatus;
  created_at: string;
  updated_at: string;
};

export type ProjectInput = {
  name: string;
  description?: string;
  property_location?: string;
};

export type ProjectUpdate = Partial<ProjectInput> & { status?: ProjectStatus };

export type DashboardStats = {
  total_projects: number;
  draft_projects: number;
  in_progress_projects: number;
  completed_projects: number;
};

export type ImageAsset = {
  id: string;
  project_id: string;
  original_filename: string;
  display_name: string;
  stored_filename: string;
  storage_path: string;
  mime_type: string;
  file_size_bytes: number;
  width: number;
  height: number;
  created_at: string;
};

export type RegionType = "exterior_wall" | "balcony_wall" | "pillar" | "parapet" | "window" | "door" | "railing" | "gate" | "roof_edge" | "decorative_panel" | "other";
export type RegionPoint = { x: number; y: number };
export type BuildingRegion = {
  id: string;
  project_id: string;
  image_asset_id: string;
  name: string;
  region_type: RegionType;
  points: RegionPoint[];
  color: string;
  notes: string | null;
  provenance: string;
  include_in_project_totals?: boolean;
  created_at: string;
  updated_at: string;
};
export type SamStatus = { available: boolean; ready: boolean; model_version: string; service_status?: string; device?: string; gpu?: { name: string; allocated_mb: number; reserved_mb: number } | null; checkpoint_loaded?: boolean; error?: string };
export type SamCandidate = { png_base64: string; width: number; height: number; pixels: number; prompt_type: "text" | "box"; prompt_value: string | number[]; confidence?: number; bounding_box_xyxy?: number[] };
export type SamResponse = { project_id: string; image_id: string; prompt_type: "text" | "box"; prompt_value: string | number[]; image_dimensions: { width: number; height: number }; mask_count: number; masks: SamCandidate[]; inference_seconds: number; requested_box_xyxy?: number[] };

export type MaterialCategory = "exterior_paint" | "stone_cladding" | "wall_tiles" | "texture_finish" | "railing" | "decorative_panel" | "other";
export type MaterialUnit = "litre" | "square_foot" | "running_foot" | "piece" | "kilogram" | "other";
export type Material = { id: string; name: string; category: string; description: string | null; unit: string; coverage_per_unit: string | number | null; unit_rate: string | number; wastage_percentage: string | number; color: string | null; texture_reference: string | null; render_type: string | null; active: boolean; is_demo: boolean; created_at: string; updated_at: string };
export type RegionMaterialAssignment = { id: string; region_id: string; material_id: string; notes: string | null; created_at: string; updated_at: string; material: Material };
export type RenderSettings = { overlay_opacity: number; texture_scale: number; grout_line_width: number; texture_intensity: number; glass_transparency: number };
export type Render = { id: string; project_id: string; image_asset_id: string; settings_snapshot: RenderSettings; assignment_snapshot: Array<Record<string, string>>; status: string; error_message: string | null; created_at: string };
export type AiRefinement = { id: string; project_id: string; image_asset_id: string; source_render_id: string | null; prompt: string; model: string; status: string; image_url: string | null; created_at: string };

export async function fetchHealth(): Promise<HealthResponse> {
  const response = await apiClient.get<HealthResponse>("/api/health");
  return response.data;
}

export async function fetchProjects(): Promise<Project[]> {
  const response = await apiClient.get<Project[]>("/api/projects");
  return response.data;
}

export async function fetchDashboardStats(): Promise<DashboardStats> {
  const response = await apiClient.get<DashboardStats>("/api/dashboard/stats");
  return response.data;
}

export async function createProject(input: ProjectInput): Promise<Project> {
  const response = await apiClient.post<Project>("/api/projects", input);
  return response.data;
}

export async function updateProject(id: string, input: ProjectUpdate): Promise<Project> {
  const response = await apiClient.patch<Project>(`/api/projects/${id}`, input);
  return response.data;
}

export async function deleteProject(id: string): Promise<void> {
  await apiClient.delete(`/api/projects/${id}`);
}

export function getApiErrorMessage(error: unknown): string {
  if (axios.isAxiosError(error)) {
    const detail = error.response?.data?.detail;
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail)) return detail.map((item) => typeof item === "object" && item && "msg" in item ? String(item.msg) : String(item)).join("; ");
    if (!error.response && error.message) return `API request failed: ${error.message}`;
  }
  if (error instanceof Error && error.message) return error.message;
  return "Something went wrong. Please try again.";
}

export async function fetchProjectImages(projectId: string): Promise<ImageAsset[]> {
  const response = await apiClient.get<ImageAsset[]>(`/api/projects/${projectId}/images`);
  return response.data;
}

export async function uploadProjectImage(
  projectId: string,
  file: File,
  displayName?: string,
  onProgress?: (progress: number) => void,
): Promise<ImageAsset> {
  const formData = new FormData();
  formData.append("image", file);
  if (displayName) formData.append("display_name", displayName);
  const response = await apiClient.post<ImageAsset>(`/api/projects/${projectId}/images`, formData, {
    onUploadProgress: (event) => {
      if (event.total) onProgress?.(Math.round((event.loaded / event.total) * 100));
    },
  });
  return response.data;
}

export async function renameProjectImage(projectId: string, imageId: string, displayName: string): Promise<ImageAsset> {
  const formData = new FormData();
  formData.append("display_name", displayName);
  return (await apiClient.patch<ImageAsset>(`/api/projects/${projectId}/images/${imageId}`, formData)).data;
}

export async function deleteProjectImage(projectId: string, imageId: string): Promise<void> {
  await apiClient.delete(`/api/projects/${projectId}/images/${imageId}`);
}

export function getProjectImageUrl(projectId: string, imageId: string): string {
  return `${apiClient.defaults.baseURL ?? ""}/api/projects/${projectId}/images/${imageId}/file`;
}

export async function fetchRegions(projectId: string, imageId: string): Promise<BuildingRegion[]> {
  const response = await apiClient.get<BuildingRegion[]>(`/api/projects/${projectId}/images/${imageId}/regions`);
  return response.data;
}

export async function createRegion(projectId: string, imageId: string, input: Omit<BuildingRegion, "id" | "project_id" | "image_asset_id" | "created_at" | "updated_at" | "provenance">): Promise<BuildingRegion> {
  const response = await apiClient.post<BuildingRegion>(`/api/projects/${projectId}/images/${imageId}/regions`, input);
  return response.data;
}

export async function updateRegion(projectId: string, regionId: string, input: Partial<Omit<BuildingRegion, "id" | "project_id" | "image_asset_id" | "created_at" | "updated_at" | "provenance">>): Promise<BuildingRegion> {
  const response = await apiClient.patch<BuildingRegion>(`/api/projects/${projectId}/regions/${regionId}`, input);
  return response.data;
}
export async function setRegionTotalsInclusion(projectId: string, regionId: string, include: boolean): Promise<BuildingRegion> { return (await apiClient.patch<BuildingRegion>(`/api/projects/${projectId}/regions/${regionId}`, { include_in_project_totals: include })).data; }

export async function deleteRegion(projectId: string, regionId: string): Promise<void> {
  await apiClient.delete(`/api/projects/${projectId}/regions/${regionId}`);
}

export async function fetchSamStatus(): Promise<SamStatus> { return (await apiClient.get<SamStatus>("/api/sam/status")).data; }
export async function requestSamText(projectId: string, imageId: string, concept: string): Promise<SamResponse> { return (await apiClient.post<SamResponse>(`/api/sam/projects/${projectId}/images/${imageId}/text`, { concept })).data; }
export async function requestSamBox(projectId: string, imageId: string, box: [number, number, number, number]): Promise<SamResponse> { return (await apiClient.post<SamResponse>(`/api/sam/projects/${projectId}/images/${imageId}/box`, { x1: box[0], y1: box[1], x2: box[2], y2: box[3] })).data; }
export async function acceptSamCandidate(projectId: string, imageId: string, candidate: SamCandidate, name: string, regionType: RegionType, color: string): Promise<BuildingRegion> {
  return (await apiClient.post<BuildingRegion>(`/api/sam/projects/${projectId}/images/${imageId}/accept`, { mask_png_base64: candidate.png_base64, width: candidate.width, height: candidate.height, prompt_type: candidate.prompt_type, prompt_value: candidate.prompt_value, confidence: candidate.confidence ?? null, name, region_type: regionType, color })).data;
}

export type Measurement = { id?: string; project_id?: string; region_id: string; image_id?: string; image_name?: string; region_name: string; region_type: string; include_in_project_totals?: boolean; parent_region_id?: string | null; calibration_id?: string | null; measurement_method: string; measurement_status: string; provenance: string; width_m?: string | number | null; height_m?: string | number | null; depth_m?: string | number | null; area_m2?: string | number | null; gross_area_m2?: string | number | null; opening_deduction_m2?: string | number | null; net_area_m2?: string | number | null; surface_area_m2?: string | number | null; linear_length_m?: string | number | null; exposed_faces?: string[] | null; input_snapshot?: Record<string, unknown>; user_note?: string | null; created_at?: string; updated_at?: string };
export type MeasurementInput = { measurement_method: "direct_dimensions" | "manual_area" | "direct_length"; provenance: "user_measured" | "assumption_based" | "manually_corrected"; length_unit?: string; area_unit?: string; width?: string; height?: string; depth?: string; length?: string; area?: string; parent_region_id?: string | null; exposed_faces?: string[]; user_note?: string };
export type ComponentSummary = { region_id: string; region_name: string; region_type: string; status: string; measurement_method: string | null; provenance: string | null; area_m2: string | number | null; linear_length_m: string | number | null; gross_area_m2: string | number | null; opening_deduction_m2: string | number | null; net_area_m2: string | number | null; parent_region_id: string | null; is_confirmed?: boolean };
export type MaterialQuantity = { id: string | null; region_id: string; image_id?: string; image_name?: string; include_in_project_totals?: boolean; region_name: string; region_type: string; material_id: string; material_name: string; material_category: string; material_unit: string; measurement_status: string; measurement_provenance: string | null; area_m2: string | number | null; linear_length_m: string | number | null; coverage_per_unit: string | number | null; coats: string | number; wastage_percentage: string | number; base_quantity: string | number | null; wastage_quantity: string | number | null; final_quantity: string | number | null; quantity_unit: string; status: string };
export type CostEstimateLine = { id: string | null; region_id: string; image_id?: string; image_name?: string; include_in_project_totals?: boolean; region_name: string; region_type: string; material_id: string; material_name: string; material_category: string; quantity: string | number | null; quantity_unit: string; quantity_status: string; measurement_area_m2: string | number | null; material_rate: string | number; material_rate_unit: string; material_cost: string | number | null; labour_method: "area" | "quantity"; labour_rate: string | number | null; labour_cost: string | number | null; total_cost: string | number | null; status: string; error: string | null };
export type CostEstimate = { project_id: string; lines: CostEstimateLine[]; category_totals: Record<string, { material_cost: string | number; labour_cost: string | number; total_cost: string | number }>; material_total: string | number; labour_total: string | number; grand_total: string | number };
export type CalibrationEndpoint = { x: number; y: number };
export type Calibration = { id: string; project_id: string; image_id: string; region_id: string; endpoint_a: CalibrationEndpoint; endpoint_b: CalibrationEndpoint; reference_pixel_distance: string | number; actual_distance_m: string | number; original_distance_value: string; original_distance_unit: string; scale_m_per_px: string | number; scale_ft_per_px: string | number; reference_description: string | null; reference_source_type: string; provenance: string; status: string; image_width_px: number; image_height_px: number; created_at: string; updated_at: string };
export type CalibrationInput = { image_id: string; region_id: string; endpoint_a: CalibrationEndpoint; endpoint_b: CalibrationEndpoint; actual_distance: string; distance_unit: string; reference_description?: string; reference_source_type: "site_measured" | "architectural_drawing" | "known_physical_reference" | "assumed_standard"; provenance: "reference_based" | "assumption_based" | "manually_corrected" };
export type TargetLineInput = { region_id: string; endpoint_a: CalibrationEndpoint; endpoint_b: CalibrationEndpoint };
export type PlanarCalibration = Calibration & { calibration_type: "planar_four_corner"; corners: CalibrationEndpoint[]; actual_width_m: string | number; actual_height_m: string | number; original_width_value: string; original_width_unit: string; original_height_value: string; original_height_unit: string; homography_matrix: number[][]; associated_region_ids: string[] };
export type PlanarCalibrationInput = { image_id: string; region_id: string; corners: CalibrationEndpoint[]; actual_width: string; width_unit: string; actual_height: string; height_unit: string; description?: string; reference_source_type: "site_measured" | "architectural_drawing" | "known_physical_reference" | "assumed_standard"; provenance: "reference_based" | "assumption_based" | "manually_corrected"; associated_region_ids: string[] };
export async function fetchMeasurements(projectId: string, imageId?: string): Promise<Measurement[]> { return (await apiClient.get<Measurement[]>(`/api/projects/${projectId}/measurements`, { params: imageId ? { image_id: imageId } : undefined })).data; }
export async function previewMeasurement(projectId: string, regionId: string, input: MeasurementInput): Promise<Measurement> { return (await apiClient.post<Measurement>(`/api/projects/${projectId}/regions/${regionId}/measurement/preview`, input)).data; }
export async function saveMeasurement(projectId: string, regionId: string, input: MeasurementInput): Promise<Measurement> { return (await apiClient.put<Measurement>(`/api/projects/${projectId}/regions/${regionId}/measurement`, input)).data; }
export async function clearMeasurement(projectId: string, regionId: string): Promise<void> { await apiClient.delete(`/api/projects/${projectId}/regions/${regionId}/measurement`); }
export async function recalculateMeasurement(projectId: string, regionId: string): Promise<Measurement> { return (await apiClient.post<Measurement>(`/api/projects/${projectId}/regions/${regionId}/measurement/recalculate`)).data; }
export async function fetchComponentSummary(projectId: string): Promise<ComponentSummary[]> { return (await apiClient.get<ComponentSummary[]>(`/api/projects/${projectId}/component-summary`)).data; }
export async function fetchQuantities(projectId: string, imageId?: string): Promise<MaterialQuantity[]> { return (await apiClient.get<MaterialQuantity[]>(`/api/projects/${projectId}/quantities`, { params: imageId ? { image_id: imageId } : undefined })).data; }
export async function saveQuantity(projectId: string, regionId: string, input: { material_id: string; coverage_per_unit: string; coats: string; wastage_percentage: string }): Promise<MaterialQuantity> { return (await apiClient.put<MaterialQuantity>(`/api/projects/${projectId}/regions/${regionId}/quantity`, input)).data; }
export async function fetchCostEstimate(projectId: string, imageId?: string): Promise<CostEstimate> { return (await apiClient.get<CostEstimate>(`/api/projects/${projectId}/cost-estimate`, { params: imageId ? { image_id: imageId } : undefined })).data; }
export async function saveCostEstimateLine(projectId: string, regionId: string, input: { material_id: string; material_rate: string; labour_method: "area" | "quantity"; labour_rate: string | null }): Promise<CostEstimateLine> { return (await apiClient.put<CostEstimateLine>(`/api/projects/${projectId}/regions/${regionId}/cost-estimate`, input)).data; }
export async function downloadProjectReport(projectId: string): Promise<Blob> {
  const url = `/api/projects/${projectId}/report`;
  const maxAttempts = 3;
  for (let attempt = 1; attempt <= maxAttempts; attempt += 1) {
    try {
      return (await apiClient.get<Blob>(url, { responseType: "blob", timeout: 20000 })).data;
    } catch (error) {
      const retryable = axios.isAxiosError(error) && (!error.response || error.code === "ECONNABORTED" || error.code === "ETIMEDOUT");
      if (!retryable || attempt === maxAttempts) throw error;
      await new Promise((resolve) => window.setTimeout(resolve, 6000));
    }
  }
  throw new Error("Report download failed after three attempts");
}
export async function fetchCalibrations(projectId: string): Promise<Calibration[]> { return (await apiClient.get<Calibration[]>(`/api/projects/${projectId}/calibrations`)).data; }
export async function previewCalibration(projectId: string, input: CalibrationInput): Promise<Record<string, string | number>> { return (await apiClient.post<Record<string, string | number>>(`/api/projects/${projectId}/calibrations/preview`, input)).data; }
export async function saveCalibration(projectId: string, input: CalibrationInput): Promise<Calibration> { return (await apiClient.post<Calibration>(`/api/projects/${projectId}/calibrations`, input)).data; }
export async function updateCalibration(projectId: string, calibrationId: string, input: CalibrationInput): Promise<Calibration> { return (await apiClient.patch<Calibration>(`/api/projects/${projectId}/calibrations/${calibrationId}`, input)).data; }
export async function deleteCalibration(projectId: string, calibrationId: string): Promise<void> { await apiClient.delete(`/api/projects/${projectId}/calibrations/${calibrationId}`); }
export async function previewTargetLine(projectId: string, calibrationId: string, input: TargetLineInput): Promise<Record<string, string | number>> { return (await apiClient.post<Record<string, string | number>>(`/api/projects/${projectId}/calibrations/${calibrationId}/target/preview`, input)).data; }
export async function saveTargetLine(projectId: string, calibrationId: string, input: TargetLineInput): Promise<Measurement> { return (await apiClient.put<Measurement>(`/api/projects/${projectId}/calibrations/${calibrationId}/target`, input)).data; }
export async function fetchPlanarCalibrations(projectId: string): Promise<PlanarCalibration[]> { return (await apiClient.get<PlanarCalibration[]>(`/api/projects/${projectId}/planar-calibrations`)).data; }
export async function previewPlanarCalibration(projectId: string, input: PlanarCalibrationInput): Promise<Record<string, unknown>> { return (await apiClient.post<Record<string, unknown>>(`/api/projects/${projectId}/planar-calibrations/preview`, input)).data; }
export async function savePlanarCalibration(projectId: string, input: PlanarCalibrationInput): Promise<PlanarCalibration> { return (await apiClient.post<PlanarCalibration>(`/api/projects/${projectId}/planar-calibrations`, input)).data; }
export async function updatePlanarCalibration(projectId: string, calibrationId: string, input: PlanarCalibrationInput): Promise<PlanarCalibration> { return (await apiClient.patch<PlanarCalibration>(`/api/projects/${projectId}/planar-calibrations/${calibrationId}`, input)).data; }
export async function deletePlanarCalibration(projectId: string, calibrationId: string): Promise<void> { await apiClient.delete(`/api/projects/${projectId}/planar-calibrations/${calibrationId}`); }
export async function previewPlanarRegions(projectId: string, calibrationId: string, regionIds: string[]): Promise<{ areas: Array<{ region_id: string; region_name: string; area_m2: string | number; area_sq_ft: string | number }> }> { return (await apiClient.post(`/api/projects/${projectId}/planar-calibrations/${calibrationId}/regions/preview`, { region_ids: regionIds })).data; }
export async function savePlanarRegions(projectId: string, calibrationId: string, regionIds: string[]): Promise<{ areas: Array<{ region_id: string; region_name: string; area_m2: string | number; area_sq_ft: string | number }> }> { return (await apiClient.put(`/api/projects/${projectId}/planar-calibrations/${calibrationId}/regions`, { region_ids: regionIds })).data; }

export async function fetchMaterials(filters: { search?: string; category?: string; active?: boolean } = {}): Promise<Material[]> {
  const response = await apiClient.get<Material[]>("/api/materials", { params: filters });
  return response.data;
}

export async function createMaterial(input: Partial<Material>): Promise<Material> {
  const response = await apiClient.post<Material>("/api/materials", input);
  return response.data;
}

export async function updateMaterial(id: string, input: Partial<Material>): Promise<Material> {
  const response = await apiClient.patch<Material>(`/api/materials/${id}`, input);
  return response.data;
}

export async function deleteMaterial(id: string): Promise<void> {
  await apiClient.delete(`/api/materials/${id}`);
}

export async function fetchAssignments(projectId: string, regionId: string): Promise<RegionMaterialAssignment[]> {
  const response = await apiClient.get<RegionMaterialAssignment[]>(`/api/projects/${projectId}/regions/${regionId}/materials`);
  return response.data;
}

export async function createAssignment(projectId: string, regionId: string, materialId: string, notes?: string): Promise<RegionMaterialAssignment> {
  const response = await apiClient.post<RegionMaterialAssignment>(`/api/projects/${projectId}/regions/${regionId}/materials`, { material_id: materialId, notes });
  return response.data;
}

export async function replaceAssignment(projectId: string, regionId: string, materialId: string, notes?: string): Promise<RegionMaterialAssignment> {
  return (await apiClient.post<RegionMaterialAssignment>(`/api/projects/${projectId}/regions/${regionId}/materials/replace`, { material_id: materialId, notes })).data;
}

export async function updateAssignment(projectId: string, regionId: string, assignmentId: string, notes: string): Promise<RegionMaterialAssignment> {
  const response = await apiClient.patch<RegionMaterialAssignment>(`/api/projects/${projectId}/regions/${regionId}/materials/${assignmentId}`, { notes });
  return response.data;
}

export async function deleteAssignment(projectId: string, regionId: string, assignmentId: string): Promise<void> {
  await apiClient.delete(`/api/projects/${projectId}/regions/${regionId}/materials/${assignmentId}`);
}

export async function fetchRenders(projectId: string, imageId: string): Promise<Render[]> { return (await apiClient.get<Render[]>(`/api/projects/${projectId}/images/${imageId}/renders`)).data; }
export async function createRender(projectId: string, imageId: string, settings: RenderSettings): Promise<Render> {
  const url = `/api/projects/${projectId}/images/${imageId}/renders`;
  const maxAttempts = 3;
  for (let attempt = 1; attempt <= maxAttempts; attempt += 1) {
    try {
      return (await apiClient.post<Render>(url, { settings }, { timeout: 20000 })).data;
    } catch (error) {
      const retryable = axios.isAxiosError(error) && (!error.response || error.code === "ECONNABORTED" || error.code === "ETIMEDOUT");
      if (!retryable || attempt === maxAttempts) throw error;
      await new Promise((resolve) => window.setTimeout(resolve, 6000));
    }
  }
  throw new Error("Render request failed after three attempts");
}
export async function deleteRender(projectId: string, imageId: string, renderId: string): Promise<void> { await apiClient.delete(`/api/projects/${projectId}/images/${imageId}/renders/${renderId}`); }
export function getRenderFileUrl(projectId: string, imageId: string, renderId: string): string { return `${apiClient.defaults.baseURL ?? ""}/api/projects/${projectId}/images/${imageId}/renders/${renderId}/file`; }
export async function previewAiRefinementPrompt(projectId: string, imageId: string, renderId: string, additionalInstructions = ""): Promise<{ render_id: string; prompt: string; model: string }> { return (await apiClient.post(`/api/projects/${projectId}/images/${imageId}/ai-refinements/prompt`, { render_id: renderId, additional_instructions: additionalInstructions }, { timeout: 20000 })).data; }
export async function requestAiRefinement(projectId: string, imageId: string, renderId: string, additionalInstructions = ""): Promise<AiRefinement> { return (await apiClient.post<AiRefinement>(`/api/projects/${projectId}/images/${imageId}/ai-refinements`, { render_id: renderId, additional_instructions: additionalInstructions }, { timeout: 130000 })).data; }
export async function fetchAiRefinements(projectId: string, imageId: string): Promise<AiRefinement[]> { return (await apiClient.get<AiRefinement[]>(`/api/projects/${projectId}/images/${imageId}/ai-refinements`, { timeout: 20000 })).data; }
export function getAiRefinementFileUrl(projectId: string, imageId: string, refinementId: string): string { return `${apiClient.defaults.baseURL ?? ""}/api/projects/${projectId}/images/${imageId}/ai-refinements/${refinementId}/file`; }

