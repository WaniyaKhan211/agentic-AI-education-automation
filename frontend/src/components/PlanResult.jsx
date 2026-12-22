import { useState } from "react";
import Icon from "./Icon.jsx";

export default function PlanResult({ plan, focusTopics, onDownload }) {
  const [saving, setSaving] = useState(false);
  const totalHours = plan.days.reduce((s, d) => s + Number(d.duration_hours || 0), 0);

  async function download() {
    setSaving(true);
    await onDownload();
    setSaving(false);
  }

  return (
    <section className="card">
      <div className="plan-head">
        <div>
          <h2>{plan.subject}</h2>
          {plan.summary && <p>{plan.summary}</p>}
        </div>
        <button type="button" className="btn primary" onClick={download} disabled={saving}>
          {saving ? <span className="spinner" /> : <Icon name="download" size={18} />} Download PDF
        </button>
      </div>
      <div className="stats" style={{ marginBottom: 20 }}>
        <span className="stat"><Icon name="calendar" size={15} /> {plan.total_days} days</span>
        <span className="stat"><Icon name="clock" size={15} /> {+totalHours.toFixed(1)} hours</span>
        {plan.source && <span className="stat"><Icon name="file" size={15} /> {plan.source}</span>}
      </div>
      {focusTopics?.length > 0 && (
        <div className="weak" style={{ marginTop: -4, marginBottom: 20 }}>
          {focusTopics.map((t) => <span key={t}>{t}</span>)}
        </div>
      )}
      <ol className="timeline">
        {plan.days.map((d) => (
          <li className="day" key={d.day}>
            <span className="dnum"><small>Day</small><strong>{d.day}</strong></span>
            <div>
              <h3>{d.topic}</h3>
              <ul>{d.objectives.map((o, i) => <li key={i}>{o}</li>)}</ul>
            </div>
            <span className="dur"><Icon name="clock" size={14} /> {d.duration_hours} h</span>
          </li>
        ))}
      </ol>
    </section>
  );
}
