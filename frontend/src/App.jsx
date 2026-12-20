import { useEffect, useState } from "react";

const API_BASE = import.meta.env.VITE_API_BASE_URL || "http://127.0.0.1:8000";

const MODES = [
  {
    id: "full",
    title: "Full Study Package",
    desc: "Day-by-day plan, notes/web research, summary, quiz & .ics calendar.",
  },
  {
    id: "quiz_only",
    title: "Quiz Only (Notes / Topic)",
    desc: "Skip scheduling and generate practice questions from your notes or topic.",
  },
  {
    id: "notes_summary",
    title: "Notes & Topic Summary",
    desc: "Extract key concepts and curated resources without a schedule.",
  },
];

const PRESETS = [
  {
    label: "5-Day ML Exam Prep",
    mode: "full",
    goal: "Prepare a 5-day revision plan for a Machine Learning exam",
    days: 5,
    hours: 2,
    questions: 5,
  },
  {
    label: "10-Q Quiz from Notes",
    mode: "quiz_only",
    goal: "Create a 10-question practice quiz from my Machine Learning notes",
    days: 5,
    hours: 2,
    questions: 10,
  },
  {
    label: "1-Week Neural Networks",
    mode: "full",
    goal: "Make a one-week learning schedule for Neural Networks",
    days: 7,
    hours: 1.5,
    questions: 5,
  },
];

export default function App() {
  const [health, setHealth] = useState(null);
  const [taskMode, setTaskMode] = useState("full");
  const [goal, setGoal] = useState(
    "Prepare a 5-day revision plan for a Machine Learning exam"
  );
  const [days, setDays] = useState(5);
  const [dailyHours, setDailyHours] = useState(2);
  const [numQuestions, setNumQuestions] = useState(5);

  const [uploadFile, setUploadFile] = useState(null);
  const [uploadTopic, setUploadTopic] = useState("Machine Learning");
  const [uploadMessage, setUploadMessage] = useState("");

  const [loading, setLoading] = useState(false);
  const [error, setError] = useState("");
  const [workflowState, setWorkflowState] = useState(null);
  const [activeTab, setActiveTab] = useState("plan");
  const [quizAnswers, setQuizAnswers] = useState({});
  const [scheduleApproved, setScheduleApproved] = useState(false);
  const [historyData, setHistoryData] = useState(null);

  useEffect(() => {
    fetch(`${API_BASE}/health`)
      .then((r) => (r.ok ? r.json() : null))
      .then((data) => setHealth(data))
      .catch(() => setHealth(null));
  }, []);

  function applyPreset(p) {
    setTaskMode(p.mode);
    setGoal(p.goal);
    setDays(p.days);
    setDailyHours(p.hours);
    setNumQuestions(p.questions);
    setError("");
  }

  async function handleRunGoal(e) {
    e.preventDefault();
    setError("");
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
          task_mode: taskMode,
          num_questions: Number(numQuestions),
          uploaded_notes_topic: uploadTopic.trim(),
        }),
      });
      const data = await res.json();
      if (!res.ok) {
        throw new Error(data.detail || "Failed to run agentic workflow.");
      }
      setWorkflowState(data);
      if (taskMode === "quiz_only") setActiveTab("quiz");
      else if (taskMode === "notes_summary") setActiveTab("resources");
      else setActiveTab("plan");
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
        `Indexed "${data.filename}" (${data.chunks_stored} chunks stored in Supabase vector memory).`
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
          plan: workflowState.plan || {},
          resources: workflowState.resources || [],
          quiz: workflowState.quiz,
          quiz_answers: quizAnswers,
          days: Number(days),
          daily_hours: Number(dailyHours),
          task_mode: workflowState.plan ? "full" : "quiz_only",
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

  async function handleLoadHistory() {
    setError("");
    try {
      const res = await fetch(`${API_BASE}/api/history`);
      const data = await res.json();
      if (!res.ok) throw new Error(data.detail || "Failed to load history.");
      setHistoryData(data);
      setActiveTab("history");
    } catch (err) {
      setError(err.message || "Could not load history.");
    }
  }

  const plan = workflowState?.plan;
  const quiz = workflowState?.quiz || [];
  const quizResults = workflowState?.quiz_results;
  const resources = workflowState?.resources || [];
  const trace = workflowState?.trace || [];
  const answeredCount = Object.keys(quizAnswers).length;

  return (
    <>
      <nav className="navbar">
        <div className="navbar-inner">
          <div className="brand">
            <h1>StudyFlow AI — Agentic Education Automation</h1>
            <p>
              Multi-Agent LangGraph System · Planning, Content Retrieval, Quiz
              Generation & Adaptive Re-Planning
            </p>
          </div>
          <div className="nav-actions">
            <span className="status-pill">
              <span className={`dot ${health ? "" : "offline"}`} />
              {health
                ? `${health.gemini_model} · v${health.app_version}`
                : "Backend Offline"}
            </span>
            <button
              type="button"
              className="btn btn-nav"
              onClick={handleLoadHistory}
            >
              View History
            </button>
          </div>
        </div>
      </nav>

      <main className="container">
        {error && <div className="alert error">Error: {error}</div>}
        {uploadMessage && <div className="alert success">{uploadMessage}</div>}

        <div className="mode-bar">
          {MODES.map((m) => (
            <button
              key={m.id}
              type="button"
              className={`mode-card ${taskMode === m.id ? "active" : ""}`}
              onClick={() => {
                setTaskMode(m.id);
                if (m.id === "quiz_only") setNumQuestions(10);
              }}
            >
              <div className="mode-title">{m.title}</div>
              <div className="mode-desc">{m.desc}</div>
            </button>
          ))}
        </div>

        <div className="presets">
          <span className="presets-label">Quick Presets:</span>
          {PRESETS.map((p) => (
            <button
              key={p.label}
              type="button"
              className="chip"
              onClick={() => applyPreset(p)}
            >
              {p.label}
            </button>
          ))}
        </div>

        <div className="grid-2">
          <form className="card" onSubmit={handleRunGoal}>
            <h2>1. Define Your Study Goal</h2>
            <p className="helper-text">
              The Router Agent inspects your goal and delegates to the right
              specialized agents automatically.
            </p>
            <label htmlFor="goal-input">Study Goal or Request</label>
            <textarea
              id="goal-input"
              rows={2}
              value={goal}
              onChange={(e) => setGoal(e.target.value)}
              placeholder="e.g., Prepare me for my Machine Learning exam in 5 days"
            />
            <div className="row">
              {taskMode === "full" && (
                <>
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
                </>
              )}
              {taskMode !== "notes_summary" && (
                <div>
                  <label htmlFor="q-input">Quiz Questions</label>
                  <input
                    id="q-input"
                    type="number"
                    min={3}
                    max={15}
                    value={numQuestions}
                    onChange={(e) => setNumQuestions(e.target.value)}
                  />
                </div>
              )}
            </div>
            <button type="submit" className="btn" disabled={loading}>
              {loading
                ? "Agents Working..."
                : taskMode === "quiz_only"
                ? "Generate Practice Quiz"
                : taskMode === "notes_summary"
                ? "Summarize Notes & Resources"
                : "Run Full Study Workflow"}
            </button>
          </form>

          <form className="card" onSubmit={handleUploadNotes}>
            <h2>2. Lecture Notes (Optional)</h2>
            <p className="helper-text">
              Upload `.pdf`, `.txt`, or `.md` notes to index in Supabase vector
              memory. <strong>No notes?</strong> The Content Agent automatically
              searches the web with Tavily.
            </p>
            <label htmlFor="topic-input">Subject / Topic Tag</label>
            <input
              id="topic-input"
              type="text"
              value={uploadTopic}
              onChange={(e) => setUploadTopic(e.target.value)}
            />
            <div className="dropzone">
              <label htmlFor="file-input">Choose Notes File</label>
              <input
                id="file-input"
                type="file"
                accept=".pdf,.txt,.md"
                onChange={(e) => setUploadFile(e.target.files?.[0] || null)}
              />
            </div>
            <button type="submit" className="btn btn-teal" disabled={loading}>
              Upload & Index in Supabase
            </button>
          </form>
        </div>

        {(workflowState || historyData) && (
          <section className="card">
            <div className="tabs">
              {plan && (
                <button
                  type="button"
                  className={`tab-btn ${activeTab === "plan" ? "active" : ""}`}
                  onClick={() => setActiveTab("plan")}
                >
                  Study Plan ({plan.total_days}d)
                </button>
              )}
              {(workflowState?.study_summary || resources.length > 0) && (
                <button
                  type="button"
                  className={`tab-btn ${
                    activeTab === "resources" ? "active" : ""
                  }`}
                  onClick={() => setActiveTab("resources")}
                >
                  Summary & Resources ({resources.length})
                </button>
              )}
              {quiz.length > 0 && (
                <button
                  type="button"
                  className={`tab-btn ${activeTab === "quiz" ? "active" : ""}`}
                  onClick={() => setActiveTab("quiz")}
                >
                  Practice Quiz ({quiz.length})
                </button>
              )}
              {trace.length > 0 && (
                <button
                  type="button"
                  className={`tab-btn ${activeTab === "trace" ? "active" : ""}`}
                  onClick={() => setActiveTab("trace")}
                >
                  Agent Trace ({trace.length})
                </button>
              )}
              {historyData && (
                <button
                  type="button"
                  className={`tab-btn ${
                    activeTab === "history" ? "active" : ""
                  }`}
                  onClick={() => setActiveTab("history")}
                >
                  Saved History
                </button>
              )}
            </div>

            {activeTab === "plan" && plan && (
              <div>
                <h2>
                  {plan.subject} — {plan.total_days}-Day Study Plan
                </h2>
                <p className="helper-text">{plan.summary}</p>
                <div className="day-grid">
                  {plan.days?.map((day) => (
                    <div className="day-card" key={day.day}>
                      <div className="day-header">
                        <span className="day-badge">Day {day.day}</span>
                        <span className="hours-pill">
                          {day.duration_hours} hrs
                        </span>
                      </div>
                      <h3>{day.topic}</h3>
                      <ul>
                        {day.objectives?.map((obj, idx) => (
                          <li key={idx}>{obj}</li>
                        ))}
                      </ul>
                    </div>
                  ))}
                </div>
                <div className="actions-bar">
                  <button
                    type="button"
                    className="btn btn-teal"
                    onClick={handleApproveAndDownloadICS}
                  >
                    {scheduleApproved
                      ? "Approved & Downloaded (.ics)"
                      : "Approve & Export Calendar (.ics)"}
                  </button>
                  <button
                    type="button"
                    className="btn btn-outline"
                    onClick={handleDownloadPlanJSON}
                  >
                    Download Plan (.json)
                  </button>
                </div>
              </div>
            )}

            {activeTab === "resources" && (
              <div>
                <h2>Synthesized Study Summary</h2>
                <p style={{ whiteSpace: "pre-line", marginBottom: 18 }}>
                  {workflowState?.study_summary}
                </p>
                {resources.length > 0 && (
                  <>
                    <h2>Curated Web & Note Resources</h2>
                    <div className="resource-list">
                      {resources.map((r, idx) => (
                        <div className="resource-card" key={idx}>
                          {r.url ? (
                            <a href={r.url} target="_blank" rel="noreferrer">
                              {r.title}
                            </a>
                          ) : (
                            <strong>{r.title}</strong>
                          )}
                          <p>{r.content}</p>
                        </div>
                      ))}
                    </div>
                  </>
                )}
              </div>
            )}

            {activeTab === "quiz" && quiz.length > 0 && (
              <div>
                <form onSubmit={handleSubmitQuiz}>
                  <div className="quiz-progress">
                    <strong>Interactive Practice Quiz</strong>
                    <span>
                      {answeredCount} of {quiz.length} answered
                    </span>
                  </div>
                  {quiz.map((q) => (
                    <div className="quiz-card" key={q.id}>
                      <span className="quiz-topic">{q.topic}</span>
                      <p style={{ margin: "4px 0 10px", fontWeight: 600 }}>
                        Q{q.id}. {q.question}
                      </p>
                      {q.options?.map((opt) => {
                        const selected = quizAnswers[String(q.id)] === opt;
                        return (
                          <label
                            className={`quiz-option ${
                              selected ? "selected" : ""
                            }`}
                            key={opt}
                          >
                            <input
                              type="radio"
                              name={`q-${q.id}`}
                              value={opt}
                              checked={selected}
                              onChange={() =>
                                setQuizAnswers((prev) => ({
                                  ...prev,
                                  [String(q.id)]: opt,
                                }))
                              }
                            />
                            <span>{opt}</span>
                          </label>
                        );
                      })}
                    </div>
                  ))}
                  <button type="submit" className="btn" disabled={loading}>
                    {loading
                      ? "Evaluating..."
                      : plan
                      ? "Submit Quiz & Re-Plan Weak Topics"
                      : "Submit Quiz & Grade"}
                  </button>
                </form>

                {quizResults && (
                  <div style={{ marginTop: 20 }}>
                    <div className="score-banner">
                      <div>
                        <div className="score-big">
                          {quizResults.score_percent}%
                        </div>
                        <div>
                          {quizResults.correct_count} of{" "}
                          {quizResults.total_questions} correct
                        </div>
                      </div>
                      {quizResults.weak_topics?.length > 0 ? (
                        <div>
                          <div style={{ fontWeight: 700, marginBottom: 4 }}>
                            Weak Topics Detected:
                          </div>
                          {quizResults.weak_topics.map((t) => (
                            <span className="weak-badge" key={t}>
                              {t}
                            </span>
                          ))}
                        </div>
                      ) : (
                        <div className="alert success" style={{ margin: 0 }}>
                          All topics mastered!
                        </div>
                      )}
                    </div>

                    {plan && quizResults.weak_topics?.length > 0 && (
                      <div className="alert info">
                        The Planning Agent updated your study plan to focus on
                        weak topics.{" "}
                        <button
                          type="button"
                          className="chip"
                          onClick={() => setActiveTab("plan")}
                        >
                          View Updated Plan
                        </button>
                      </div>
                    )}

                    <ul>
                      {quizResults.breakdown?.map((item) => (
                        <li key={item.id} style={{ marginBottom: 8 }}>
                          <strong>
                            Q{item.id} ({item.topic}):
                          </strong>{" "}
                          {item.is_correct
                            ? "Correct"
                            : `Incorrect (Correct: ${item.correct_answer})`}{" "}
                          — {item.explanation}
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
              </div>
            )}

            {activeTab === "trace" && (
              <div>
                <h2>Multi-Agent Execution Trace</h2>
                <ul className="trace-list">
                  {trace.map((step, idx) => (
                    <li key={idx}>{step}</li>
                  ))}
                </ul>
              </div>
            )}

            {activeTab === "history" && historyData && (
              <div>
                <h2>Saved Supabase History</h2>
                {historyData.latest_plan ? (
                  <div className="alert info">
                    <strong>Latest Plan:</strong>{" "}
                    {historyData.latest_plan.goal} (Status:{" "}
                    {historyData.latest_plan.status})
                  </div>
                ) : (
                  <p className="helper-text">No study plans saved yet.</p>
                )}
                <h3>Recent Quiz Evaluations</h3>
                {historyData.quiz_history?.length ? (
                  <ul>
                    {historyData.quiz_history.map((q) => (
                      <li key={q.id} style={{ marginBottom: 8 }}>
                        <strong>{q.topic}</strong> — Score: {q.score}% | Weak
                        topics:{" "}
                        {q.weak_topics?.length
                          ? q.weak_topics.join(", ")
                          : "None"}
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="helper-text">No quiz evaluations saved yet.</p>
                )}
              </div>
            )}
          </section>
        )}
      </main>
    </>
  );
}
