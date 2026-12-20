import { useState } from "react";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";

export default function App() {
  const [goal, setGoal] = useState(
    "Prepare a 5-day revision plan for a Machine Learning exam"
  );
  const [days, setDays] = useState(5);
  const [dailyHours, setDailyHours] = useState(2);

  const [uploadFile, setUploadFile] = useState(null);
  const [uploadTopic, setUploadTopic] = useState("Machine Learning");
  const [uploadMessage, setUploadMessage] = useState("");

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [workflowState, setWorkflowState] = useState(null);
  const [quizAnswers, setQuizAnswers] = useState({});
  const [scheduleApproved, setScheduleApproved] = useState(false);

  async function handleRunGoal(e) {
    e.preventDefault();
    setError("");
    setUploadMessage("");
    setScheduleApproved(false);
    setQuizAnswers({});
    setLoading(true);

    try {
      const res = await fetch(`${API_BASE}/api/run-goal`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          goal: goal.trim(),
          days: Number(days),
          daily_hours: Number(dailyHours),
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || "Failed to run study workflow.");
      }
      setWorkflowState(data);
    } catch (err) {
      setError(err.message || "Request failed.");
    } finally {
      setLoading(false);
    }
  }

  async function handleUploadNotes(e) {
    e.preventDefault();
    setError("");
    setUploadMessage("");
    if (!uploadFile) {
      setError("Please select a .pdf, .txt, or .md file first.");
      return;
    }

    const formData = new FormData();
    formData.append("file", uploadFile);
    formData.append("topic", uploadTopic.trim() || "general");

    setLoading(true);
    try {
      const res = await fetch(`${API_BASE}/api/upload-notes`, {
        method: "POST",
        body: formData,
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || "Failed to upload notes.");
      }
      setUploadMessage(
        `Uploaded "${data.filename}" (${data.chunks_stored} chunks stored in Supabase).`
      );
    } catch (err) {
      setError(err.message || "Upload failed.");
    } finally {
      setLoading(false);
    }
  }

  async function handleSubmitQuiz(e) {
    e.preventDefault();
    if (!workflowState?.quiz?.length) return;
    setError("");
    setLoading(true);

    try {
      const res = await fetch(`${API_BASE}/api/submit-quiz`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          goal: workflowState.goal || goal,
          plan_id: workflowState.plan_id ?? null,
          plan: workflowState.plan,
          resources: workflowState.resources || [],
          quiz: workflowState.quiz,
          quiz_answers: quizAnswers,
          days: Number(days),
          daily_hours: Number(dailyHours),
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || "Failed to evaluate quiz.");
      }
      setWorkflowState((prev) => ({
        ...prev,
        ...data,
        study_summary: data.study_summary || prev?.study_summary,
      }));
      setScheduleApproved(false);
    } catch (err) {
      setError(err.message || "Quiz evaluation failed.");
    } finally {
      setLoading(false);
    }
  }

  async function handleApproveAndDownloadICS() {
    if (!workflowState?.schedule?.length) return;
    setError("");
    try {
      const res = await fetch(`${API_BASE}/api/approve-schedule`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          subject: workflowState.plan?.subject || "Study Schedule",
          schedule: workflowState.schedule,
        }),
      });
      if (!res.ok) {
        const data = await res.json();
        throw new Error(data.detail || "Failed to export calendar.");
      }
      const blob = await res.blob();
      const url = URL.createObjectURL(blob);
      const a = document.createElement("a");
      a.href = url;
      a.download = "study_schedule.ics";
      a.click();
      URL.revokeObjectURL(url);
      setScheduleApproved(true);
    } catch (err) {
      setError(err.message || "Calendar export failed.");
    }
  }

  function handleDownloadPlanJSON() {
    if (!workflowState?.plan) return;
    const blob = new Blob([JSON.stringify(workflowState.plan, null, 2)], {
      type: "application/json",
    });
    const url = URL.createObjectURL(blob);
    const a = document.createElement("a");
    a.href = url;
    a.download = "study_plan.json";
    a.click();
    URL.revokeObjectURL(url);
  }

  const plan = workflowState?.plan;
  const quiz = workflowState?.quiz || [];
  const quizResults = workflowState?.quiz_results;
  const resources = workflowState?.resources || [];
  const trace = workflowState?.trace || [];

  return (
    <div className="container">
      <header className="header">
        <h1>Agentic AI Task Automation System for Education</h1>
        <p className="subtitle">
          LangGraph Multi-Agent Orchestrator (Router, Planning & Scheduling, Content, Evaluator)
        </p>
      </header>

      {error && <div className="alert error">Error: {error}</div>}
      {uploadMessage && <div className="alert success">{uploadMessage}</div>}

      <div className="grid-2">
        <form className="card" onSubmit={handleRunGoal}>
          <h2>1. Study Goal</h2>
          <label htmlFor="goal-input">What do you want to study?</label>
          <textarea
            id="goal-input"
            rows={2}
            value={goal}
            onChange={(e) => setGoal(e.target.value)}
            placeholder="e.g., Prepare me for my Machine Learning exam in 5 days"
          />
          <div className="row">
            <div>
              <label htmlFor="days-input">Days</label>
              <input
                id="days-input"
                type="number"
                min={1}
                max={60}
                value={days}
                onChange={(e) => setDays(e.target.value)}
              />
            </div>
            <div>
              <label htmlFor="hours-input">Daily Hours</label>
              <input
                id="hours-input"
                type="number"
                step="0.5"
                min={0.5}
                max={16}
                value={dailyHours}
                onChange={(e) => setDailyHours(e.target.value)}
              />
            </div>
          </div>
          <button type="submit" disabled={loading}>
            {loading ? "Running Agents..." : "Generate Plan, Notes & Quiz"}
          </button>
        </form>

        <form className="card" onSubmit={handleUploadNotes}>
          <h2>2. Upload Lecture Notes (Optional)</h2>
          <label htmlFor="topic-input">Topic</label>
          <input
            id="topic-input"
            type="text"
            value={uploadTopic}
            onChange={(e) => setUploadTopic(e.target.value)}
          />
          <label htmlFor="file-input">Notes File (.pdf, .txt, .md)</label>
          <input
            id="file-input"
            type="file"
            accept=".pdf,.txt,.md"
            onChange={(e) => setUploadFile(e.target.files?.[0] || null)}
          />
          <div style={{ marginTop: 12 }}>
            <button type="submit" className="secondary" disabled={loading}>
              Upload & Index in Supabase
            </button>
          </div>
        </form>
      </div>

      {trace.length > 0 && (
        <section className="card">
          <h2>Agent Execution Trace</h2>
          <ul className="trace-list">
            {trace.map((step, idx) => (
              <li key={idx}>{step}</li>
            ))}
          </ul>
        </section>
      )}

      {plan && (
        <section className="card">
          <h2>
            Study Plan: {plan.subject} ({plan.total_days} Days)
          </h2>
          <p>{plan.summary}</p>
          {plan.days?.map((day) => (
            <div className="day-card" key={day.day}>
              <h3>
                Day {day.day}: {day.topic} ({day.duration_hours} hrs)
              </h3>
              <ul>
                {day.objectives?.map((obj, idx) => (
                  <li key={idx}>{obj}</li>
                ))}
              </ul>
            </div>
          ))}
          <div className="actions-bar">
            <button
              type="button"
              className="secondary"
              onClick={handleApproveAndDownloadICS}
            >
              {scheduleApproved
                ? "Schedule Approved & Downloaded (.ics)"
                : "Approve & Download Calendar (.ics)"}
            </button>
            <button
              type="button"
              className="outline"
              onClick={handleDownloadPlanJSON}
            >
              Download Plan (.json)
            </button>
          </div>
        </section>
      )}

      {(workflowState?.study_summary || resources.length > 0) && (
        <section className="card">
          <h2>Study Material & Web Resources</h2>
          {workflowState?.study_summary && (
            <p style={{ whiteSpace: "pre-line" }}>{workflowState.study_summary}</p>
          )}
          {resources.length > 0 && (
            <ul>
              {resources.map((r, idx) => (
                <li key={idx}>
                  {r.url ? (
                    <a href={r.url} target="_blank" rel="noreferrer">
                      {r.title}
                    </a>
                  ) : (
                    <span>{r.title}</span>
                  )}
                </li>
              ))}
            </ul>
          )}
        </section>
      )}

      {quiz.length > 0 && (
        <form className="card" onSubmit={handleSubmitQuiz}>
          <h2>Practice Quiz</h2>
          {quiz.map((q) => (
            <div className="quiz-item" key={q.id}>
              <p>
                <strong>
                  Q{q.id} [{q.topic}]:
                </strong>{" "}
                {q.question}
              </p>
              {q.options?.map((opt) => (
                <label className="quiz-option" key={opt}>
                  <input
                    type="radio"
                    name={`q-${q.id}`}
                    value={opt}
                    checked={quizAnswers[String(q.id)] === opt}
                    onChange={() =>
                      setQuizAnswers((prev) => ({
                        ...prev,
                        [String(q.id)]: opt,
                      }))
                    }
                  />
                  <span>{opt}</span>
                </label>
              ))}
            </div>
          ))}
          <button type="submit" disabled={loading}>
            {loading ? "Evaluating..." : "Submit Quiz & Re-Plan Weak Topics"}
          </button>
        </form>
      )}

      {quizResults && (
        <section className="card">
          <h2>
            Evaluation Results: {quizResults.score_percent}% (
            {quizResults.correct_count}/{quizResults.total_questions})
          </h2>
          {quizResults.weak_topics?.length > 0 ? (
            <div className="alert info">
              <strong>Weak topics detected (Study Plan updated above):</strong>{" "}
              {quizResults.weak_topics.map((t) => (
                <span className="badge" key={t}>
                  {t}
                </span>
              ))}
            </div>
          ) : (
            <div className="alert success">
              Great job! No weak topics detected.
            </div>
          )}
          <ul>
            {quizResults.breakdown?.map((item) => (
              <li key={item.id} style={{ marginBottom: 8 }}>
                <strong>Q{item.id} ({item.topic}):</strong>{" "}
                {item.is_correct ? "Correct" : `Incorrect (Answer: ${item.correct_answer})`} —{" "}
                {item.explanation}
              </li>
            ))}
          </ul>
        </section>
      )}
    </div>
  );
}
