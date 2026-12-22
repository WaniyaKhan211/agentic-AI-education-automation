import { useState } from "react";
import Icon from "./Icon.jsx";

function fmtDate(iso) {
  if (!iso) return "";
  return new Date(iso).toLocaleString(undefined, { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit" });
}

export default function ProgressView({ data, loading, onRefresh }) {
  const [asTable, setAsTable] = useState(false);

  if (loading && !data) return <div className="placeholder"><span className="spinner" /> Loading progress from Supabase…</div>;
  if (!data) return null;

  const { summary, quiz_history: quizzes = [], recent_plans: plans = [] } = data;
  const chrono = [...quizzes].reverse(); // oldest -> newest, left to right
  const maxWeak = Math.max(1, ...(summary?.top_weak_topics || []).map(([, n]) => n));

  return (
    <div className="progress">
      <div className="view-head">
        <div>
          <h2>Progress report</h2>
          <p className="muted">Saved in Supabase memory across all sessions.</p>
        </div>
        <button type="button" className="btn ghost" onClick={onRefresh} disabled={loading}>
          <Icon name="refresh" size={16} /> Refresh
        </button>
      </div>

      <div className="tiles">
        <Tile label="Quizzes taken" value={summary?.quizzes_taken ?? 0} />
        <Tile label="Average score" value={summary?.average_score != null ? `${summary.average_score}%` : "—"} />
        <Tile label="Best score" value={summary?.best_score != null ? `${summary.best_score}%` : "—"} />
        <Tile label="Study plans" value={plans.length} />
      </div>

      <div className="progress-grid">
        <section className="sub-panel">
          <div className="sub-head">
            <h3>Quiz scores over time</h3>
            {chrono.length > 0 && (
              <button type="button" className="link-btn" onClick={() => setAsTable((v) => !v)}>
                {asTable ? "Show chart" : "Show table"}
              </button>
            )}
          </div>
          {chrono.length === 0 ? (
            <p className="muted small">Take a quiz to start tracking scores.</p>
          ) : asTable ? (
            <table className="data-table">
              <thead>
                <tr><th>Date</th><th>Topic</th><th>Score</th></tr>
              </thead>
              <tbody>
                {chrono.map((q) => (
                  <tr key={q.id}><td>{fmtDate(q.created_at)}</td><td>{q.topic}</td><td>{q.score}%</td></tr>
                ))}
              </tbody>
            </table>
          ) : (
            <div className="bar-chart" role="img" aria-label="Quiz scores, oldest to newest">
              <div className="y-axis"><span>100%</span><span>50%</span><span>0%</span></div>
              <div className="bars">
                {chrono.map((q) => (
                  <div className="bar-slot" key={q.id} tabIndex={0}>
                    <div className="bar" style={{ height: `${Math.max(2, q.score)}%` }} />
                    <div className="tooltip">
                      <strong>{q.score}%</strong>
                      <span>{q.topic}</span>
                      <span>{fmtDate(q.created_at)}</span>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </section>

        <section className="sub-panel">
          <h3>Most frequent weak topics</h3>
          {summary?.top_weak_topics?.length ? (
            <ul className="hbars">
              {summary.top_weak_topics.map(([topic, n]) => (
                <li key={topic}>
                  <span className="hbar-label">{topic}</span>
                  <span className="hbar-track">
                    <span className="hbar" style={{ width: `${(n / maxWeak) * 100}%` }} />
                  </span>
                  <span className="hbar-val">{n}×</span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="muted small">No weak topics recorded yet.</p>
          )}
        </section>
      </div>

      <section className="sub-panel">
        <h3>Recent study plans</h3>
        {plans.length ? (
          <ul className="plan-list">
            {plans.map((p) => (
              <li key={p.id}>
                <div>
                  <strong>{p.subject || p.goal}</strong>
                  <span className="muted small">{p.goal}</span>
                </div>
                <span className={`badge ${p.status === "updated" ? "accent" : ""}`}>{p.status}</span>
                <span className="muted small">{fmtDate(p.created_at)}</span>
              </li>
            ))}
          </ul>
        ) : (
          <p className="muted small">No plans saved yet.</p>
        )}
      </section>
    </div>
  );
}

function Tile({ label, value }) {
  return (
    <div className="tile">
      <span>{label}</span>
      <strong>{value}</strong>
    </div>
  );
}
