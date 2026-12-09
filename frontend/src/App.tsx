import { type ChangeEvent, type DragEvent, type FormEvent, type ReactNode, useEffect, useRef, useState } from "react";
import SamPolygonEditor from "./SamPolygonEditor";
import SamPolygonEditorRebuilt from "./SamPolygonEditorRebuilt";
import MeasurementsPage from "./MeasurementsPage";
import MaterialQuantitiesPage from "./MaterialQuantitiesPage";
import CostEstimationPage from "./CostEstimationPage";
import {
  ArrowUpRight,
  Check,
  FolderKanban,
  Gauge,
  ImagePlus,
  Library,
  LayoutDashboard,
  Menu,
  Pencil,
  Plus,
  RefreshCw,
  Settings,
  Sparkles,
  Trash2,
  Upload,
  X,
} from "lucide-react";

import { acceptSamCandidate, createProject, DashboardStats, deleteProject, deleteProjectImage, fetchAiRefinements, fetchDashboardStats, fetchHealth, fetchProjectImages, fetchProjects, fetchRegions, fetchSamStatus, getApiErrorMessage, getProjectImageUrl, ImageAsset, Project, ProjectStatus, RegionType, requestSamBox, requestSamText, updateProject, uploadProjectImage, renameProjectImage, createRegion, updateRegion, deleteRegion, BuildingRegion, fetchMaterials, Material, createMaterial, updateMaterial, fetchAssignments, createAssignment, replaceAssignment, updateAssignment, deleteAssignment, RegionMaterialAssignment, createRender, deleteRender, fetchRenders, getRenderFileUrl, Render, RenderSettings, SamCandidate, previewAiRefinementPrompt, requestAiRefinement, getAiRefinementFileUrl, AiRefinement } from "./api";
import { Circle, Image as KonvaImage, Layer, Line, Stage, Text } from "react-konva";
import type { KonvaEventObject } from "konva/lib/Node";
import { canvasToOriginal, fitToView, hasMinimumPolygonPoints, originalToCanvas, validPolygonPoints, type Point, type Viewport, zoomAt } from "./coordinateTransform";
import { scopeRendersToImage, shouldApplyImageScopedResponse } from "./renderState";
import { canSavePolygon, clampPointToImage, insertPolygonVertex, isPointWithinImage, isValidPolygonGeometry, movePolygonVertex, polygonLinePoints } from "./polygonEditorState";
import { projectForRoute, routeHash, routeTargetFromLocation, type RouteTarget } from "./appNavigation";

type ConnectionState = "loading" | "connected" | "disconnected";
type View = "overview" | "projects" | "project" | "materials" | "measurements" | "quantities" | "cost-estimate";
type ModalMode = "create" | "edit" | null;
function readRouteTarget(): RouteTarget {
  return routeTargetFromLocation(window.location.hash, window.localStorage.getItem("exterior-renovation.selected-project-id"));
}

const navItems = [
  { label: "Overview", icon: LayoutDashboard, view: "overview" as const },
  { label: "Projects", icon: FolderKanban, view: "projects" as const },
  { label: "Materials", icon: Library, view: "materials" as const },
  { label: "Measurements", icon: Gauge, view: "measurements" as const },
  { label: "Quantities", icon: Library, view: "quantities" as const },
  { label: "Cost estimate", icon: Library, view: "cost-estimate" as const },
];

const emptyStats: DashboardStats = { total_projects: 0, draft_projects: 0, in_progress_projects: 0, completed_projects: 0 };

function App() {
  const [connection, setConnection] = useState<ConnectionState>("loading");
  const [view, setView] = useState<View>("overview");
  const [projects, setProjects] = useState<Project[]>([]);
  const [stats, setStats] = useState<DashboardStats>(emptyStats);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [modalMode, setModalMode] = useState<ModalMode>(null);
  const [editingProject, setEditingProject] = useState<Project | null>(null);
  const [selectedProject, setSelectedProject] = useState<Project | null>(null);
  const [routeTarget, setRouteTarget] = useState<RouteTarget>(() => readRouteTarget());
  const pendingMeasurements = useRef(false);

  const loadWorkspace = async () => {
    setLoading(true);
    setError("");
    try {
      const [projectData, statsData] = await Promise.all([fetchProjects(), fetchDashboardStats()]);
      setProjects(projectData);
      setStats(statsData);
      const target = routeTarget;
      const routedProject = projectForRoute(projectData, target);
      if (pendingMeasurements.current && projectData[0]) { pendingMeasurements.current = false; setSelectedProject(projectData[0]); navigate({ view: "measurements", projectId: projectData[0].id }); }
      else if (target && routedProject) { setSelectedProject(routedProject); setView(target.view); }
      else if (target) { setSelectedProject(null); setView("projects"); setError("That project could not be found. Choose an existing project to continue."); }
    } catch (loadError) {
      setError(getApiErrorMessage(loadError));
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    const handleHashChange = () => setRouteTarget(readRouteTarget());
    window.addEventListener("hashchange", handleHashChange);
    fetchHealth()
      .then(() => setConnection("connected"))
      .catch(() => setConnection("disconnected"));
    void loadWorkspace();
    return () => window.removeEventListener("hashchange", handleHashChange);
  }, []);

  useEffect(() => {
    if (!routeTarget || !projects.length) return;
    const project = projectForRoute(projects, routeTarget);
    if (project) { setSelectedProject(project); setView(routeTarget.view); }
  }, [projects, routeTarget]);

  const navigate = (target: RouteTarget) => {
    if (!target) { window.history.pushState({}, "", `${window.location.pathname}${window.location.search}`); setRouteTarget(null); return; }
    window.localStorage.setItem("exterior-renovation.selected-project-id", target.projectId);
    window.location.hash = routeHash(target);
    setRouteTarget(target);
  };

  const openCreate = () => { setEditingProject(null); setModalMode("create"); };
  const openEdit = (project: Project) => { setEditingProject(project); setModalMode("edit"); };
  const openProject = (project: Project) => { setSelectedProject(project); navigate({ view: "project", projectId: project.id }); };
  const openMeasurements = () => { const project = selectedProject ?? projects.find((item) => item.id === routeTarget?.projectId) ?? projects[0]; if (project) { setSelectedProject(project); navigate({ view: "measurements", projectId: project.id }); } else { pendingMeasurements.current = true; setView("measurements"); setError(loading ? "Loading projects before opening Measurements…" : "No project is available. Create or select a project first."); } };
  const openQuantities = () => { const project = selectedProject ?? projects.find((item) => item.id === routeTarget?.projectId) ?? projects[0]; if (project) { setSelectedProject(project); navigate({ view: "quantities", projectId: project.id }); } else { setView("quantities"); setError(loading ? "Loading projects before opening Quantities…" : "No project is available. Create or select a project first."); } };
  const openCostEstimate = () => { const project = selectedProject ?? projects.find((item) => item.id === routeTarget?.projectId) ?? projects[0]; if (project) { setSelectedProject(project); navigate({ view: "cost-estimate", projectId: project.id }); } else { setView("cost-estimate"); setError(loading ? "Loading projects before opening Cost estimate…" : "No project is available. Create or select a project first."); } };
  const handleSave = async (input: ProjectFormInput) => {
    if (modalMode === "edit" && editingProject) await updateProject(editingProject.id, input);
    else await createProject(input);
    setModalMode(null);
    await loadWorkspace();
  };
  const handleDelete = async (project: Project) => {
    if (!window.confirm(`Delete “${project.name}”? This cannot be undone.`)) return;
    try { await deleteProject(project.id); await loadWorkspace(); }
    catch (deleteError) { setError(getApiErrorMessage(deleteError)); }
  };

  if (view === "cost-estimate") return selectedProject ? <CostEstimationPage project={selectedProject} onBack={() => navigate({ view: "project", projectId: selectedProject.id })} /> : <section className="empty-state"><h3>Select a project</h3><p>Choose a project before opening Cost estimate.</p><button className="small-button" type="button" onClick={() => void loadWorkspace()}>Retry</button></section>;
  return (
    <div className="app-shell">
      <aside className="sidebar">
        <div className="brand-block">
          <div className="brand-mark">ER</div>
          <div>
            <p className="brand-name">Exterior Renovation</p>
            <p className="brand-subtitle">Studio</p>
          </div>
        </div>

        <div className="workspace-label">WORKSPACE</div>
        <nav className="nav-list" aria-label="Primary navigation">
          {navItems.map(({ label, icon: Icon, view: itemView }) => (
            <button className={`nav-item ${view === itemView ? "active" : ""}`} key={label} type="button" onClick={() => itemView === "measurements" ? openMeasurements() : itemView === "quantities" ? openQuantities() : itemView === "cost-estimate" ? openCostEstimate() : setView(itemView)}>
              <Icon size={18} strokeWidth={1.8} />
              <span>{label}</span>
            </button>
          ))}
        </nav>

        <div className="sidebar-footer">
          <button className="nav-item" type="button">
            <Settings size={18} strokeWidth={1.8} />
            <span>Settings</span>
          </button>
          <div className="local-note">
            <span className="local-dot" />
            <span>Local workspace</span>
          </div>
        </div>
      </aside>

      <main className="main-content">
        <header className="topbar">
          <button className="mobile-menu" type="button" aria-label="Open navigation">
            <Menu size={20} />
          </button>
          <div className="breadcrumbs">
            <span>Workspace</span>
            <span className="breadcrumb-divider">/</span>
            <strong>{view === "overview" ? "Overview" : view === "materials" ? "Materials" : view === "measurements" ? "Measurements" : view === "quantities" ? "Quantities" : (view as string) === "cost-estimate" ? "Cost estimate" : view === "project" ? "Project detail" : "Projects"}</strong>
          </div>
          <div className="topbar-actions">
            <div className={`connection-pill ${connection}`}>
              <span className="connection-dot" />
              {connection === "loading" && "Checking API"}
              {connection === "connected" && "API connected"}
              {connection === "disconnected" && "API disconnected"}
            </div>
            <div className="avatar">AR</div>
          </div>
        </header>

        <div className="content-wrap">
          {view === "overview" ? <Overview stats={stats} projects={projects} loading={loading} error={error} onCreate={openCreate} onProjects={() => setView("projects")} onOpen={openProject} onRefresh={loadWorkspace} /> : view === "projects" ? <ProjectsPage projects={projects} loading={loading} error={error} onCreate={openCreate} onEdit={openEdit} onDelete={handleDelete} onOpen={openProject} onRefresh={loadWorkspace} /> : view === "materials" ? <MaterialsPage /> : view === "measurements" ? selectedProject ? <MeasurementsPage project={selectedProject} onBack={() => navigate({ view: "project", projectId: selectedProject.id })} /> : <section className="empty-state">{error && <p className="validation-message" role="alert">{error}</p>}<h3>Select a project</h3><p>Choose a project before opening Measurements.</p><button className="secondary-button" type="button" onClick={() => setView("projects")}>Go to projects</button><button className="small-button" type="button" onClick={() => void loadWorkspace()}>Retry</button></section> : view === "quantities" ? selectedProject ? <MaterialQuantitiesPage project={selectedProject} onBack={() => navigate({ view: "project", projectId: selectedProject.id })} /> : <section className="empty-state"><h3>Select a project</h3><p>Choose a project before opening Quantities.</p><button className="small-button" type="button" onClick={() => void loadWorkspace()}>Retry</button></section> : selectedProject ? <ProjectDetail project={selectedProject} onBack={() => { navigate(null); setView("projects"); }} onMeasurements={openMeasurements} initialImageId={routeTarget?.view === "project" ? routeTarget.imageId ?? null : null} onImageSelect={(imageId) => navigate({ view: "project", projectId: selectedProject.id, ...(imageId ? { imageId } : {}) })} /> : null}
        </div>
      </main>
      {modalMode && <ProjectModal mode={modalMode} project={editingProject} onClose={() => setModalMode(null)} onSave={handleSave} />}
    </div>
  );
}

type ProjectFormInput = { name: string; description: string; property_location: string; status: ProjectStatus };

function Overview({ stats, projects, loading, error, onCreate, onProjects, onOpen, onRefresh }: { stats: DashboardStats; projects: Project[]; loading: boolean; error: string; onCreate: () => void; onProjects: () => void; onOpen: (project: Project) => void; onRefresh: () => Promise<void> }) {
  return <>
    <section className="welcome-row"><div><p className="eyebrow">Monday, project overview</p><h1>Plan with clarity.</h1><p className="welcome-copy">Turn exterior ideas into a considered renovation plan.</p></div><button className="primary-button" type="button" onClick={onCreate}><Plus size={18} />New project</button></section>
    {error && <ErrorBanner message={error} onRetry={onRefresh} />}
    <section className="metric-grid" aria-label="Workspace summary"><Metric icon={<FolderKanban size={19} />} color="blue" label="Active projects" value={stats.in_progress_projects} hint="In progress" /><Metric icon={<Gauge size={19} />} color="green" label="Plans completed" value={stats.completed_projects} hint="Completed" /><Metric icon={<Sparkles size={19} />} color="amber" label="Draft projects" value={stats.draft_projects} hint="Ready to plan" /></section>
    <section className="workspace-grid"><article className="panel create-panel"><div className="panel-heading"><div><p className="eyebrow">Get started</p><h2>Create your first renovation plan</h2></div><div className="heading-icon"><ArrowUpRight size={18} /></div></div><p className="panel-copy">Set up a project to organize photos, mark exterior regions, compare materials, and build a clear estimate.</p><div className="setup-steps"><div className="setup-step"><span>01</span><p>Add a project brief</p></div><div className="setup-step"><span>02</span><p>Upload exterior photos</p></div><div className="setup-step"><span>03</span><p>Explore materials and costs</p></div></div><button className="secondary-button" type="button" onClick={onCreate}><Plus size={17} /> Create project</button></article><article className="panel recent-panel"><div className="panel-heading"><div><p className="eyebrow">Your workspace</p><h2>Recent projects</h2></div><button className="text-button" type="button" onClick={onProjects}>View all <ArrowUpRight size={14} /></button></div>{loading ? <LoadingState /> : projects.length === 0 ? <EmptyState compact onCreate={onCreate} /> : <ProjectRows projects={projects.slice(0, 3)} onEdit={() => undefined} onDelete={() => Promise.resolve()} onOpen={onOpen} compact />}</article></section>
  </>;
}

function ProjectsPage({ projects, loading, error, onCreate, onEdit, onDelete, onOpen, onRefresh }: { projects: Project[]; loading: boolean; error: string; onCreate: () => void; onEdit: (project: Project) => void; onDelete: (project: Project) => Promise<void>; onOpen: (project: Project) => void; onRefresh: () => Promise<void> }) {
  return <><section className="welcome-row"><div><p className="eyebrow">Workspace / projects</p><h1>Projects.</h1><p className="welcome-copy">Keep every exterior renovation plan organized in one place.</p></div><div className="page-actions"><button className="icon-button" type="button" aria-label="Refresh projects" onClick={() => void onRefresh()}><RefreshCw size={16} /></button><button className="primary-button" type="button" onClick={onCreate}><Plus size={18} />New project</button></div></section>{error && <ErrorBanner message={error} onRetry={onRefresh} />}<section className="panel projects-panel">{loading ? <LoadingState /> : projects.length === 0 ? <EmptyState onCreate={onCreate} /> : <ProjectRows projects={projects} onEdit={onEdit} onDelete={onDelete} onOpen={onOpen} />}</section></>;
}

function Metric({ icon, color, label, value, hint }: { icon: ReactNode; color: string; label: string; value: number; hint: string }) { return <article className="metric-card"><div className={`metric-icon ${color}`}>{icon}</div><div><p>{label}</p><strong>{value}</strong></div><span className="metric-trend">{hint}</span></article>; }
function ProjectRows({ projects, onEdit, onDelete, onOpen, compact = false }: { projects: Project[]; onEdit: (project: Project) => void; onDelete: (project: Project) => Promise<void>; onOpen?: (project: Project) => void; compact?: boolean }) { return <div className={`project-list ${compact ? "compact" : ""}`}>{projects.map((project) => <div className={`project-row ${onOpen ? "clickable" : ""}`} key={project.id} onClick={() => onOpen?.(project)} role={onOpen ? "button" : undefined} tabIndex={onOpen ? 0 : undefined}><div className="project-symbol"><FolderKanban size={17} /></div><div className="project-info"><strong>{project.name}</strong><span>{project.property_location || "No location added"}</span></div><StatusBadge status={project.status} /><div className="project-actions"><button className="row-action" type="button" aria-label={`Edit ${project.name}`} onClick={(event) => { event.stopPropagation(); onEdit(project); }}><Pencil size={15} /></button><button className="row-action danger" type="button" aria-label={`Delete ${project.name}`} onClick={(event) => { event.stopPropagation(); void onDelete(project); }}><Trash2 size={15} /></button></div></div>)}</div>; }
function StatusBadge({ status }: { status: ProjectStatus }) { return <span className={`status-badge ${status}`}>{status.replace("_", " ")}</span>; }
function LoadingState() { return <div className="inline-state">Loading projects…</div>; }
function EmptyState({ onCreate, compact = false }: { onCreate: () => void; compact?: boolean }) { return <div className={`empty-state ${compact ? "compact" : ""}`}><div className="empty-icon"><FolderKanban size={22} /></div><h3>{compact ? "No projects yet" : "Start with a project"}</h3><p>Create a project to begin organizing your renovation work.</p>{!compact && <button className="secondary-button" type="button" onClick={onCreate}><Plus size={16} />Create project</button>}</div>; }
function ErrorBanner({ message, onRetry }: { message: string; onRetry: () => Promise<void> }) { return <div className="error-banner"><span>{message}</span><button type="button" onClick={() => void onRetry()}>Try again</button></div>; }

function ProjectModal({ mode, project, onClose, onSave }: { mode: Exclude<ModalMode, null>; project: Project | null; onClose: () => void; onSave: (input: ProjectFormInput) => Promise<void> }) {
  const [name, setName] = useState(project?.name ?? "");
  const [description, setDescription] = useState(project?.description ?? "");
  const [location, setLocation] = useState(project?.property_location ?? "");
  const [status, setStatus] = useState<ProjectStatus>(project?.status ?? "draft");
  const [validation, setValidation] = useState("");
  const [saving, setSaving] = useState(false);
  const submit = async (event: FormEvent) => { event.preventDefault(); if (!name.trim()) { setValidation("Project name is required."); return; } setValidation(""); setSaving(true); try { await onSave({ name: name.trim(), description: description.trim(), property_location: location.trim(), status }); } catch (saveError) { setValidation(getApiErrorMessage(saveError)); } finally { setSaving(false); } };
  return <div className="modal-backdrop" role="presentation" onMouseDown={(event) => { if (event.target === event.currentTarget) onClose(); }}><section className="modal-card" role="dialog" aria-modal="true" aria-labelledby="project-modal-title"><div className="modal-header"><div><p className="eyebrow">{mode === "edit" ? "Edit project" : "New project"}</p><h2 id="project-modal-title">{mode === "edit" ? "Refine your project" : "Create a renovation project"}</h2></div><button className="close-button" type="button" aria-label="Close dialog" onClick={onClose}><X size={19} /></button></div><form onSubmit={(event) => void submit(event)}><label>Project name<input value={name} onChange={(event) => setName(event.target.value)} placeholder="e.g. Oak Street exterior" maxLength={120} autoFocus /></label><label>Description<span className="optional">Optional</span><textarea value={description} onChange={(event) => setDescription(event.target.value)} placeholder="What would you like to change?" maxLength={1000} rows={3} /></label><label>Property location<span className="optional">Optional</span><input value={location} onChange={(event) => setLocation(event.target.value)} placeholder="Address or area" maxLength={250} /></label>{mode === "edit" && <label>Status<select value={status} onChange={(event) => setStatus(event.target.value as ProjectStatus)}><option value="draft">Draft</option><option value="in_progress">In progress</option><option value="completed">Completed</option></select></label>}{validation && <p className="validation-message">{validation}</p>}<div className="modal-actions"><button className="cancel-button" type="button" onClick={onClose}>Cancel</button><button className="primary-button" type="submit" disabled={saving}>{saving ? "Saving…" : <><Check size={16} />{mode === "edit" ? "Save changes" : "Create project"}</>}</button></div></form></section></div>;
}

function ProjectDetail({ project, onBack, onMeasurements, initialImageId, onImageSelect }: { project: Project; onBack: () => void; onMeasurements: () => void; initialImageId: string | null; onImageSelect: (imageId: string) => void }) {
  const [images, setImages] = useState<ImageAsset[]>([]);
  const [loading, setLoading] = useState(true);
  const [uploading, setUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [error, setError] = useState("");
  const [editorImage, setEditorImage] = useState<ImageAsset | null>(null);
  const [regionRevision, setRegionRevision] = useState(0);

  const loadImages = async () => {
    setLoading(true);
    setError("");
    try {
      const next = await fetchProjectImages(project.id);
      setImages(next);
      setEditorImage((current) => next.find((image) => image.id === (initialImageId ?? current?.id)) ?? null);
    }
    catch (loadError) { setError(getApiErrorMessage(loadError)); }
    finally { setLoading(false); }
  };

  useEffect(() => { setEditorImage(null); void loadImages(); }, [project.id, initialImageId]);

  const selectImage = (image: ImageAsset) => { setEditorImage(image); onImageSelect(image.id); };

  const uploadFiles = async (files: File[]) => {
    if (!files.length) return;
    setUploading(true);
    setError("");
    try {
      if (files.length > Math.max(0, 5 - images.length)) throw new Error(`A project can contain a maximum of five images. You can add ${Math.max(0, 5 - images.length)} more.`);
      for (const file of files) {
        setUploadProgress(0);
        await uploadProjectImage(project.id, file, file.name.replace(/\.[^.]+$/, ""), setUploadProgress);
      }
      await loadImages();
    } catch (uploadError) { setError(getApiErrorMessage(uploadError)); }
    finally { setUploading(false); setUploadProgress(0); }
  };

  const handleInput = (event: ChangeEvent<HTMLInputElement>) => {
    if (event.target.files) void uploadFiles(Array.from(event.target.files));
    event.target.value = "";
  };
  const handleDrop = (event: DragEvent<HTMLLabelElement>) => {
    event.preventDefault();
    void uploadFiles(Array.from(event.dataTransfer.files));
  };
  const handleDelete = async (image: ImageAsset) => {
    if (!window.confirm(`Delete “${image.original_filename}”? This cannot be undone.`)) return;
    try { await deleteProjectImage(project.id, image.id); if (editorImage?.id === image.id) { setEditorImage(null); onImageSelect(""); } await loadImages(); }
    catch (deleteError) { setError(getApiErrorMessage(deleteError)); }
  };

  const handleRename = async (image: ImageAsset) => {
    const name = window.prompt("Image name", image.display_name);
    if (name === null || !name.trim()) return;
    try { const updated = await renameProjectImage(project.id, image.id, name.trim()); setImages((current) => current.map((item) => item.id === updated.id ? updated : item)); if (editorImage?.id === updated.id) setEditorImage(updated); }
    catch (renameError) { setError(getApiErrorMessage(renameError)); }
  };

  return <>
    <section className="detail-header"><div><button className="back-button" type="button" onClick={onBack}>← Back to projects</button><p className="eyebrow">Project photos</p><h1>{project.name}</h1><p className="welcome-copy">{project.property_location || "No property location added"}</p></div></section><p className="one-building-disclaimer">This renovation project is intended for <strong>ONE building only</strong>. All photographs uploaded to this project must represent the same physical building.</p>
    {error && <ErrorBanner message={error} onRetry={loadImages} />}
    <section className="photo-upload-panel"><label className="drop-zone" onDragOver={(event) => event.preventDefault()} onDrop={handleDrop}><input type="file" disabled={images.length >= 5} accept="image/jpeg,image/png,image/webp" multiple onChange={handleInput} /><div className="upload-illustration"><ImagePlus size={25} /></div><strong>{uploading ? `Uploading… ${uploadProgress}%` : "Drop exterior photos here"}</strong><span>or choose multiple files from your computer</span><small>{images.length} / 5 images · JPEG, PNG or WebP · maximum 15 MB per image</small></label></section>
    {editorImage && <SamPolygonEditorRebuilt project={project} images={images} selectedImage={editorImage} onSelectImage={selectImage} onClose={() => { setEditorImage(null); onImageSelect(""); }} onRegionChanged={() => setRegionRevision((current) => current + 1)} />}
    {editorImage && <RegionAssignmentDock key={`${editorImage.id}-${regionRevision}`} projectId={project.id} imageId={editorImage.id} />}
    {editorImage && <RenderPanel key={editorImage.id} projectId={project.id} image={editorImage} />}
    <section className="photo-section"><div className="section-heading"><div><p className="eyebrow">Original images</p><h2>{images.length} / 5 {images.length === 1 ? "photo" : "photos"}</h2></div><button className="icon-button" type="button" aria-label="Refresh photos" onClick={() => void loadImages()}><RefreshCw size={16} /></button></div>{loading ? <LoadingState /> : images.length === 0 ? <div className="photo-empty"><Upload size={20} /><span>Your uploaded exterior photos will appear here.</span></div> : <div className="photo-grid">{images.map((image) => <article className={`photo-card ${editorImage?.id === image.id ? "selected" : ""}`} key={image.id} onClick={() => selectImage(image)}><img src={getProjectImageUrl(project.id, image.id)} alt={image.display_name} /><div className="photo-meta"><strong title={image.display_name}>{image.display_name}</strong><span>{formatBytes(image.file_size_bytes)} · {image.width} × {image.height}</span><button className="photo-open" type="button" onClick={(event) => { event.stopPropagation(); selectImage(image); }}>Annotate regions</button></div><button className="photo-rename" type="button" onClick={(event) => { event.stopPropagation(); void handleRename(image); }}>Rename</button><button className="photo-delete" type="button" aria-label={`Delete ${image.display_name}`} onClick={(event) => { event.stopPropagation(); void handleDelete(image); }}><Trash2 size={15} /></button></article>)}</div>}</section>
  </>;
}

const defaultRenderSettings: RenderSettings = { overlay_opacity: 0.6, texture_scale: 1, grout_line_width: 2, texture_intensity: 0.15, glass_transparency: 0.45 };
function RenderPanel({ projectId, image }: { projectId: string; image: ImageAsset }) {
  const [renders, setRenders] = useState<Render[]>([]);
  const [selected, setSelected] = useState<Render | null>(null);
  const [settings, setSettings] = useState(defaultRenderSettings);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const requestVersion = useRef(0);
  const load = async () => { const imageId = image.id; const version = ++requestVersion.current; try { const items = await fetchRenders(projectId, imageId); if (!shouldApplyImageScopedResponse(imageId, image.id, version, requestVersion.current)) return; const scoped = scopeRendersToImage(items, imageId); setRenders(scoped); setSelected(scoped.find((item) => item.status === "succeeded") ?? null); } catch (err) { if (shouldApplyImageScopedResponse(imageId, image.id, version, requestVersion.current)) setError(`Unable to load saved renders: ${getApiErrorMessage(err)}`); } };
  useEffect(() => { setError(""); void load(); return () => { requestVersion.current += 1; }; }, [projectId, image.id]);
  const start = async () => { const imageId = image.id; const version = requestVersion.current; setBusy(true); setError(""); try { const item = await createRender(projectId, imageId, settings); if (!shouldApplyImageScopedResponse(imageId, image.id, version, requestVersion.current) || item.image_asset_id !== imageId) return; setRenders((current) => [item, ...scopeRendersToImage(current, imageId)]); setSelected(item); } catch (err) { if (shouldApplyImageScopedResponse(imageId, image.id, version, requestVersion.current)) setError(getApiErrorMessage(err)); } finally { if (shouldApplyImageScopedResponse(imageId, image.id, version, requestVersion.current)) setBusy(false); } };
  const remove = async () => { if (!selected) return; await deleteRender(projectId, image.id, selected.id); setRenders((current) => current.filter((item) => item.id !== selected.id)); setSelected(null); };
  return <section className="render-panel"><div className="section-heading"><div><p className="eyebrow">Deterministic preview</p><h2>Before / after rendering</h2></div><button className="primary-button" type="button" disabled={busy} onClick={() => void start()}>{busy ? "Rendering…" : "Render preview"}</button></div><p className="muted">Conceptual preview only. This applies your active material assignments to the saved masks; it is not a photorealistic or AI-generated result.</p><div className="render-settings">{([["overlay_opacity", "Overlay opacity", 0, 1, 0.05], ["texture_scale", "Texture scale", 0.25, 8, 0.25], ["texture_intensity", "Texture intensity", 0, 1, 0.05], ["glass_transparency", "Glass transparency", 0, 1, 0.05]] as const).map(([key, label, min, max, step]) => <label key={key}>{label}<input type="number" min={min} max={max} step={step} value={settings[key]} onChange={(event) => setSettings({ ...settings, [key]: Number(event.target.value) })} /></label>)}<label>Grout width<input type="number" min="0" max="20" value={settings.grout_line_width} onChange={(event) => setSettings({ ...settings, grout_line_width: Number(event.target.value) })} /></label></div>{error && <ErrorBanner message={error} onRetry={async () => { await load(); }} />}{renders.length === 0 ? <p className="muted">No saved renders yet. Assign an active material to a region before rendering.</p> : <><label className="render-select">Saved render<select value={selected?.id ?? ""} onChange={(event) => setSelected(renders.find((item) => item.id === event.target.value) ?? null)}>{renders.map((item) => <option key={item.id} value={item.id}>{new Date(item.created_at).toLocaleString()} · {item.status}</option>)}</select></label>{selected?.status === "succeeded" && <><BeforeAfterSlider originalUrl={getProjectImageUrl(projectId, image.id)} renderUrl={getRenderFileUrl(projectId, image.id, selected.id)} /><div className="before-after"><figure><figcaption>Original</figcaption><img src={getProjectImageUrl(projectId, image.id)} alt="Original exterior" /></figure><figure><figcaption>Rendered preview</figcaption><img src={getRenderFileUrl(projectId, image.id, selected.id)} alt="Rendered exterior" /></figure></div><a className="small-button" href={getRenderFileUrl(projectId, image.id, selected.id)} download={`material-overlay-${image.display_name}.png`}>Save / Download material overlay</a><AiRefinementPanel projectId={projectId} image={image} render={selected} /></>}{selected && <button className="text-button" type="button" onClick={() => void remove()}>Delete saved render</button>}</>}</section>;
}

function AiRefinementPanel({ projectId, image, render }: { projectId: string; image: ImageAsset; render: Render }) {
  const [instructions, setInstructions] = useState("");
  const [prompt, setPrompt] = useState("");
  const [model, setModel] = useState("");
  const [result, setResult] = useState<AiRefinement | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const loadPrompt = async () => { try { const value = await previewAiRefinementPrompt(projectId, image.id, render.id, instructions); setPrompt(value.prompt); setModel(value.model); } catch (err) { setError(getApiErrorMessage(err)); } };
  useEffect(() => { setPrompt(""); setResult(null); setError(""); void loadPrompt(); void fetchAiRefinements(projectId, image.id).then((items) => { const existing = items.find((item) => item.source_render_id === render.id); if (existing) setResult(existing); }).catch((err) => setError(getApiErrorMessage(err))); }, [projectId, image.id, render.id]);
  const generate = async () => { setBusy(true); setError(""); try { const item = await requestAiRefinement(projectId, image.id, render.id, instructions); setResult(item); setPrompt(item.prompt); } catch (err) { setError(getApiErrorMessage(err)); } finally { setBusy(false); } };
  return <section className="ai-refinement-panel"><div className="section-heading"><div><p className="eyebrow">Optional AI refinement</p><h3>Refine the deterministic preview</h3></div><span className="muted">Review before generating</span></div><p className="muted">AI receives the original photo and this saved overlay. It may create a realistic visual preview; it does not change saved regions or materials.</p><label>Additional instructions<textarea rows={3} maxLength={2000} value={instructions} onChange={(event) => setInstructions(event.target.value)} onBlur={() => void loadPrompt()} placeholder="Example: keep the existing evening lighting." /></label><label>Generated prompt{model && <span className="optional">{model}</span>}<textarea rows={8} value={prompt} readOnly /></label>{error && <p className="error-banner">{error}</p>}<button className="primary-button" type="button" disabled={busy || !prompt} onClick={() => void generate()}>{busy ? "Generating AI preview…" : "Generate AI renovation preview"}</button>{result && <div className="ai-result"><p className="success-message">Generated preview saved as a separate version.</p><div className="before-after"><figure><figcaption>Deterministic render</figcaption><img src={getRenderFileUrl(projectId, image.id, render.id)} alt="Deterministic material preview" /></figure><figure><figcaption>AI refinement</figcaption><img src={getAiRefinementFileUrl(projectId, image.id, result.id)} alt="AI renovation refinement" /></figure></div><a className="small-button" href={getAiRefinementFileUrl(projectId, image.id, result.id)} download={`ai-renovation-${image.display_name}.png`}>Save / Download AI result</a></div>}</section>;
}

function BeforeAfterSlider({ originalUrl, renderUrl }: { originalUrl: string; renderUrl: string }) {
  const [split, setSplit] = useState(50);
  return <div className="before-after-slider" aria-label="Before and after comparison"><img src={originalUrl} alt="Original exterior" /><div className="before-after-slider-overlay" style={{ clipPath: `inset(0 ${100 - split}% 0 0)` }}><img src={renderUrl} alt="Renovated preview" /></div><input aria-label="Before and after split" type="range" min="0" max="100" value={split} onChange={(event) => setSplit(Number(event.target.value))} /><span className="before-after-slider-label original-label">Original</span><span className="before-after-slider-label render-label">Renovated Preview</span></div>;
}

function formatBytes(bytes: number): string {
  if (bytes < 1024) return `${bytes} B`;
  if (bytes < 1024 * 1024) return `${(bytes / 1024).toFixed(1)} KB`;
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

const regionTypes: RegionType[] = ["exterior_wall", "balcony_wall", "pillar", "parapet", "window", "door", "railing", "gate", "roof_edge", "decorative_panel", "other"];

function PolygonEditorLegacy({ project, images, selectedImage, onSelectImage, onClose }: { project: Project; images: ImageAsset[]; selectedImage: ImageAsset; onSelectImage: (image: ImageAsset) => void; onClose: () => void }) {
  const containerRef = useRef<HTMLDivElement>(null);
  const [viewSize, setViewSize] = useState({ width: 760, height: 480 });
  const [viewport, setViewport] = useState<Viewport>({ scale: 1, offsetX: 0, offsetY: 0 });
  const [loadedImage, setLoadedImage] = useState<HTMLImageElement | null>(null);
  const [regions, setRegions] = useState<BuildingRegion[]>([]);
  const [drawing, setDrawing] = useState<Point[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [selectedVertex, setSelectedVertex] = useState<number | null>(null);
  const [addVertexMode, setAddVertexMode] = useState(false);
  const [name, setName] = useState("New region");
  const [regionType, setRegionType] = useState<RegionType>("exterior_wall");
  const [color, setColor] = useState("#4F8A7D");
  const [notes, setNotes] = useState("");
  const [saving, setSaving] = useState(false);
  const [unsaved, setUnsaved] = useState(false);
  const [error, setError] = useState("");
  const regionsRequestVersion = useRef(0);
  const selectedRegion = regions.find((region) => region.id === selectedId) ?? null;

  useEffect(() => {
    const element = containerRef.current;
    if (!element) return;
    const observer = new ResizeObserver(([entry]) => setViewSize({ width: Math.max(entry.contentRect.width, 320), height: Math.max(entry.contentRect.height, 320) }));
    observer.observe(element);
    return () => observer.disconnect();
  }, []);

  useEffect(() => {
    setLoadedImage(null);
    setError("");
    const image = new window.Image();
    image.crossOrigin = "anonymous";
    let active = true;
    image.onload = () => { if (active) setLoadedImage(image); };
    image.onerror = () => { if (active) setError("Unable to load this image."); };
    image.src = getProjectImageUrl(project.id, selectedImage.id);
    return () => { active = false; image.onload = null; image.onerror = null; image.src = ""; };
  }, [project.id, selectedImage.id]);

  useEffect(() => {
    const imageId = selectedImage.id;
    const requestVersion = ++regionsRequestVersion.current;
    let active = true;
    setRegions([]);
    setDrawing([]); setSelectedId(null); setSelectedVertex(null); setAddVertexMode(false); setUnsaved(false);
    void fetchRegions(project.id, imageId).then((items) => {
      if (active && requestVersion === regionsRequestVersion.current && imageId === selectedImage.id) setRegions(items);
    }).catch((loadError) => {
      if (active && requestVersion === regionsRequestVersion.current && imageId === selectedImage.id) setError(getApiErrorMessage(loadError));
    });
    return () => { active = false; };
  }, [project.id, selectedImage.id]);

  useEffect(() => {
    if (loadedImage) setViewport(fitToView(selectedImage.width, selectedImage.height, viewSize.width, viewSize.height));
  }, [loadedImage, selectedImage.width, selectedImage.height, viewSize.width, viewSize.height]);

  useEffect(() => {
    if (!selectedRegion) return;
    setAddVertexMode(false);
    setName(selectedRegion.name); setRegionType(selectedRegion.region_type); setColor(selectedRegion.color); setNotes(selectedRegion.notes ?? ""); setSelectedVertex(null);
  }, [selectedId, selectedRegion]);

  useEffect(() => {
    const element = containerRef.current;
    if (!element || !addVertexMode || !selectedRegion) return;
    const handleAddVertexClick = (event: MouseEvent) => {
      if (!(event.target instanceof HTMLCanvasElement)) return;
      event.stopPropagation();
      const rect = event.target.getBoundingClientRect();
      const point = canvasToOriginal({ x: event.clientX - rect.left, y: event.clientY - rect.top }, viewport);
      const bounds = { width: selectedImage.width, height: selectedImage.height };
      if (!isPointWithinImage(point, bounds)) { setError("Click inside the displayed image to place a vertex."); return; }
      const inserted = insertPolygonVertex(selectedRegion.points, point);
      if (!inserted) { setError("That location would create invalid polygon geometry; the region was not changed."); return; }
      updateSelectedPoints(inserted.points); setSelectedVertex(inserted.index); setAddVertexMode(false); setError("");
    };
    element.addEventListener("click", handleAddVertexClick, true);
    return () => element.removeEventListener("click", handleAddVertexClick, true);
  }, [addVertexMode, selectedRegion, selectedImage.width, selectedImage.height, viewport]);

  const canvasPoint = (event: { target: { getStage: () => { getPointerPosition: () => Point | null } | null } }): Point | null => {
    const stage = event.target.getStage();
    const pointer = stage?.getPointerPosition();
    return pointer ? canvasToOriginal(pointer, viewport) : null;
  };
  const handleStageClick = (event: { target: { getStage: () => unknown } }) => {
    const stage = event.target.getStage();
    if (event.target !== stage && (event.target as { getClassName?: () => string }).getClassName?.() === "Text") return;
    const point = canvasPoint(event as never);
    if (!point) return;
    const bounds = { width: selectedImage.width, height: selectedImage.height };
    if (!isPointWithinImage(point, bounds)) { setError("Click inside the displayed image to place a vertex."); return; }
    if (addVertexMode && selectedRegion) {
      const inserted = insertPolygonVertex(selectedRegion.points, point);
      if (!inserted) { setError("That location would create invalid polygon geometry; the region was not changed."); return; }
      updateSelectedPoints(inserted.points); setSelectedVertex(inserted.index); setAddVertexMode(false); setError(""); return;
    }
    if (drawing.length >= 3) {
      const first = originalToCanvas(drawing[0], viewport);
      const current = originalToCanvas(point, viewport);
      if (Math.hypot(first.x - current.x, first.y - current.y) < 16) return;
    }
    setDrawing((current) => [...current, point]);
    setSelectedId(null); setUnsaved(true);
  };
  const closeDrawing = () => { if (drawing.length >= 3) setUnsaved(true); };
  const updateSelectedPoints = (points: Point[]) => {
    if (!selectedId) return;
    const bounds = { width: selectedImage.width, height: selectedImage.height };
    const bounded = points.map((point) => clampPointToImage(point, bounds));
    if (!isValidPolygonGeometry(bounded)) { setError("That change would make the polygon invalid; the region was not changed."); return; }
    setRegions((current) => current.map((region) => region.id === selectedId ? { ...region, points: bounded } : region)); setUnsaved(true);
  };
  const save = async () => {
    const points = drawing.length >= 3 ? drawing : selectedRegion?.points;
    if (!points || !canSavePolygon(points)) { setError("Complete a polygon with at least three vertices first."); return; }
    setSaving(true); setError("");
    try {
      const input = { name: name.trim() || "Unnamed region", region_type: regionType, points, color, notes: notes.trim() || null };
      if (selectedRegion) {
        const updated = await updateRegion(project.id, selectedRegion.id, input);
        setRegions((current) => current.map((region) => region.id === updated.id ? updated : region));
      } else {
        const created = await createRegion(project.id, selectedImage.id, input);
        setRegions((current) => [...current, created]); setSelectedId(created.id);
      }
      setDrawing([]); setUnsaved(false);
    } catch (saveError) { setError(getApiErrorMessage(saveError)); }
    finally { setSaving(false); }
  };
  const removeSelected = async () => {
    if (!selectedRegion || !window.confirm(`Delete “${selectedRegion.name}”?`)) return;
    try { await deleteRegion(project.id, selectedRegion.id); setRegions((current) => current.filter((region) => region.id !== selectedRegion.id)); setSelectedId(null); setUnsaved(false); }
    catch (deleteError) { setError(getApiErrorMessage(deleteError)); }
  };
  const addVertex = () => { if (!selectedRegion) return; setAddVertexMode((current) => !current); setError(""); };
  const removeVertex = () => {
    if (!selectedRegion || selectedVertex === null || selectedRegion.points.length <= 3) return;
    const updated = selectedRegion.points.filter((_, index) => index !== selectedVertex);
    if (!isValidPolygonGeometry(updated)) { setError("That vertex cannot be removed because it would make the polygon invalid."); return; }
    updateSelectedPoints(updated); setSelectedVertex(null);
  };
  const handleWheel = (event: KonvaEventObject<WheelEvent>) => { event.evt.preventDefault(); const pointer = event.target.getStage()?.getPointerPosition(); if (pointer) setViewport((current) => zoomAt(current, event.evt.deltaY > 0 ? 0.9 : 1.1, pointer)); };
  const resetView = () => setViewport(fitToView(selectedImage.width, selectedImage.height, viewSize.width, viewSize.height));
  const displayedPoints = validPolygonPoints(drawing.length ? drawing : selectedRegion?.points ?? []);
  const imageReady = Boolean(loadedImage && loadedImage.naturalWidth > 0 && loadedImage.naturalHeight > 0 && selectedImage.width > 0 && selectedImage.height > 0);

  return <section className="editor-shell"><div className="editor-toolbar"><div><button className="back-button" type="button" onClick={onClose}>← Back to photos</button><p className="eyebrow">Building region editor</p><h2>{selectedImage.original_filename}</h2></div><div className="editor-toolbar-actions"><label className="image-select-label">Image<select value={selectedImage.id} onChange={(event) => { const next = images.find((image) => image.id === event.target.value); if (next) onSelectImage(next); }}>{images.map((image) => <option key={image.id} value={image.id}>{image.original_filename}</option>)}</select></label><button className="small-button" type="button" onClick={resetView}>Fit view</button><button className="small-button" type="button" onClick={() => setViewport((current) => zoomAt(current, 1.2, { x: viewSize.width / 2, y: viewSize.height / 2 }))}>＋</button><button className="small-button" type="button" onClick={() => setViewport((current) => zoomAt(current, 0.8, { x: viewSize.width / 2, y: viewSize.height / 2 }))}>−</button></div></div>{error && <ErrorBanner message={error} onRetry={async () => { setError(""); setRegions(await fetchRegions(project.id, selectedImage.id)); }} />}<div className="editor-layout"><div ref={containerRef} className="canvas-wrap"><Stage width={viewSize.width} height={viewSize.height} x={viewport.offsetX} y={viewport.offsetY} scaleX={viewport.scale} scaleY={viewport.scale} draggable={!drawing.length} onDragEnd={(event) => setViewport((current) => ({ ...current, offsetX: event.target.x(), offsetY: event.target.y() }))} onClick={handleStageClick} onDblClick={closeDrawing} onWheel={handleWheel}><Layer>{imageReady && <KonvaImage image={loadedImage!} width={selectedImage.width} height={selectedImage.height} />}{regions.filter((region) => hasMinimumPolygonPoints(region.points)).map((region) => <Line key={region.id} points={polygonLinePoints(region.points)} stroke={region.id === selectedId ? "#FFFFFF" : region.color} strokeWidth={(region.id === selectedId ? 5 : 3) / viewport.scale} hitStrokeWidth={Math.max(12 / viewport.scale, 8)} closed fill={`${region.color}55`} listening onClick={(event) => { event.cancelBubble = true; setSelectedId(region.id); setDrawing([]); }} />)}{displayedPoints.length >= 3 && <Line points={polygonLinePoints(displayedPoints)} stroke={color} strokeWidth={3 / viewport.scale} closed={!drawing.length} dash={drawing.length ? [8 / viewport.scale, 5 / viewport.scale] : undefined} />}{displayedPoints.map((point, index) => { const active = Boolean(selectedRegion && selectedId && selectedRegion.id === selectedId); return active || drawing.length ? <Circle key={`${index}-${point.x}-${point.y}`} x={point.x} y={point.y} radius={index === selectedVertex ? 8 / viewport.scale : 6 / viewport.scale} fill={index === selectedVertex ? "#FFFFFF" : color} stroke={color} strokeWidth={2 / viewport.scale} draggable={active} listening onMouseDown={(event) => { event.cancelBubble = true; }} onClick={(event) => { event.cancelBubble = true; setSelectedVertex(index); }} onDragEnd={(event) => { event.cancelBubble = true; const next = { x: event.target.x(), y: event.target.y() }; updateSelectedPoints(movePolygonVertex(selectedRegion?.points ?? [], index, next)); }} /> : null; })}<Text x={12 / viewport.scale} y={12 / viewport.scale} text={drawing.length ? "Click the first point or double-click to complete" : "Click to draw a new polygon"} fill="#FFFFFF" fontSize={13 / viewport.scale} shadowColor="#000000" shadowBlur={3} /></Layer></Stage></div><aside className="editor-sidebar"><div className="editor-status"><span className={`status-dot ${unsaved ? "unsaved" : "saved"}`} />{unsaved ? "Unsaved changes" : "All changes saved"}</div><p className="eyebrow">Regions · {regions.length}</p>{regions.length === 0 ? <p className="editor-muted">Draw a polygon on the image to create a building region.</p> : <div className="region-list">{regions.map((region) => <button className={`region-list-item ${region.id === selectedId ? "active" : ""}`} key={region.id} type="button" onClick={() => { setSelectedId(region.id); setDrawing([]); }}><span className="region-swatch" style={{ background: region.color }} /><span><strong>{region.name}</strong><small>{region.region_type.replaceAll("_", " ")}</small></span></button>)}</div>}<div className="editor-form"><label>Region name<input value={name} onChange={(event) => { setName(event.target.value); setUnsaved(true); }} maxLength={120} /></label><label>Type<select value={regionType} onChange={(event) => { setRegionType(event.target.value as RegionType); setUnsaved(true); }}>{regionTypes.map((type) => <option key={type} value={type}>{type.replaceAll("_", " ")}</option>)}</select></label><label>Color<input type="color" value={color} onChange={(event) => { setColor(event.target.value.toUpperCase()); setUnsaved(true); }} /></label><label>Notes<textarea value={notes} onChange={(event) => { setNotes(event.target.value); setUnsaved(true); }} rows={3} maxLength={2000} /></label>{selectedRegion && <div className="vertex-actions"><button className="small-button" type="button" onClick={addVertex}>Add vertex</button><button className="small-button danger-button" type="button" disabled={selectedVertex === null || selectedRegion.points.length <= 3} onClick={removeVertex}>Remove vertex</button></div>}<button className="primary-button editor-save" type="button" disabled={saving} onClick={() => void save()}>{saving ? "Saving…" : "Save region"}</button>{selectedRegion && <button className="delete-region-button" type="button" onClick={() => void removeSelected()}>Delete region</button>}</div></aside></div></section>;
}

const materialCategories = ["exterior_paint", "stone_cladding", "wall_tiles", "texture_finish", "railing", "decorative_panel", "other"] as const;
const materialUnits = ["litre", "square_foot", "running_foot", "piece", "kilogram", "other"] as const;

function RegionAssignmentDock({ projectId, imageId }: { projectId: string; imageId: string }) { const [regions, setRegions] = useState<BuildingRegion[]>([]); const [selectedRegionId, setSelectedRegionId] = useState(""); const [loading, setLoading] = useState(true); const [error, setError] = useState(""); const requestVersion = useRef(0); useEffect(() => { const version = ++requestVersion.current; let active = true; setLoading(true); setError(""); setRegions([]); setSelectedRegionId(""); fetchRegions(projectId, imageId).then((items) => { if (!active || version !== requestVersion.current) return; setRegions(items); setSelectedRegionId(items[0]?.id ?? ""); }).catch((loadError) => { if (active && version === requestVersion.current) setError(getApiErrorMessage(loadError)); }).finally(() => { if (active && version === requestVersion.current) setLoading(false); }); return () => { active = false; }; }, [projectId, imageId]); const selected = regions.find((region) => region.id === selectedRegionId) ?? null; return <section className="assignment-dock"><div className="section-heading"><div><p className="eyebrow">Material Assignments</p><h2>Assign finishes to saved regions</h2><p className="muted">Project image context: {imageId}</p></div>{regions.length > 0 && <select aria-label="Assignment region" value={selectedRegionId} onChange={(event) => setSelectedRegionId(event.target.value)}>{regions.map((region) => <option key={region.id} value={region.id}>{region.name} · {region.region_type.replaceAll("_", " ")}</option>)}</select>}</div>{error && <p className="validation-message">{error}</p>}{loading ? <LoadingState /> : regions.length === 0 ? <p className="editor-muted">No saved regions exist for this image yet. Save a polygon in the editor before assigning a material.</p> : selected ? <RegionMaterials key={selected.id} projectId={projectId} regionId={selected.id} /> : <p className="editor-muted">Select a saved region to manage its material.</p>}</section>; }
function MaterialsPage() {
  const [materials, setMaterials] = useState<Material[]>([]);
  const [search, setSearch] = useState("");
  const [category, setCategory] = useState("");
  const [activeFilter, setActiveFilter] = useState("true");
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState("");
  const [editing, setEditing] = useState<Material | null | undefined>(undefined);
  const load = async () => { setLoading(true); setError(""); try { setMaterials(await fetchMaterials({ search, category, active: activeFilter === "all" ? undefined : activeFilter === "true" })); } catch (loadError) { setError(getApiErrorMessage(loadError)); } finally { setLoading(false); } };
  useEffect(() => { void load(); }, [search, category, activeFilter]);
  const save = async (input: Partial<Material>) => { try { if (editing) await updateMaterial(editing.id, input); else await createMaterial(input); setEditing(undefined); await load(); } catch (saveError) { setError(getApiErrorMessage(saveError)); } };
  const toggle = async (material: Material) => { try { await updateMaterial(material.id, { active: !material.active }); await load(); } catch (toggleError) { setError(getApiErrorMessage(toggleError)); } };
  return <><section className="welcome-row"><div><p className="eyebrow">Catalogue</p><h1>Materials.</h1><p className="welcome-copy">Manage reusable finishes and reference rates for your renovation plans.</p></div><button className="primary-button" type="button" onClick={() => setEditing(null)}><Plus size={18} />New material</button></section>{error && <ErrorBanner message={error} onRetry={load} />}<section className="material-controls"><input placeholder="Search materials" value={search} onChange={(event) => setSearch(event.target.value)} /><select value={category} onChange={(event) => setCategory(event.target.value)}><option value="">All categories</option>{materialCategories.map((value) => <option key={value} value={value}>{value.replaceAll("_", " ")}</option>)}</select><select value={activeFilter} onChange={(event) => setActiveFilter(event.target.value)}><option value="true">Active materials</option><option value="false">Inactive materials</option><option value="all">All materials</option></select></section><section className="material-grid">{loading ? <LoadingState /> : materials.length === 0 ? <div className="panel material-empty"><Library size={22} /><span>No materials match these filters.</span></div> : materials.map((material) => <article className={`material-card ${material.active ? "" : "inactive"}`} key={material.id}><div className="material-card-header"><span className="material-swatch" style={{ background: material.color ?? "#D8E1DF" }} /><div><h3>{material.name}</h3><span>{material.category.replaceAll("_", " ")}</span></div>{material.is_demo && <em>Demo</em>}</div><p>{material.description ?? "No description"}</p><div className="material-rate">₹{Number(material.unit_rate).toLocaleString("en-IN")} <small>/ {material.unit.replaceAll("_", " ")}</small></div><div className="material-card-footer"><span>{material.active ? "Active" : "Inactive"} · {Number(material.wastage_percentage)}% wastage</span><div><button className="row-action" type="button" aria-label={`Edit ${material.name}`} onClick={() => setEditing(material)}><Pencil size={15} /></button><button className="small-button" type="button" onClick={() => void toggle(material)}>{material.active ? "Deactivate" : "Activate"}</button></div></div></article>)}</section>{editing !== undefined && <MaterialModal material={editing} onClose={() => setEditing(undefined)} onSave={save} />}</>;
}

const materialRenderTypes = ["paint", "stone", "tiles", "texture", "glass", "metal", "panel", "generic"] as const;

function MaterialModal({ material, onClose, onSave }: { material: Material | null; onClose: () => void; onSave: (input: Partial<Material>) => Promise<void> }) {
  const [name, setName] = useState(material?.name ?? "");
  const [category, setCategory] = useState(material?.category ?? "exterior_paint");
  const [unit, setUnit] = useState(material?.unit ?? "square_foot");
  const [renderType, setRenderType] = useState(material?.render_type ?? "generic");
  const [rate, setRate] = useState(String(material?.unit_rate ?? ""));
  const [coverage, setCoverage] = useState(String(material?.coverage_per_unit ?? ""));
  const [wastage, setWastage] = useState(String(material?.wastage_percentage ?? "5"));
  const [description, setDescription] = useState(material?.description ?? "");
  const [color, setColor] = useState(material?.color ?? "#4F8A7D");
  const [validation, setValidation] = useState("");
  const submit = async (event: FormEvent) => {
    event.preventDefault();
    if (!name.trim() || !rate || Number(rate) < 0 || Number(wastage) < 0 || Number(wastage) > 100) { setValidation("Enter a name, non-negative rate, and wastage from 0 to 100%."); return; }
    await onSave({ name: name.trim(), category, unit, render_type: renderType, unit_rate: rate, coverage_per_unit: coverage || null, wastage_percentage: wastage, description: description.trim() || null, color });
  };
  return <div className="modal-backdrop" role="presentation"><section className="modal-card" role="dialog" aria-modal="true"><div className="modal-header"><div><p className="eyebrow">{material ? "Edit material" : "New material"}</p><h2>{material ? "Update catalogue item" : "Add catalogue item"}</h2></div><button className="close-button" type="button" onClick={onClose}><X size={19} /></button></div><form onSubmit={(event) => void submit(event)}><label>Name<input value={name} onChange={(event) => setName(event.target.value)} maxLength={120} autoFocus /></label><label>Category<select value={category} onChange={(event) => setCategory(event.target.value)}>{materialCategories.map((value) => <option key={value} value={value}>{value.replaceAll("_", " ")}</option>)}</select></label><label>Render type / finish<select value={renderType} onChange={(event) => setRenderType(event.target.value)}>{materialRenderTypes.map((value) => <option key={value} value={value}>{value}</option>)}</select></label><label>Unit<select value={unit} onChange={(event) => setUnit(event.target.value)}>{materialUnits.map((value) => <option key={value} value={value}>{value.replaceAll("_", " ")}</option>)}</select></label><div className="two-fields"><label>Rate (INR)<input type="number" min="0" step="0.01" value={rate} onChange={(event) => setRate(event.target.value)} /></label><label>Wastage %<input type="number" min="0" max="100" step="0.01" value={wastage} onChange={(event) => setWastage(event.target.value)} /></label></div><label>Coverage per unit<span className="optional">Optional</span><input type="number" min="0" step="0.0001" value={coverage} onChange={(event) => setCoverage(event.target.value)} /></label><label>Description<textarea value={description} onChange={(event) => setDescription(event.target.value)} rows={2} maxLength={2000} /></label><label>Colour<input type="color" value={color} onChange={(event) => setColor(event.target.value)} /></label>{validation && <p className="validation-message">{validation}</p>}<div className="modal-actions"><button className="cancel-button" type="button" onClick={onClose}>Cancel</button><button className="primary-button" type="submit"><Check size={16} />Save material</button></div></form></section></div>;
}

function MaterialModalLegacy({ material, onClose, onSave }: { material: Material | null; onClose: () => void; onSave: (input: Partial<Material>) => Promise<void> }) {
  const [name, setName] = useState(material?.name ?? ""); const [category, setCategory] = useState(material?.category ?? "exterior_paint"); const [unit, setUnit] = useState(material?.unit ?? "square_foot"); const [rate, setRate] = useState(String(material?.unit_rate ?? "")); const [coverage, setCoverage] = useState(String(material?.coverage_per_unit ?? "")); const [wastage, setWastage] = useState(String(material?.wastage_percentage ?? "5")); const [description, setDescription] = useState(material?.description ?? ""); const [color, setColor] = useState(material?.color ?? "#4F8A7D"); const [validation, setValidation] = useState("");
  const submit = async (event: FormEvent) => { event.preventDefault(); if (!name.trim() || !rate || Number(rate) < 0 || Number(wastage) < 0 || Number(wastage) > 100) { setValidation("Enter a name, non-negative rate, and wastage from 0 to 100%."); return; } await onSave({ name: name.trim(), category, unit, unit_rate: rate, coverage_per_unit: coverage || null, wastage_percentage: wastage, description: description.trim() || null, color }); };
  return <div className="modal-backdrop" role="presentation"><section className="modal-card" role="dialog" aria-modal="true"><div className="modal-header"><div><p className="eyebrow">{material ? "Edit material" : "New material"}</p><h2>{material ? "Update catalogue item" : "Add catalogue item"}</h2></div><button className="close-button" type="button" onClick={onClose}><X size={19} /></button></div><form onSubmit={(event) => void submit(event)}><label>Name<input value={name} onChange={(event) => setName(event.target.value)} maxLength={120} autoFocus /></label><label>Category<select value={category} onChange={(event) => setCategory(event.target.value)}>{materialCategories.map((value) => <option key={value} value={value}>{value.replaceAll("_", " ")}</option>)}</select></label><label>Unit<select value={unit} onChange={(event) => setUnit(event.target.value)}>{materialUnits.map((value) => <option key={value} value={value}>{value.replaceAll("_", " ")}</option>)}</select></label><div className="two-fields"><label>Rate (INR)<input type="number" min="0" step="0.01" value={rate} onChange={(event) => setRate(event.target.value)} /></label><label>Wastage %<input type="number" min="0" max="100" step="0.01" value={wastage} onChange={(event) => setWastage(event.target.value)} /></label></div><label>Coverage per unit<span className="optional">Optional</span><input type="number" min="0" step="0.0001" value={coverage} onChange={(event) => setCoverage(event.target.value)} /></label><label>Description<textarea value={description} onChange={(event) => setDescription(event.target.value)} rows={2} maxLength={2000} /></label><label>Colour<input type="color" value={color} onChange={(event) => setColor(event.target.value)} /></label>{validation && <p className="validation-message">{validation}</p>}<div className="modal-actions"><button className="cancel-button" type="button" onClick={onClose}>Cancel</button><button className="primary-button" type="submit"><Check size={16} />Save material</button></div></form></section></div>;
}

function RegionMaterials({ projectId, regionId }: { projectId: string; regionId: string }) {
  const [assignments, setAssignments] = useState<RegionMaterialAssignment[]>([]); const [materials, setMaterials] = useState<Material[]>([]); const [selected, setSelected] = useState(""); const [notes, setNotes] = useState(""); const [error, setError] = useState("");
  const load = async () => { try { const [assigned, catalogue] = await Promise.all([fetchAssignments(projectId, regionId), fetchMaterials({ active: true })]); setAssignments(assigned); setMaterials(catalogue); } catch (loadError) { setError(getApiErrorMessage(loadError)); } };
  useEffect(() => { void load(); }, [projectId, regionId]);
  const activeAssignments = assignments.filter((assignment) => assignment.material.active);
  const saveMaterial = async () => { if (!selected) return; try { if (activeAssignments.length > 0) { if (!window.confirm("Replace the current active material for this region?")) return; await replaceAssignment(projectId, regionId, selected, notes); } else { await createAssignment(projectId, regionId, selected, notes); } setSelected(""); setNotes(""); await load(); } catch (saveError) { setError(getApiErrorMessage(saveError)); } };
  const editNote = async (assignment: RegionMaterialAssignment) => { const next = window.prompt("Application notes", assignment.notes ?? ""); if (next === null) return; try { await updateAssignment(projectId, regionId, assignment.id, next); await load(); } catch (editError) { setError(getApiErrorMessage(editError)); } };
  const remove = async (assignment: RegionMaterialAssignment) => { if (!window.confirm(`Remove ${assignment.material.name}?`)) return; try { await deleteAssignment(projectId, regionId, assignment.id); await load(); } catch (removeError) { setError(getApiErrorMessage(removeError)); } };
  return <div className="assignment-panel"><p className="eyebrow">Assigned material</p>{activeAssignments.length > 1 && <p className="validation-message">Legacy conflict: multiple active materials are assigned. Replace the assignment to resolve this region before rendering.</p>}{activeAssignments.length === 0 && <p className="editor-muted">No active material assigned. Choose a finish to enable rendering.</p>}{activeAssignments.map((assignment) => <div className="assignment-row" key={assignment.id}><span className="material-swatch" style={{ background: assignment.material.color ?? "#D8E1DF" }} /><span><strong>{assignment.material.name}</strong><small>{assignment.material.category.replaceAll("_", " ")} · {assignment.notes || "No application notes"}</small></span><button className="row-action" type="button" onClick={() => void editNote(assignment)}>Edit notes</button><button className="row-action danger" type="button" onClick={() => void remove(assignment)}>Remove</button></div>)}<div className="assignment-add"><select value={selected} onChange={(event) => setSelected(event.target.value)}><option value="">{activeAssignments.length ? "Replace active material…" : "Choose a material…"}</option>{materials.filter((material) => !activeAssignments.some((assignment) => assignment.material_id === material.id)).map((material) => <option key={material.id} value={material.id}>{material.name}</option>)}</select><input placeholder="Application notes (not rendering instructions)" value={notes} onChange={(event) => setNotes(event.target.value)} /><button className="small-button" type="button" disabled={!selected} onClick={() => void saveMaterial()}>{activeAssignments.length ? "Replace material" : "Assign material"}</button></div></div>;
}

export default App;

