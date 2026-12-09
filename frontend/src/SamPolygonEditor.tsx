import { useEffect, useRef, useState, type MouseEvent as ReactMouseEvent } from "react";
import { Circle, Image as KonvaImage, Layer, Line, Stage, Text } from "react-konva";
import type { KonvaEventObject } from "konva/lib/Node";

import {
  acceptSamCandidate,
  type BuildingRegion,
  type ImageAsset,
  type Project,
  type RegionType,
  type SamCandidate,
  deleteRegion,
  fetchRegions,
  fetchSamStatus,
  getApiErrorMessage,
  getProjectImageUrl,
  requestSamBox,
  requestSamText,
  createRegion,
  updateRegion,
} from "./api";
import { canvasToOriginal, fitToView, originalToCanvas, validPolygonPoints, type Point, type Viewport, zoomAt } from "./coordinateTransform";
import { clampPointToImage, isPointWithinImage, isValidPolygonGeometry, insertPolygonVertex, movePolygonVertex, polygonLinePoints, canSavePolygon, removePolygonVertex } from "./polygonEditorState";
import { grayscaleRgbaToColoredAlpha } from "./maskOverlay";

type Suggestion = SamCandidate & { id: string };
type EditorMode = "draw" | "select" | "add-vertex";
const regionTypes: RegionType[] = ["exterior_wall", "balcony_wall", "pillar", "parapet", "window", "door", "railing", "gate", "roof_edge", "decorative_panel", "other"];
const presets = ["building facade", "exterior wall", "house window", "front door", "house balcony", "building column", "parapet wall", "gate", "roof edge", "railing"];

function Overlay({ items, selectedId, viewport, width, height }: { items: Suggestion[]; selectedId: string | null; viewport: Viewport; width: number; height: number }) {
  const selected = items.find((item) => item.id === selectedId) ?? null;
  const [maskUrl, setMaskUrl] = useState<string | null>(null);
  useEffect(() => {
    let active = true;
    setMaskUrl(null);
    if (!selected) return () => { active = false; };
    const source = new window.Image();
    source.onload = () => {
      if (!active) return;
      const canvas = document.createElement("canvas");
      canvas.width = source.naturalWidth;
      canvas.height = source.naturalHeight;
      const context = canvas.getContext("2d");
      if (!context) return;
      context.drawImage(source, 0, 0);
      const pixels = context.getImageData(0, 0, canvas.width, canvas.height);
      pixels.data.set(grayscaleRgbaToColoredAlpha(pixels.data));
      context.putImageData(pixels, 0, 0);
      setMaskUrl(canvas.toDataURL("image/png"));
    };
    source.src = `data:image/png;base64,${selected.png_base64}`;
    return () => { active = false; source.onload = null; };
  }, [selected]);
  return <div className="ai-suggestion-overlay" style={{ width, height, transform: `translate(${viewport.offsetX}px, ${viewport.offsetY}px) scale(${viewport.scale})` }} aria-hidden="true">{selected && maskUrl && <img className="ai-suggestion-mask" src={maskUrl} alt="" />}</div>;
}

export default function SamPolygonEditor({ project, images, selectedImage, onSelectImage, onClose }: { project: Project; images: ImageAsset[]; selectedImage: ImageAsset; onSelectImage: (image: ImageAsset) => void; onClose: () => void }) {
  const canvasRef = useRef<HTMLDivElement>(null);
  const requestVersion = useRef(0);
  const [viewSize, setViewSize] = useState({ width: 760, height: 480 });
  const [viewport, setViewport] = useState<Viewport>({ scale: 1, offsetX: 0, offsetY: 0 });
  const [loadedImage, setLoadedImage] = useState<HTMLImageElement | null>(null);
  const [regions, setRegions] = useState<BuildingRegion[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [drawing, setDrawing] = useState<Point[]>([]);
  const [selectedVertex, setSelectedVertex] = useState<number | null>(null);
  const [name, setName] = useState("New region");
  const [regionType, setRegionType] = useState<RegionType>("exterior_wall");
  const [colour, setColour] = useState("#4F8A7D");
  const [notes, setNotes] = useState("");
  const [error, setError] = useState("");
  const [saving, setSaving] = useState(false);
  const [items, setItems] = useState<Suggestion[]>([]);
  const [selectedSuggestionId, setSelectedSuggestionId] = useState<string | null>(null);
  const [concept, setConcept] = useState(presets[0]);
  const [samReady, setSamReady] = useState<boolean | null>(null);
  const [aiBusy, setAiBusy] = useState(false);
  const [aiError, setAiError] = useState("");
  const [boxMode, setBoxMode] = useState(false);
  const [boxDraft, setBoxDraft] = useState<{ start: Point; current: Point } | null>(null);
  const [mode, setMode] = useState<EditorMode>("draw");
  const [cursorPoint, setCursorPoint] = useState<Point | null>(null);
  const [history, setHistory] = useState<Point[][]>([]);
  const [future, setFuture] = useState<Point[][]>([]);
  const selectedRegion = regions.find((region) => region.id === selectedId) ?? null;
  const selectedSuggestion = items.find((item) => item.id === selectedSuggestionId) ?? null;
  const bounds = { width: selectedImage.width, height: selectedImage.height };

  useEffect(() => { const node = canvasRef.current; if (!node) return; const observer = new ResizeObserver(([entry]) => setViewSize({ width: Math.max(320, entry.contentRect.width), height: Math.max(320, entry.contentRect.height) })); observer.observe(node); return () => observer.disconnect(); }, []);
  useEffect(() => { let active = true; void fetchSamStatus().then((status) => active && setSamReady(status.available && status.ready)).catch(() => active && setSamReady(false)); return () => { active = false; }; }, []);
  useEffect(() => { let active = true; setLoadedImage(null); const image = new window.Image(); image.onload = () => active && setLoadedImage(image); image.onerror = () => active && setError("Unable to load this image."); image.src = getProjectImageUrl(project.id, selectedImage.id); return () => { active = false; image.onload = null; image.onerror = null; }; }, [project.id, selectedImage.id]);
  useEffect(() => { const version = ++requestVersion.current; setRegions([]); setDrawing([]); setSelectedId(null); setSelectedVertex(null); setItems([]); setSelectedSuggestionId(null); setBoxMode(false); setBoxDraft(null); setMode("draw"); setHistory([]); setFuture([]); void fetchRegions(project.id, selectedImage.id).then((next) => { if (version === requestVersion.current) setRegions(next); }).catch((loadError) => { if (version === requestVersion.current) setError(getApiErrorMessage(loadError)); }); }, [project.id, selectedImage.id]);
  useEffect(() => { const handleKeyDown = (event: KeyboardEvent) => { const target = event.target as HTMLElement; if (["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName)) return; if (event.key === "Escape") { setDrawing([]); setCursorPoint(null); setBoxDraft(null); setBoxMode(false); setMode("select"); setSelectedVertex(null); return; } if (event.key === "Enter" && drawing.length >= 3) { event.preventDefault(); setMode("select"); setCursorPoint(null); return; } if ((event.key === "Delete" || event.key === "Backspace") && selectedId && selectedVertex !== null) { event.preventDefault(); removeVertex(); } }; window.addEventListener("keydown", handleKeyDown); return () => window.removeEventListener("keydown", handleKeyDown); }, [drawing.length, selectedId, selectedVertex]);
  useEffect(() => { if (loadedImage) setViewport(fitToView(selectedImage.width, selectedImage.height, viewSize.width, viewSize.height)); }, [loadedImage, selectedImage.width, selectedImage.height, viewSize.width, viewSize.height]);
  useEffect(() => { if (selectedRegion) { setName(selectedRegion.name); setRegionType(selectedRegion.region_type); setColour(selectedRegion.color); setNotes(selectedRegion.notes ?? ""); setSelectedVertex(null); setMode("select"); } }, [selectedId, selectedRegion]);

  const pointFromClient = (event: { clientX: number; clientY: number }) => { const node = canvasRef.current; if (!node) return null; const rect = node.getBoundingClientRect(); return canvasToOriginal({ x: event.clientX - rect.left, y: event.clientY - rect.top }, viewport); };
  const updatePoints = (points: Point[]) => { if (!selectedId) return; const bounded = points.map((point) => clampPointToImage(point, bounds)); if (!isValidPolygonGeometry(bounded)) { setError("That edit would create invalid polygon geometry."); return; } setHistory((current) => [...current, selectedRegion?.points ?? []]); setFuture([]); setRegions((current) => current.map((region) => region.id === selectedId ? { ...region, points: bounded, provenance: "manual_edit" } : region)); };
  const handleStageClick = (event: { target: { getStage: () => { getPointerPosition: () => Point | null } | null; getClassName?: () => string } }) => { if (event.target.getClassName?.() === "Text") return; const pointer = event.target.getStage()?.getPointerPosition(); if (!pointer) return; const point = canvasToOriginal(pointer, viewport); if (!isPointWithinImage(point, bounds)) { setError("Click inside the image content."); return; } if (mode === "add-vertex" && selectedRegion) { const inserted = insertPolygonVertex(selectedRegion.points, point); if (!inserted) { setError("Click closer to a valid polygon edge."); return; } updatePoints(inserted.points); setSelectedVertex(inserted.index); setMode("select"); return; } if (mode !== "draw") return; if (drawing.length >= 3 && Math.hypot(originalToCanvas(drawing[0], viewport).x - pointer.x, originalToCanvas(drawing[0], viewport).y - pointer.y) < 18) { setMode("select"); setCursorPoint(null); return; } setDrawing((current) => [...current, point]); setSelectedId(null); };
  const removeVertex = () => { if (!selectedRegion || selectedVertex === null) return; const next = removePolygonVertex(selectedRegion.points, selectedVertex); if (!next) { setError("That removal would make the polygon invalid or leave fewer than three vertices."); return; } updatePoints(next); setSelectedVertex(null); };
  const finishDrawing = () => { if (!canSavePolygon(drawing)) { setError("Finish requires at least three distinct valid vertices."); return; } setMode("select"); setCursorPoint(null); setError(""); };
  const undo = () => { if (!selectedRegion || history.length === 0) return; const previous = history[history.length - 1]; setHistory((current) => current.slice(0, -1)); setFuture((current) => [selectedRegion.points, ...current]); setRegions((current) => current.map((region) => region.id === selectedRegion.id ? { ...region, points: previous } : region)); };
  const redo = () => { if (!selectedRegion || future.length === 0) return; const next = future[0]; setFuture((current) => current.slice(1)); setHistory((current) => [...current, selectedRegion.points]); setRegions((current) => current.map((region) => region.id === selectedRegion.id ? { ...region, points: next } : region)); };
  const run = async (request: () => Promise<{ masks: SamCandidate[] }>) => { const imageId = selectedImage.id; const version = ++requestVersion.current; setAiBusy(true); setAiError(""); try { const result = await request(); if (version !== requestVersion.current || imageId !== selectedImage.id) return; const next = result.masks.map((item, index) => ({ ...item, id: `${imageId}-${Date.now()}-${index}` })); setItems(next); setSelectedSuggestionId(next[0]?.id ?? null); if (!next.length) setAiError("SAM returned no candidates for this prompt."); } catch (requestError) { if (version === requestVersion.current) setAiError(getApiErrorMessage(requestError)); } finally { if (version === requestVersion.current) setAiBusy(false); } };
  const startBox = (event: ReactMouseEvent<HTMLDivElement>) => { if (!boxMode || event.button !== 0) return; const point = pointFromClient(event); if (point) setBoxDraft({ start: point, current: point }); };
  const moveBox = (event: ReactMouseEvent<HTMLDivElement>) => { if (!boxDraft) return; const point = pointFromClient(event); if (point) setBoxDraft((current) => current ? { ...current, current: point } : null); };
  const finishBox = () => { if (!boxDraft) return; const x1 = Math.max(0, Math.min(bounds.width, Math.min(boxDraft.start.x, boxDraft.current.x))); const y1 = Math.max(0, Math.min(bounds.height, Math.min(boxDraft.start.y, boxDraft.current.y))); const x2 = Math.max(0, Math.min(bounds.width, Math.max(boxDraft.start.x, boxDraft.current.x))); const y2 = Math.max(0, Math.min(bounds.height, Math.max(boxDraft.start.y, boxDraft.current.y))); setBoxDraft(null); setBoxMode(false); if (x2 - x1 < 2 || y2 - y1 < 2) { setAiError("Draw a larger box inside the image."); return; } void run(() => requestSamBox(project.id, selectedImage.id, [x1, y1, x2, y2])); };
  const accept = async () => { if (!selectedSuggestion) return; setAiBusy(true); try { const region = await acceptSamCandidate(project.id, selectedImage.id, selectedSuggestion, name.trim() || `${String(selectedSuggestion.prompt_value)} suggestion`, regionType, colour); setRegions((current) => [...current, region]); setSelectedId(region.id); setItems((current) => current.filter((item) => item.id !== selectedSuggestion.id)); setSelectedSuggestionId(null); } catch (acceptError) { setAiError(getApiErrorMessage(acceptError)); } finally { setAiBusy(false); } };
  const save = async () => { const points = drawing.length >= 3 ? drawing : selectedRegion?.points; if (!points || !canSavePolygon(points)) { setError("Complete a valid polygon first."); return; } setSaving(true); try { const input = { name: name.trim() || "Unnamed region", region_type: regionType, points, color: colour, notes: notes.trim() || null }; const region = selectedRegion ? await updateRegion(project.id, selectedRegion.id, input) : await createRegion(project.id, selectedImage.id, input); setRegions((current) => selectedRegion ? current.map((item) => item.id === region.id ? region : item) : [...current, region]); setSelectedId(region.id); setDrawing([]); } catch (saveError) { setError(getApiErrorMessage(saveError)); } finally { setSaving(false); } };
  const displayed = validPolygonPoints(drawing.length ? drawing : selectedRegion?.points ?? []);
  const imageReady = Boolean(loadedImage?.naturalWidth && loadedImage?.naturalHeight);

  return <section className="editor-shell"><div className="editor-toolbar"><div><button className="back-button" type="button" onClick={onClose}>← Back to photos</button><p className="eyebrow">Building region editor</p><h2>{selectedImage.original_filename}</h2></div><div className="editor-toolbar-actions"><label className="image-select-label">Image<select value={selectedImage.id} onChange={(event) => { const next = images.find((image) => image.id === event.target.value); if (next) onSelectImage(next); }}>{images.map((image) => <option key={image.id} value={image.id}>{image.original_filename}</option>)}</select></label><button className="small-button" type="button" onClick={() => setViewport(fitToView(bounds.width, bounds.height, viewSize.width, viewSize.height))}>Fit view</button><button className="small-button" type="button" onClick={() => setViewport((current) => zoomAt(current, 1.2, { x: viewSize.width / 2, y: viewSize.height / 2 }))}>＋</button><button className="small-button" type="button" onClick={() => setViewport((current) => zoomAt(current, 0.8, { x: viewSize.width / 2, y: viewSize.height / 2 }))}>−</button></div></div>{error && <p className="validation-message">{error}</p>}<div className="editor-layout"><div ref={canvasRef} className={`canvas-wrap ${boxMode ? "box-mode" : ""}`} onMouseDown={startBox} onMouseMove={moveBox} onMouseUp={finishBox}><Stage width={viewSize.width} height={viewSize.height} x={viewport.offsetX} y={viewport.offsetY} scaleX={viewport.scale} scaleY={viewport.scale} draggable={!drawing.length && !boxMode} onDragEnd={(event) => setViewport((current) => ({ ...current, offsetX: event.target.x(), offsetY: event.target.y() }))} onClick={handleStageClick} onWheel={(event: KonvaEventObject<WheelEvent>) => { event.evt.preventDefault(); const pointer = event.target.getStage()?.getPointerPosition(); if (pointer) setViewport((current) => zoomAt(current, event.evt.deltaY > 0 ? 0.9 : 1.1, pointer)); }}><Layer>{imageReady && <KonvaImage image={loadedImage!} width={bounds.width} height={bounds.height} />}{regions.map((region) => <Line key={region.id} points={polygonLinePoints(region.points)} stroke={region.id === selectedId ? "#FFFFFF" : region.color} strokeWidth={3 / viewport.scale} closed fill={`${region.color}55`} hitStrokeWidth={12 / viewport.scale} onClick={(event) => { event.cancelBubble = true; setSelectedId(region.id); setDrawing([]); }} />)}{displayed.length >= 3 && <Line points={polygonLinePoints(displayed)} stroke={colour} strokeWidth={3 / viewport.scale} closed={!drawing.length} dash={drawing.length ? [8 / viewport.scale, 5 / viewport.scale] : undefined} />}{displayed.map((point, index) => <Circle key={`${index}-${point.x}-${point.y}`} x={point.x} y={point.y} radius={6 / viewport.scale} fill={index === selectedVertex ? "#FFFFFF" : colour} stroke={colour} strokeWidth={2 / viewport.scale} draggable={Boolean(selectedRegion && selectedId === selectedRegion.id)} onClick={(event) => { event.cancelBubble = true; setSelectedVertex(index); }} onDragEnd={(event) => { event.cancelBubble = true; updatePoints(movePolygonVertex(selectedRegion?.points ?? [], index, clampPointToImage({ x: event.target.x(), y: event.target.y() }, bounds))); }} />)}<Text x={12 / viewport.scale} y={12 / viewport.scale} text={boxMode ? "Drag a box around a component" : drawing.length ? "Click the first point to close" : "Click to draw a new polygon"} fill="#FFFFFF" fontSize={13 / viewport.scale} /></Layer></Stage><Overlay items={items} selectedId={selectedSuggestionId} viewport={viewport} width={bounds.width} height={bounds.height} />{boxDraft && <div className="ai-box-draft" style={{ left: Math.min(originalToCanvas(boxDraft.start, viewport).x, originalToCanvas(boxDraft.current, viewport).x), top: Math.min(originalToCanvas(boxDraft.start, viewport).y, originalToCanvas(boxDraft.current, viewport).y), width: Math.abs(originalToCanvas(boxDraft.current, viewport).x - originalToCanvas(boxDraft.start, viewport).x), height: Math.abs(originalToCanvas(boxDraft.current, viewport).y - originalToCanvas(boxDraft.start, viewport).y) }} />}</div><aside className="editor-sidebar"><div className="ai-panel"><div className="section-heading"><div><p className="eyebrow">AI assistance</p><h3>Suggest regions</h3></div><span>{samReady ? "SAM ready" : samReady === false ? "SAM offline" : "Checking…"}</span></div><select aria-label="AI text concept" value={concept} onChange={(event) => setConcept(event.target.value)}>{presets.map((preset) => <option key={preset} value={preset}>{preset}</option>)}</select><button className="small-button" type="button" disabled={!samReady || aiBusy} onClick={() => void run(() => requestSamText(project.id, selectedImage.id, concept))}>AI Suggest Regions</button><button className="small-button" type="button" disabled={!samReady || aiBusy} onClick={() => { setBoxMode((current) => !current); setBoxDraft(null); }}>{boxMode ? "Cancel box" : "Box-guided AI"}</button>{aiBusy && <p className="editor-muted">Running SAM 3.1…</p>}{aiError && <p className="validation-message">{aiError}</p>}{items.length > 0 && <><p className="eyebrow">Temporary suggestions · {items.length}</p><div className="suggestion-list">{items.map((item) => <button type="button" key={item.id} className={`suggestion-item ${item.id === selectedSuggestionId ? "active" : ""}`} onClick={() => setSelectedSuggestionId(item.id)}>{String(item.prompt_value)}<small>{item.confidence == null ? "No confidence" : `Confidence ${item.confidence.toFixed(2)}`}</small></button>)}</div>{selectedSuggestion && <div className="suggestion-review"><label>Region name<input value={name} onChange={(event) => setName(event.target.value)} /></label><label>Region type<select value={regionType} onChange={(event) => setRegionType(event.target.value as RegionType)}>{regionTypes.map((type) => <option key={type} value={type}>{type.replaceAll("_", " ")}</option>)}</select></label><label>Colour<input type="color" value={colour} onChange={(event) => setColour(event.target.value.toUpperCase())} /></label><button className="small-button" type="button" disabled={aiBusy} onClick={() => void accept()}>Accept</button><button className="small-button danger-button" type="button" onClick={() => { setItems((current) => current.filter((item) => item.id !== selectedSuggestion.id)); setSelectedSuggestionId(null); }}>Reject</button><button className="small-button" type="button" onClick={() => { setItems([]); setSelectedSuggestionId(null); }}>Clear suggestions</button></div>}</>}</div><p className="eyebrow">Regions · {regions.length}</p>{regions.map((region) => <button className={`region-list-item ${region.id === selectedId ? "active" : ""}`} key={region.id} type="button" onClick={() => setSelectedId(region.id)}>{region.name} · {region.region_type}</button>)}<div className="editor-form"><label>Region name<input value={name} onChange={(event) => setName(event.target.value)} /></label><label>Type<select value={regionType} onChange={(event) => setRegionType(event.target.value as RegionType)}>{regionTypes.map((type) => <option key={type} value={type}>{type.replaceAll("_", " ")}</option>)}</select></label><label>Colour<input type="color" value={colour} onChange={(event) => setColour(event.target.value.toUpperCase())} /></label><label>Notes<textarea value={notes} onChange={(event) => setNotes(event.target.value)} /></label><button className="primary-button" type="button" disabled={saving} onClick={() => void save()}>Save region</button>{selectedRegion && <button className="delete-region-button" type="button" onClick={() => void deleteRegion(project.id, selectedRegion.id).then(() => { setRegions((current) => current.filter((region) => region.id !== selectedRegion.id)); setSelectedId(null); })}>Delete region</button>}</div></aside></div></section>;
}

