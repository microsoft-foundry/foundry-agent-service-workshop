import { useState } from "react";

export type AnnotationInput = {
  good: boolean;
  tags: Record<string, string>;
  comment: string;
};

// The standard tag categories from the Foundry portal's annotation panel.
const TAG_CATEGORIES: Record<string, string[]> = {
  "Task outcome": ["Success", "Partial success", "Failure", "Unable to determine"],
  "Failure category": ["reasoning/planning", "tool use", "knowledge/grounding"],
  "Outcome quality": ["Correctness", "Completeness", "Groundedness", "Relevance"],
  "Operational impact": ["Unnecessary tool calls", "Excessive latency", "High cost"],
};
const CUSTOM = "Custom";

type Tag = { category: string; customCategory: string; value: string };

export function AnnotationForm({ onSave }: { onSave: (input: AnnotationInput) => Promise<void> }) {
  const [good, setGood] = useState<boolean | null>(null);
  const [tags, setTags] = useState<Tag[]>([]);
  const [comment, setComment] = useState("");
  const [status, setStatus] = useState("");
  const [saving, setSaving] = useState(false);

  function updateTag(index: number, change: Partial<Tag>) {
    setTags((current) => current.map((tag, i) => (i === index ? { ...tag, ...change } : tag)));
  }

  async function save() {
    if (good === null) return;
    setSaving(true);
    setStatus("");
    try {
      const entries = tags
        .map((tag) => [tag.category === CUSTOM ? tag.customCategory.trim() : tag.category, tag.value.trim()])
        .filter(([category, value]) => category && value);
      await onSave({ good, tags: Object.fromEntries(entries), comment: comment.trim() });
      setStatus("Saved. It appears in the trace's annotation history in the Foundry portal.");
    } catch (cause) {
      setStatus(cause instanceof Error ? cause.message : "Could not save the annotation.");
    } finally {
      setSaving(false);
    }
  }

  return (
    <details className="annotation-card">
      <summary>Annotate this response</summary>
      <div className="annotation-body">
        <div className="annotation-rating" role="group" aria-label="Rating">
          <button type="button" className={good === true ? "selected" : ""} onClick={() => setGood(true)}>👍 Good</button>
          <button type="button" className={good === false ? "selected" : ""} onClick={() => setGood(false)}>👎 Bad</button>
        </div>
        {tags.map((tag, index) => (
          <div className="annotation-tag" key={index}>
            <select
              aria-label="Tag category"
              value={tag.category}
              onChange={(event) => updateTag(index, { category: event.target.value, value: "" })}
            >
              {[...Object.keys(TAG_CATEGORIES), CUSTOM].map((category) => (
                <option key={category}>{category}</option>
              ))}
            </select>
            {tag.category === CUSTOM && (
              <input
                aria-label="Custom category"
                placeholder="Category"
                value={tag.customCategory}
                onChange={(event) => updateTag(index, { customCategory: event.target.value })}
              />
            )}
            {tag.category === CUSTOM ? (
              <input
                aria-label="Tag value"
                placeholder="Value"
                value={tag.value}
                onChange={(event) => updateTag(index, { value: event.target.value })}
              />
            ) : (
              <select aria-label="Tag value" value={tag.value} onChange={(event) => updateTag(index, { value: event.target.value })}>
                <option value="">Select a value</option>
                {TAG_CATEGORIES[tag.category].map((value) => (
                  <option key={value}>{value}</option>
                ))}
              </select>
            )}
            <button type="button" aria-label="Remove tag" onClick={() => setTags((current) => current.filter((_, i) => i !== index))}>✕</button>
          </div>
        ))}
        <button
          type="button"
          className="secondary-button"
          onClick={() => setTags((current) => [...current, { category: "Task outcome", customCategory: "", value: "" }])}
        >
          ＋ Add tag
        </button>
        <textarea
          aria-label="Comment"
          placeholder="What went well, or what should the agent have done?"
          rows={2}
          value={comment}
          onChange={(event) => setComment(event.target.value)}
        />
        <div className="annotation-actions">
          <button type="button" className="primary-button" disabled={good === null || saving} onClick={() => void save()}>
            {saving ? "Saving…" : "Save annotation"}
          </button>
          {status && <span role="status">{status}</span>}
        </div>
      </div>
    </details>
  );
}
