import { useEffect, useRef, useState, type MouseEvent as ReactMouseEvent } from "react";
import { Circle, Image as KonvaImage, Layer, Line, Stage } from "react-konva";
import {
  acceptSamCandidate, createRegion, deleteRegion, fetchRegions, fetchSamStatus, getApiErrorMessage,
  getProjectImageUrl, requestSamBox, requestSamText, updateRegion,
  type BuildingRegion, type ImageAsset, type Project, type RegionType, type SamCandidate,
} from "./api";
import { canvasToOriginal, fitToView, originalToCanvas, type Point, type Viewport, zoomAt } from "./coordinateTransform";
import { canSavePolygon, clampPointToImage, insertPolygonVertex, isPointWithinImage, isValidPolygonGeometry, movePolygonVertex, polygonLinePoints, removePolygonVertex } from "./polygonEditorState";
import { grayscaleRgbaToColoredAlpha } from "./maskOverlay";
import AllAiSuggestions from "./AllAiSuggestions";

type Tool = "select" | "draw" | "add" | "remove" | "hand";
type Suggestion = SamCandidate & { id: string };
const tools: Array<{ id: Tool; label: string }> = [{ id: "select", label: "Select" }, { id: "draw", label: "Draw Polygon" }, { id: "add", label: "Add Vertex" }, { id: "remove", label: "Remove Vertex" }, { id: "hand", label: "Hand / Pan" }];
const regionTypes: RegionType[] = ["exterior_wall", "balcony_wall", "pillar", "parapet", "window", "door", "railing", "gate", "roof_edge", "decorative_panel", "other"];
// Keep the documented single-category SAM prompts. The first three have proven
// non-zero results in the project evaluation; the remaining categories stay
// available for text attempts and box-guided fallback/review.
const concepts = [
  "building facade", // Exterior Walls
  "exterior wall", // Exterior Walls
  "house window", // Windows
  "front door", // Doors
  "house balcony", // Balconies
  "building column", // Pillars / Columns
  "parapet wall", // Parapet Walls
  "gate", // Gates
  "roof edge", // Roof Edges
  "railing", // Railings
];
const conceptRegionTypes: Record<string, RegionType> = {
  "building facade": "exterior_wall",
  "exterior wall": "exterior_wall",
  "house window": "window",
  "front door": "door",
  "house balcony": "balcony_wall",
  "building column": "pillar",
  "parapet wall": "parapet",
  gate: "gate",
  "roof edge": "roof_edge",
  railing: "railing",
};
const samNameLabels: Record<RegionType, string> = {
  exterior_wall: "Wall",
  balcony_wall: "Balcony",
  pillar: "Pillar",
  parapet: "Parapet",
  window: "Window",
  door: "Door",
  railing: "Railing",
  gate: "Gate",
  roof_edge: "Roof Edge",
  decorative_panel: "Decorative Panel",
  other: "Component",
};

function regionTypeForConcept(concept: string): RegionType {
  return conceptRegionTypes[concept] ?? "other";
}

function nextSamName(regionType: RegionType, usedNames: Set<string>): string {
  const label = samNameLabels[regionType] ?? "Component";
  let index = 1;
  while (usedNames.has(`sam ${label} ${index}`.toLowerCase())) index += 1;
  const name = `SAM ${label} ${index}`;
  usedNames.add(name.toLowerCase());
  return name;
}

function SuggestionOverlay({ item, viewport, width, height }: { item: Suggestion | null; viewport: Viewport; width: number; height: number }) {
  const [src, setSrc] = useState<string | null>(null);
  useEffect(() => { let active = true; setSrc(null); if (!item) return () => { active = false; }; const image = new window.Image(); image.onload = () => { if (!active) return; const canvas = document.createElement("canvas"); canvas.width = image.naturalWidth; canvas.height = image.naturalHeight; const context = canvas.getContext("2d"); if (!context) return; context.drawImage(image, 0, 0); const pixels = context.getImageData(0, 0, canvas.width, canvas.height); pixels.data.set(grayscaleRgbaToColoredAlpha(pixels.data)); context.putImageData(pixels, 0, 0); setSrc(canvas.toDataURL("image/png")); }; image.src = `data:image/png;base64,${item.png_base64}`; return () => { active = false; image.onload = null; }; }, [item]);
  return <div className="ai-suggestion-overlay" style={{ width, height, transform: `translate(${viewport.offsetX}px, ${viewport.offsetY}px) scale(${viewport.scale})` }} aria-hidden="true">{src && <img className="ai-suggestion-mask" src={src} alt="" />}</div>;
}

export default function SamPolygonEditorRebuilt({ project, images, selectedImage, onSelectImage, onClose, onRegionChanged }: { project: Project; images: ImageAsset[]; selectedImage: ImageAsset; onSelectImage: (image: ImageAsset) => void; onClose: () => void; onRegionChanged?: () => void }) {
  const canvasRef = useRef<HTMLDivElement>(null);
  const version = useRef(0);
  const dragStart = useRef<{ point: Point; points: Point[] } | null>(null);
  const [viewSize, setViewSize] = useState({ width: 760, height: 480 });
  const [viewport, setViewport] = useState<Viewport>({ scale: 1, offsetX: 0, offsetY: 0 });
  const [image, setImage] = useState<HTMLImageElement | null>(null);
  const [regions, setRegions] = useState<BuildingRegion[]>([]);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [selectedVertex, setSelectedVertex] = useState<number | null>(null);
  const [drawing, setDrawing] = useState<Point[]>([]);
  const [cursor, setCursor] = useState<Point | null>(null);
  const [tool, setTool] = useState<Tool>("select");
  const [spacePan, setSpacePan] = useState(false);
  const [boxDraft, setBoxDraft] = useState<{ start: Point; current: Point } | null>(null);
  const [boxMode, setBoxMode] = useState(false);
  const [history, setHistory] = useState<BuildingRegion[][]>([]);
  const [future, setFuture] = useState<BuildingRegion[][]>([]);
  const [name, setName] = useState("New region");
  const [regionType, setRegionType] = useState<RegionType>("exterior_wall");
  const [colour, setColour] = useState("#4F8A7D");
  const [notes, setNotes] = useState("");
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState("");
  const [samReady, setSamReady] = useState<boolean | null>(null);
  const [concept, setConcept] = useState(concepts[0]);
  const [suggestions, setSuggestions] = useState<Suggestion[]>([]);
  const [hiddenSuggestionIds, setHiddenSuggestionIds] = useState<Set<string>>(new Set());
  const [suggestionId, setSuggestionId] = useState<string | null>(null);
  const [aiBusy, setAiBusy] = useState(false);
  const [aiError, setAiError] = useState("");
  const bounds = { width: selectedImage.width, height: selectedImage.height };
  const selectedRegion = regions.find((region) => region.id === selectedId) ?? null;
  const selectedSuggestion = suggestions.find((item) => item.id === suggestionId) ?? null;
  const activeTool = spacePan ? "hand" : tool;

  useEffect(() => { const node = canvasRef.current; if (!node) return; const observer = new ResizeObserver(([entry]) => setViewSize({ width: Math.max(320, entry.contentRect.width), height: Math.max(420, entry.contentRect.height) })); observer.observe(node); return () => observer.disconnect(); }, []);
  useEffect(() => { let active = true; setImage(null); const next = new window.Image(); next.onload = () => active && setImage(next); next.onerror = () => active && setError("Unable to load this image."); next.src = getProjectImageUrl(project.id, selectedImage.id); return () => { active = false; next.onload = null; next.onerror = null; }; }, [project.id, selectedImage.id]);
  useEffect(() => { const current = ++version.current; setRegions([]); setDrawing([]); setSelectedId(null); setSelectedVertex(null); setSuggestions([]); setHiddenSuggestionIds(new Set()); setSuggestionId(null); setTool("select"); setHistory([]); setFuture([]); void fetchRegions(project.id, selectedImage.id).then((next) => current === version.current && setRegions(next)).catch((loadError) => current === version.current && setError(getApiErrorMessage(loadError))); }, [project.id, selectedImage.id]);
  useEffect(() => { if (image) setViewport(fitToView(bounds.width, bounds.height, viewSize.width, viewSize.height)); }, [image, bounds.width, bounds.height, viewSize.width, viewSize.height]);
  useEffect(() => { let active = true; void fetchSamStatus().then((status) => active && setSamReady(status.available && status.ready)).catch(() => active && setSamReady(false)); return () => { active = false; }; }, []);
  useEffect(() => { const key = (event: KeyboardEvent) => { const target = event.target as HTMLElement; if (["INPUT", "TEXTAREA", "SELECT"].includes(target.tagName)) return; if (event.code === "Space") { event.preventDefault(); setSpacePan(true); } if (event.key === "Escape") { setDrawing([]); setCursor(null); setTool("select"); setSelectedVertex(null); } if (event.key === "Enter" && tool === "draw") finishDrawing(); if ((event.key === "Delete" || event.key === "Backspace") && selectedId) { event.preventDefault(); if (selectedVertex !== null) removeVertex(); else void removeRegion(); } if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "z") { event.preventDefault(); undo(); } if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === "y") { event.preventDefault(); redo(); } }; const up = (event: KeyboardEvent) => { if (event.code === "Space") { event.preventDefault(); setSpacePan(false); } }; window.addEventListener("keydown", key); window.addEventListener("keyup", up); return () => { window.removeEventListener("keydown", key); window.removeEventListener("keyup", up); }; });
  useEffect(() => { if (selectedRegion) { setName(selectedRegion.name); setRegionType(selectedRegion.region_type); setColour(selectedRegion.color); setNotes(selectedRegion.notes ?? ""); } }, [selectedRegion]);
  useEffect(() => { if (aiError) setError(aiError); }, [aiError]);

  const pointFromEvent = (event: { clientX: number; clientY: number }) => { const node = canvasRef.current; if (!node) return null; const rect = node.getBoundingClientRect(); return canvasToOriginal({ x: event.clientX - rect.left, y: event.clientY - rect.top }, viewport); };
  const pushHistory = () => { setHistory((current) => [...current, regions]); setFuture([]); };
  const updateRegionPoints = (id: string, points: Point[], record = true) => { const bounded = points.map((point) => clampPointToImage(point, bounds)); if (!isValidPolygonGeometry(bounded)) { setError("That edit would make the polygon invalid."); return false; } if (record) pushHistory(); setRegions((current) => current.map((region) => region.id === id ? { ...region, points: bounded, provenance: "manual_edit" } : region)); setError(""); return true; };
  const finishDrawing = async () => { if (!canSavePolygon(drawing)) { setError("Finish requires at least three distinct valid vertices."); return; } setSaving(true); setError(""); try { const created = await createRegion(project.id, selectedImage.id, { name: name.trim() || "Unnamed region", region_type: regionType, points: drawing, color: colour, notes: notes.trim() || null }); pushHistory(); setRegions((current) => [...current, created]); setSelectedId(created.id); setDrawing([]); setTool("select"); setSelectedVertex(null); onRegionChanged?.(); } catch (saveError) { setError(getApiErrorMessage(saveError)); } finally { setSaving(false); } };
  const removeVertexAt = (index: number) => { if (!selectedRegion) return; const next = removePolygonVertex(selectedRegion.points, index); if (!next) { setError("A polygon must retain at least three valid vertices."); return; } updateRegionPoints(selectedRegion.id, next); setSelectedVertex(null); };
  const removeVertex = () => { if (selectedVertex !== null) removeVertexAt(selectedVertex); };
  const removeRegion = async () => { if (!selectedRegion) return; if (!window.confirm(`Delete “${selectedRegion.name}”?`)) return; try { await deleteRegion(project.id, selectedRegion.id); pushHistory(); setRegions((current) => current.filter((region) => region.id !== selectedRegion.id)); setSelectedId(null); setSelectedVertex(null); onRegionChanged?.(); } catch (deleteError) { setError(getApiErrorMessage(deleteError)); } };
  const undo = () => { if (!history.length) return; setFuture((current) => [regions, ...current]); setRegions(history[history.length - 1]); setHistory((current) => current.slice(0, -1)); };
  const redo = () => { if (!future.length) return; setHistory((current) => [...current, regions]); setRegions(future[0]); setFuture((current) => current.slice(1)); };
  const onStageClick = (event: { target: { getStage: () => { getPointerPosition: () => Point | null } | null } }) => { if (activeTool === "hand") return; const pointer = event.target.getStage()?.getPointerPosition(); if (!pointer) return; const point = canvasToOriginal(pointer, viewport); if (!isPointWithinImage(point, bounds)) { setSelectedId(null); return; } if (activeTool === "draw") { if (drawing.length >= 3 && Math.hypot(originalToCanvas(drawing[0], viewport).x - pointer.x, originalToCanvas(drawing[0], viewport).y - pointer.y) < 18) { finishDrawing(); return; } setDrawing((current) => [...current, point]); return; } if (activeTool === "add" && selectedRegion) { const inserted = insertPolygonVertex(selectedRegion.points, point); if (!inserted) { setError("Click closer to a polygon edge."); return; } updateRegionPoints(selectedRegion.id, inserted.points); setSelectedVertex(inserted.index); setTool("select"); return; } if (activeTool === "remove") return; setSelectedId(null); setSelectedVertex(null); };
  const onRegionClick = (event: any, id: string) => { event.cancelBubble = true; if (activeTool === "select") { setSelectedId(id); setSelectedVertex(null); setDrawing([]); } };
  const startRegionDrag = (event: any, region: BuildingRegion) => { if (activeTool !== "select") return; event.cancelBubble = true; const pointer = event.target.getStage()?.getPointerPosition(); if (!pointer) return; dragStart.current = { point: canvasToOriginal(pointer, viewport), points: region.points }; setSelectedId(region.id); setSelectedVertex(null); pushHistory(); };
  const moveRegionDrag = (event: any, region: BuildingRegion) => { if (!dragStart.current || activeTool !== "select") return; const pointer = event.target.getStage()?.getPointerPosition(); if (!pointer) return; const now = canvasToOriginal(pointer, viewport); const delta = { x: now.x - dragStart.current.point.x, y: now.y - dragStart.current.point.y }; updateRegionPoints(region.id, dragStart.current.points.map((point) => ({ x: point.x + delta.x, y: point.y + delta.y })), false); };
  const save = async () => { if (!selectedRegion || !canSavePolygon(selectedRegion.points)) { setError("Select a valid persisted region before saving."); return; } setSaving(true); try { const saved = await updateRegion(project.id, selectedRegion.id, { name: name.trim() || "Unnamed region", region_type: regionType, points: selectedRegion.points, color: colour, notes: notes.trim() || null }); setRegions((current) => current.map((region) => region.id === saved.id ? saved : region)); onRegionChanged?.(); } catch (saveError) { setError(getApiErrorMessage(saveError)); } finally { setSaving(false); } };
  const runSam = async (request: () => Promise<{ masks: SamCandidate[] }>) => {
    const imageId = selectedImage.id; const current = version.current; setAiBusy(true); setAiError("");
    try {
      const result = await request(); if (current !== version.current || imageId !== selectedImage.id) return;
      const next = result.masks.map((item, index) => ({ ...item, id: `${imageId}-${Date.now()}-${index}` }));
      setSuggestions(next); setHiddenSuggestionIds(new Set()); setSuggestionId(next[0]?.id ?? null);
      if (!next.length) setAiError("SAM returned no candidates.");
    } catch (samError) { if (current === version.current) setAiError(getApiErrorMessage(samError)); }
    finally { if (current === version.current) setAiBusy(false); }
  };
  const runAllSam = async () => {
    if (!samReady || aiBusy) return;
    const imageId = selectedImage.id;
    const current = ++version.current;
    const usedNames = new Set(regions.map((region) => region.name.trim().toLowerCase()));
    const all: Suggestion[] = [];
    const saved: BuildingRegion[] = [];
    const failed: string[] = [];
    setAiBusy(true);
    setAiError("");
    setSuggestions([]);
    setHiddenSuggestionIds(new Set());
    setSuggestionId(null);
    try {
      for (const concept of concepts) {
        if (current !== version.current || imageId !== selectedImage.id) return;
        const category = regionTypeForConcept(concept);
        setRegionType(category);
        try {
          const result = await requestSamText(project.id, imageId, concept);
          if (current !== version.current || imageId !== selectedImage.id) return;
          const candidates = result.masks.map((item, index) => ({ ...item, id: `${imageId}-${Date.now()}-${concept}-${index}` }));
          all.push(...candidates);
          setSuggestions([...all]);
          for (const candidate of candidates) {
            if (current !== version.current || imageId !== selectedImage.id) return;
            try {
              const region = await acceptSamCandidate(project.id, imageId, candidate, nextSamName(category, usedNames), category, colour);
              saved.push(region);
              setRegions((existing) => [...existing, region]);
            } catch {
              failed.push(`${concept} acceptance`);
            }
          }
        } catch {
          failed.push(concept);
        }
      }
      if (current === version.current && imageId === selectedImage.id) {
        setSuggestionId(all[0]?.id ?? null);
        if (!all.length) setAiError("SAM returned no candidates for the selected categories.");
        else if (failed.length) setAiError(`Some categories or regions failed: ${failed.join(", ")}`);
        if (saved.length) onRegionChanged?.();
      }
    } finally {
      if (current === version.current) setAiBusy(false);
    }
  };
  const beginBox = (event: ReactMouseEvent<HTMLDivElement>) => { if (!boxMode) return; const point = pointFromEvent(event); if (point) setBoxDraft({ start: point, current: point }); };
  const moveBox = (event: ReactMouseEvent<HTMLDivElement>) => { if (!boxDraft) return; const point = pointFromEvent(event); if (point) setBoxDraft((current) => current ? { ...current, current: point } : null); };
  const finishBox = () => { if (!boxDraft) return; const x1 = Math.max(0, Math.min(bounds.width, Math.min(boxDraft.start.x, boxDraft.current.x))); const y1 = Math.max(0, Math.min(bounds.height, Math.min(boxDraft.start.y, boxDraft.current.y))); const x2 = Math.max(0, Math.min(bounds.width, Math.max(boxDraft.start.x, boxDraft.current.x))); const y2 = Math.max(0, Math.min(bounds.height, Math.max(boxDraft.start.y, boxDraft.current.y))); setBoxDraft(null); setBoxMode(false); if (x2 > x1 + 2 && y2 > y1 + 2) { ++version.current; void runSam(() => requestSamBox(project.id, selectedImage.id, [x1, y1, x2, y2])); } };

  return <section className="editor-shell"><div className="editor-toolbar"><div><button className="back-button" type="button" onClick={onClose}>← Back to photos</button><p className="eyebrow">Building region editor</p><h2>{selectedImage.original_filename}</h2></div><div className="editor-toolbar-actions"><label className="image-select-label">Image<select value={selectedImage.id} onChange={(event) => { const next = images.find((entry) => entry.id === event.target.value); if (next) onSelectImage(next); }}>{images.map((entry) => <option key={entry.id} value={entry.id}>{entry.original_filename}</option>)}</select></label><button className="small-button" type="button" onClick={() => setViewport(fitToView(bounds.width, bounds.height, viewSize.width, viewSize.height))}>Fit view</button></div></div>{error && <p className="validation-message">{error}</p>}<div className="editor-layout"><div ref={canvasRef} className={`canvas-wrap ${boxMode ? "box-mode" : ""}`} onMouseDown={beginBox} onMouseMove={(event) => { const point = pointFromEvent(event); if (point) setCursor(point); moveBox(event); }} onMouseUp={finishBox}><Stage width={viewSize.width} height={viewSize.height} x={viewport.offsetX} y={viewport.offsetY} scaleX={viewport.scale} scaleY={viewport.scale} draggable={activeTool === "hand" && !boxMode} onDragEnd={(event) => setViewport((current) => ({ ...current, offsetX: event.target.x(), offsetY: event.target.y() }))} onClick={onStageClick} onWheel={(event) => { event.evt.preventDefault(); const pointer = event.target.getStage()?.getPointerPosition(); if (pointer) setViewport((current) => zoomAt(current, event.evt.deltaY > 0 ? .9 : 1.1, pointer)); }}><Layer>{image && <KonvaImage image={image} width={bounds.width} height={bounds.height} />}{regions.map((region) => <Line key={region.id} points={polygonLinePoints(region.points)} closed stroke={region.id === selectedId ? "#FFFFFF" : region.color} strokeWidth={(region.id === selectedId ? 5 : 3) / viewport.scale} hitStrokeWidth={Math.max(18 / viewport.scale, 12)} fill={`${region.color}44`} draggable={activeTool === "select" && region.id === selectedId} onClick={(event) => onRegionClick(event, region.id)} onDragStart={(event) => startRegionDrag(event, region)} onDragMove={(event) => moveRegionDrag(event, region)} onDragEnd={() => { dragStart.current = null; }} />)}{drawing.length > 1 && <Line points={polygonLinePoints(drawing)} stroke={colour} strokeWidth={3 / viewport.scale} closed={false} />}{drawing.length > 0 && cursor && activeTool === "draw" && <Line points={polygonLinePoints([...drawing, cursor])} stroke={colour} strokeWidth={2 / viewport.scale} dash={[6 / viewport.scale, 5 / viewport.scale]} />}{drawing.length > 0 && activeTool === "draw" && <Circle x={drawing[0].x} y={drawing[0].y} radius={10 / viewport.scale} fill="#FFFFFF" stroke="#E2A23C" strokeWidth={3 / viewport.scale} />}{selectedRegion && selectedRegion.id === selectedId && selectedRegion.points.map((point, index) => <Circle key={`${selectedRegion.id}-${index}`} x={point.x} y={point.y} radius={Math.max(7 / viewport.scale, 4)} hitStrokeWidth={16 / viewport.scale} fill={index === selectedVertex ? "#FFFFFF" : colour} stroke={colour} strokeWidth={2 / viewport.scale} draggable={activeTool === "select" || activeTool === "remove"} onClick={(event) => { event.cancelBubble = true; setSelectedVertex(index); if (activeTool === "remove") removeVertex(); }} onDragMove={(event) => { if (activeTool === "select") updateRegionPoints(selectedRegion.id, movePolygonVertex(selectedRegion.points, index, clampPointToImage({ x: event.target.x(), y: event.target.y() }, bounds)), false); }} onDragEnd={(event) => { if (activeTool === "select") updateRegionPoints(selectedRegion.id, movePolygonVertex(selectedRegion.points, index, clampPointToImage({ x: event.target.x(), y: event.target.y() }, bounds))); }} />)}</Layer></Stage><SuggestionOverlay item={selectedSuggestion && !hiddenSuggestionIds.has(selectedSuggestion.id) ? selectedSuggestion : null} viewport={viewport} width={bounds.width} height={bounds.height} /></div><aside className="editor-sidebar"><div className="polygon-tools"><span className="active-tool">Active: {tools.find((entry) => entry.id === activeTool)?.label}</span>{tools.map((entry) => <button key={entry.id} className={`small-button ${activeTool === entry.id ? "active-tool-button" : ""}`} type="button" onClick={() => { setTool(entry.id); setDrawing([]); setSelectedVertex(null); }}>{entry.label}</button>)}<button className="small-button" type="button" disabled={drawing.length < 3} onClick={finishDrawing}>Finish Polygon</button><button className="small-button" type="button" disabled={!history.length} onClick={undo}>Undo</button><button className="small-button" type="button" disabled={!future.length} onClick={redo}>Redo</button><button className="small-button danger-button" type="button" disabled={!selectedRegion} onClick={() => void removeRegion()}>Delete Region</button></div><div className="ai-panel"><div className="section-heading"><div><p className="eyebrow">AI assistance</p><h3>Suggest regions</h3></div><span>{samReady ? "SAM ready" : samReady === false ? "SAM offline" : "Checking…"}</span></div><select aria-label="AI text concept" value={concept} onChange={(event) => setConcept(event.target.value)}>{concepts.map((entry) => <option key={entry}>{entry}</option>)}</select><button className="small-button" type="button" disabled={!samReady || aiBusy} onClick={() => { setRegionType(regionTypeForConcept(concept)); void runSam(() => requestSamText(project.id, selectedImage.id, concept)); }}>AI Suggest Regions</button><button className="small-button" type="button" disabled={!samReady || aiBusy} onClick={() => { setBoxMode((current) => !current); setBoxDraft(null); setTool("hand"); }}>{boxMode ? "Cancel box" : "Box-guided AI"}</button>{suggestions.length > 0 && <><p className="eyebrow">Temporary suggestions · {suggestions.length}</p><div className="suggestion-list">{suggestions.map((item) => <button type="button" key={item.id} className={`suggestion-item ${item.id === suggestionId ? "active" : ""}`} onClick={() => setSuggestionId(item.id)}>{String(item.prompt_value)}<small>{item.confidence == null ? "No confidence" : `Confidence ${item.confidence.toFixed(2)}`}</small></button>)}</div>{selectedSuggestion && <div className="suggestion-review"><label>Region name<input value={name} onChange={(event) => setName(event.target.value)} /></label><label>Region type<select value={regionType} onChange={(event) => setRegionType(event.target.value as RegionType)}>{regionTypes.map((entry) => <option key={entry}>{entry.replaceAll("_", " ")}</option>)}</select></label><label>Colour<input type="color" value={colour} onChange={(event) => setColour(event.target.value.toUpperCase())} /></label><button className="small-button" type="button" onClick={() => void acceptSamCandidate(project.id, selectedImage.id, selectedSuggestion, name || "SAM suggestion", regionType, colour).then((region) => { setRegions((current) => [...current, region]); setSelectedId(region.id); setSuggestionId(null); setSuggestions((current) => current.filter((item) => item.id !== selectedSuggestion.id)); }).catch((acceptError) => setAiError(getApiErrorMessage(acceptError)))}>Accept</button><button className="small-button danger-button" type="button" onClick={() => { setSuggestions((current) => current.filter((item) => item.id !== selectedSuggestion.id)); setSuggestionId(null); }}>Reject</button><button className="small-button" type="button" onClick={() => { setSuggestions([]); setSuggestionId(null); }}>Clear</button></div>}</>}</div><AllAiSuggestions suggestions={suggestions} hiddenIds={hiddenSuggestionIds} onHiddenIdsChange={setHiddenSuggestionIds} onFocus={setSuggestionId} onRunAll={() => void runAllSam()} running={aiBusy} error={aiError} /><p className="eyebrow">Regions · {regions.length}</p>{regions.map((region) => <button className={`region-list-item ${region.id === selectedId ? "active" : ""}`} key={region.id} type="button" onClick={() => { setSelectedId(region.id); setTool("select"); }}>{region.name} · {region.region_type}</button>)}<div className="editor-form"><label>Region name<input value={name} onChange={(event) => setName(event.target.value)} /></label><label>Type<select value={regionType} onChange={(event) => setRegionType(event.target.value as RegionType)}>{regionTypes.map((entry) => <option key={entry}>{entry.replaceAll("_", " ")}</option>)}</select></label><label>Colour<input type="color" value={colour} onChange={(event) => setColour(event.target.value.toUpperCase())} /></label><label>Notes<textarea value={notes} onChange={(event) => setNotes(event.target.value)} /></label><button className="primary-button" type="button" disabled={saving || !selectedRegion} onClick={() => void save()}>{saving ? "Saving…" : "Save region"}</button></div></aside></div></section>;
}
