import { useRef, useState } from "react";
import Icon from "./Icon.jsx";

export function Segmented({ value, onChange, options, label }) {
  return (
    <div className="segmented" role="radiogroup" aria-label={label}>
      {options.map((o) => (
        <button
          type="button"
          key={o.value}
          role="radio"
          aria-checked={value === o.value}
          className={value === o.value ? "on" : ""}
          onClick={() => onChange(o.value)}
        >
          {o.icon && <Icon name={o.icon} size={16} />}
          {o.label}
        </button>
      ))}
    </div>
  );
}

export function Counter({ value, onChange, min, max, step = 1, unit, label }) {
  const clamp = (v) => Math.min(max, Math.max(min, v));
  return (
    <div className="counter" aria-label={label}>
      <button type="button" onClick={() => onChange(clamp(+(value - step).toFixed(1)))} disabled={value <= min} aria-label={`Fewer ${label}`}>
        <Icon name="minus" size={16} />
      </button>
      <output aria-live="polite">
        {value}
        {unit && <small>{unit}</small>}
      </output>
      <button type="button" onClick={() => onChange(clamp(+(value + step).toFixed(1)))} disabled={value >= max} aria-label={`More ${label}`}>
        <Icon name="plus" size={16} />
      </button>
    </div>
  );
}

export function Stepper({ steps, current }) {
  return (
    <ol className="stepper">
      {steps.map((s, i) => (
        <li key={s} className={i < current ? "complete" : i === current ? "current" : ""} aria-current={i === current ? "step" : undefined}>
          <span className="num">{i < current ? <Icon name="check" size={14} strokeWidth={3} /> : i + 1}</span>
          <span className="txt">{s}</span>
        </li>
      ))}
    </ol>
  );
}

const fmtSize = (n) => (n > 1000 ? `${Math.round(n / 1000).toLocaleString()}k` : n);

export function FileDrop({ doc, uploading, onUpload, onClear }) {
  const input = useRef(null);
  const [over, setOver] = useState(false);

  if (doc) {
    return (
      <div className="doc">
        <span className="dicon"><Icon name="file" size={20} /></span>
        <div>
          <strong>{doc.filename}</strong>
          <span>
            {doc.pages > 1 ? `${doc.pages} pages · ` : ""}
            {fmtSize(doc.characters)} characters read
          </span>
        </div>
        <button type="button" className="icon-btn" onClick={onClear} aria-label="Remove file">
          <Icon name="x" size={16} />
        </button>
      </div>
    );
  }

  const pick = (file) => file && onUpload(file);
  return (
    <div
      className={`drop ${over ? "over" : ""}`}
      role="button"
      tabIndex={0}
      onClick={() => !uploading && input.current?.click()}
      onKeyDown={(e) => (e.key === "Enter" || e.key === " ") && input.current?.click()}
      onDragOver={(e) => { e.preventDefault(); setOver(true); }}
      onDragLeave={() => setOver(false)}
      onDrop={(e) => { e.preventDefault(); setOver(false); pick(e.dataTransfer.files?.[0]); }}
    >
      <span className="dicon">{uploading ? <span className="spinner" /> : <Icon name="upload" size={20} />}</span>
      <strong>{uploading ? "Reading your file…" : "Drop your lecture here or click to browse"}</strong>
      <span>PDF, TXT or MD · up to 20 MB</span>
      <input ref={input} type="file" accept=".pdf,.txt,.md" hidden onChange={(e) => { pick(e.target.files?.[0]); e.target.value = ""; }} />
    </div>
  );
}

export function AgentLog({ trace }) {
  if (!trace?.length) return null;
  return (
    <details className="log">
      <summary><Icon name="list" size={16} /> Agent activity ({trace.length} steps)</summary>
      <ol>{trace.map((t, i) => <li key={i}>{t}</li>)}</ol>
    </details>
  );
}
