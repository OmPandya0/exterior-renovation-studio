import { useMemo, useState } from "react";
import type { SamCandidate } from "./api";

type Suggestion = SamCandidate & { id: string };

export default function AllAiSuggestions({
  suggestions,
  hiddenIds,
  onHiddenIdsChange,
  onFocus,
  onRunAll,
  running,
  error,
}: {
  suggestions: Suggestion[];
  hiddenIds: Set<string>;
  onHiddenIdsChange: (next: Set<string>) => void;
  onFocus: (id: string | null) => void;
  onRunAll: () => void;
  running: boolean;
  error: string;
}) {
  const [open, setOpen] = useState(false);
  const groups = useMemo(() => {
    const grouped = new Map<string, Suggestion[]>();
    suggestions.forEach((item) => {
      const label = String(item.prompt_value || "Unlabelled");
      grouped.set(label, [...(grouped.get(label) ?? []), item]);
    });
    return [...grouped.entries()];
  }, [suggestions]);

  const toggle = (ids: string[]) => {
    const next = new Set(hiddenIds);
    const hide = ids.some((id) => !next.has(id));
    ids.forEach((id) => hide ? next.add(id) : next.delete(id));
    onHiddenIdsChange(next);
  };

  return <div className="all-ai-suggestions">
    <button className="small-button" type="button" disabled={running} onClick={() => { setOpen(true); onRunAll(); }}>
      {running ? "Running ALL AI SUGGESTIONS…" : "ALL AI SUGGESTIONS"}{suggestions.length ? ` (${suggestions.length})` : ""}
    </button>
    {open && <div className="all-ai-suggestions-panel">
      {error && <p className="validation-message">{error}</p>}
      {running && <p className="editor-muted">Running each SAM category one by one…</p>}
      {!groups.length && <p className="editor-muted">No SAM suggestions are currently available.</p>}
      {groups.map(([label, items]) => {
        const ids = items.map((item) => item.id);
        const visible = ids.filter((id) => !hiddenIds.has(id)).length;
        return <section className="ai-suggestion-group" key={label}>
          <label className="ai-suggestion-group-toggle"><input type="checkbox" checked={visible > 0} onChange={() => toggle(ids)} />{label} ({items.length})</label>
          {items.map((item) => <div className="ai-suggestion-row" key={item.id} onMouseEnter={() => onFocus(item.id)} onClick={() => onFocus(item.id)}>
            <input type="checkbox" checked={!hiddenIds.has(item.id)} onChange={() => toggle([item.id])} />
            <span>{label}</span>
            <small>{item.confidence == null ? "" : item.confidence.toFixed(2)}</small>
            <button type="button" className="link-button" onClick={() => onFocus(item.id)}>Focus</button>
          </div>)}
        </section>;
      })}
    </div>}
  </div>;
}
