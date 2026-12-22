import { useState } from "react";
import { downloadBlob, downloadPlanPdf, streamPost, uploadNotes } from "../api.js";
import { AGENT_META, TASKS, agentStyle } from "../agents.js";
import { AgentLog, Counter, FileDrop, Segmented, Stepper } from "./Controls.jsx";
import Icon from "./Icon.jsx";
import Markdown from "./Markdown.jsx";
import Pipeline from "./Pipeline.jsx";
import PlanResult from "./PlanResult.jsx";
import { QuizResults, QuizRunner } from "./Quiz.jsx";

const AGENT_LABEL = { planner: "Planning & Scheduling Agent", content: "Content Agent", evaluator: "Evaluator Agent" };

// Turn raw agent trace lines into short, friendly progress lines.
function friendly(line) {
  const routed = line.match(/^Router \(step \d+\) -> (\w+)/);
  if (routed) {
    const to = routed[1];
    if (to === "finish") return "Router: all done";
    if (to === "fail") return "Router stopped the task";
    return `Router handed the task to the ${AGENT_LABEL[to] || to}`;
  }
  return line;
}

const NOW_TEXT = {
  router: "Router is deciding the next step",
  planner: "Planning & Scheduling Agent is building your plan",
  content: "Content Agent is reading and writing",
  evaluator: "Evaluator Agent is checking your answers",
};

export default function TaskFlow({ mode, onBack, notify }) {
  const task = TASKS[mode];
  const style = agentStyle(task.agent);

  // ---- setup form ----
  const [goal, setGoal] = useState("");
  const [sourceKind, setSourceKind] = useState("file");
  const [doc, setDoc] = useState(null);
  const [uploading, setUploading] = useState(false);
  const [days, setDays] = useState(5);
  const [hours, setHours] = useState(2);
  const [output, setOutput] = useState("both");
  const [quizType, setQuizType] = useState("mcq");
  const [count, setCount] = useState(10);

  // ---- run state ----
  const [stage, setStage] = useState("setup"); // setup | running | result | quiz | graded | replan-setup
  const [live, setLive] = useState({ active: null, visited: new Set(), feed: [] });
  const [result, setResult] = useState(null);
  const [quizResults, setQuizResults] = useState(null);
  const [revision, setRevision] = useState(null); // plan built from weak topics (evaluate)
  const [view, setView] = useState("notes");
  const [revDays, setRevDays] = useState(3);
  const [revHours, setRevHours] = useState(2);

  const usesDoc = mode === "plan" || sourceKind === "file";
  const sourceName = usesDoc && doc ? doc.filename : goal.trim();

  async function handleUpload(file) {
    setUploading(true);
    try {
      setDoc(await uploadNotes(file, "lecture"));
    } catch (err) {
      notify(err.message);
    } finally {
      setUploading(false);
    }
  }

  async function run(path, body) {
    setStage("running");
    setLive({ active: "user", visited: new Set(), feed: [] });
    let final = null;
    try {
      await streamPost(path, body, (evt) => {
        if (evt.event === "active") {
          setLive((l) => ({ ...l, active: evt.agent, visited: new Set([...l.visited, "user", ...(l.active && l.active !== evt.agent ? [l.active] : [])]) }));
        } else if (evt.event === "step") {
          setLive((l) => ({ ...l, visited: new Set([...l.visited, evt.agent]), feed: [...l.feed, ...evt.new_trace.map(friendly)] }));
        } else if (evt.event === "done") {
          final = evt.state;
        } else if (evt.event === "error") {
          throw new Error(evt.detail);
        }
      });
      if (!final) throw new Error("The agents stopped without a result.");
      if (final.status === "failed") throw new Error(final.error || "The agents could not complete this request.");
      return final;
    } catch (err) {
      notify(err.message || "Request failed. Is the backend running?");
      return null;
    }
  }

  // ---- step 1: start ----
  async function start(e) {
    e.preventDefault();
    if (mode === "plan" && !goal.trim() && !doc) return notify("Describe your goal or upload a lecture.");
    if (mode !== "plan" && !sourceName) return notify(sourceKind === "file" ? "Upload a lecture first." : "Type a topic first.");

    const what = mode === "evaluate" ? "Quiz me on" : output === "summary" ? "Study notes for" : output === "quiz" ? "Practice quiz on" : "Study notes and a quiz on";
    const body = {
      task_mode: mode,
      goal: mode === "plan" ? goal.trim() || `Study plan for ${doc.filename}` : `${what} ${sourceName}`,
      subject: mode === "plan" ? "" : sourceName,
      document_id: usesDoc && doc ? doc.document_id : null,
      days,
      daily_hours: hours,
      content_output: mode === "evaluate" ? "quiz" : output,
      quiz_type: quizType,
      num_questions: count,
    };
    const state = await run("/api/run-goal/stream", body);
    if (!state) return setStage("setup");
    setResult(state);
    setView(state.study_summary ? "notes" : "quiz");
    setStage(mode === "evaluate" ? "quiz" : "result");
  }

  // ---- quiz submit (content + evaluate) ----
  async function submitQuiz(answers) {
    const state = await run("/api/submit-quiz/stream", {
      goal: result.goal,
      task_mode: mode,
      subject: result.subject || sourceName,
      quiz: result.quiz,
      quiz_answers: answers,
      document_id: result.document_id ?? null,
    });
    if (!state) return setStage(mode === "evaluate" ? "quiz" : "result");
    setQuizResults(state.quiz_results);
    setResult((r) => ({ ...r, trace: [...(r.trace || []), ...(state.trace || [])] }));
    setStage(mode === "evaluate" ? "graded" : "result");
  }

  // ---- evaluate: weak topics -> Planner ----
  async function buildRevisionPlan() {
    const state = await run("/api/run-goal/stream", {
      task_mode: "plan",
      goal: `Revision plan for ${result.subject || sourceName}`,
      document_id: result.document_id ?? null,
      days: revDays,
      daily_hours: revHours,
      focus_topics: quizResults.weak_topics,
    });
    if (!state) return setStage("graded");
    setRevision(state);
    setResult((r) => ({ ...r, trace: [...(r.trace || []), ...(state.trace || [])] }));
    setStage("revision");
  }

  async function downloadPdf(plan, focusTopics) {
    try {
      downloadBlob(await downloadPlanPdf(plan, focusTopics), "study_plan.pdf");
    } catch (err) {
      notify(err.message);
    }
  }

  function restart() {
    setStage("setup");
    setResult(null);
    setQuizResults(null);
    setRevision(null);
  }

  // ---- stepper position ----
  const stepIndex = (() => {
    if (mode === "plan") return stage === "setup" ? 0 : stage === "running" ? 1 : 3;
    if (mode === "content") return stage === "setup" ? 0 : stage === "running" && !result ? 1 : 2;
    // evaluate
    if (stage === "setup" || (stage === "running" && !result)) return 0;
    if (stage === "quiz" || (stage === "running" && !quizResults)) return 1;
    if (stage === "graded") return quizResults?.weak_topics?.length ? 2 : 4;
    if (stage === "running" && !revision) return 3;
    return 4;
  })();

  const relevant = new Set(mode === "plan" ? ["planner"] : mode === "content" ? ["content", "evaluator"] : ["content", "evaluator", "planner"]);

  return (
    <div className="page" style={style}>
      <button type="button" className="back-link" onClick={onBack}>
        <Icon name="arrowLeft" size={16} /> All tasks
      </button>

      <header className="task-head">
        <span className="ticon"><Icon name={AGENT_META[task.agent].icon} size={24} /></span>
        <div>
          <h1>{task.title}</h1>
          <p>{AGENT_LABEL[task.agent]}</p>
        </div>
      </header>

      <Stepper steps={task.steps} current={stepIndex} />

      {stage === "setup" && (
        <form className="card form" onSubmit={start}>
          {mode === "plan" ? (
            <>
              <div className="field">
                <label htmlFor="goal">What are you preparing for?</label>
                <textarea id="goal" className="textarea" placeholder="e.g. Machine Learning final exam" value={goal} onChange={(e) => setGoal(e.target.value)} maxLength={500} />
              </div>
              <div className="field">
                <span className="label">Lecture notes <span className="opt">(optional)</span></span>
                <FileDrop doc={doc} uploading={uploading} onUpload={handleUpload} onClear={() => setDoc(null)} />
              </div>
              <div className="row">
                <div className="field">
                  <span className="label">Days</span>
                  <Counter value={days} onChange={setDays} min={1} max={30} label="days" />
                </div>
                <div className="field">
                  <span className="label">Hours per day</span>
                  <Counter value={hours} onChange={setHours} min={0.5} max={8} step={0.5} unit="h" label="hours" />
                </div>
              </div>
            </>
          ) : (
            <>
              <div className="field">
                <span className="label">Source</span>
                <Segmented
                  label="Source"
                  value={sourceKind}
                  onChange={setSourceKind}
                  options={[{ value: "file", label: "Upload lecture", icon: "upload" }, { value: "topic", label: "Type a topic", icon: "type" }]}
                />
                {sourceKind === "file" ? (
                  <FileDrop doc={doc} uploading={uploading} onUpload={handleUpload} onClear={() => setDoc(null)} />
                ) : (
                  <input className="input" placeholder="e.g. Neural networks and backpropagation" value={goal} onChange={(e) => setGoal(e.target.value)} maxLength={300} aria-label="Topic" />
                )}
              </div>

              {mode === "content" && (
                <div className="field">
                  <span className="label">What do you need?</span>
                  <Segmented
                    label="Output"
                    value={output}
                    onChange={setOutput}
                    options={[{ value: "summary", label: "Notes" }, { value: "quiz", label: "Quiz" }, { value: "both", label: "Notes + quiz" }]}
                  />
                </div>
              )}

              {(mode === "evaluate" || output !== "summary") && (
                <div className="row">
                  <div className="field">
                    <span className="label">Question type</span>
                    <Segmented
                      label="Question type"
                      value={quizType}
                      onChange={setQuizType}
                      options={[{ value: "mcq", label: "Multiple choice" }, { value: "short", label: "Short answer" }]}
                    />
                  </div>
                  <div className="field">
                    <span className="label">Number of questions</span>
                    <div className="inline">
                      <Counter value={count} onChange={setCount} min={1} max={25} label="questions" />
                      <div className="presets">
                        {[5, 10, 15, 20].map((n) => (
                          <button type="button" key={n} className={`preset ${count === n ? "on" : ""}`} onClick={() => setCount(n)}>{n}</button>
                        ))}
                      </div>
                    </div>
                  </div>
                </div>
              )}
            </>
          )}

          <div className="form-actions">
            <button type="submit" className="btn primary lg" disabled={uploading}>
              {mode === "plan" ? "Create plan" : mode === "evaluate" ? "Start quiz" : "Prepare material"} <Icon name="arrowRight" size={18} />
            </button>
          </div>
        </form>
      )}

      {stage === "running" && (
        <section className="card running" aria-live="polite">
          <Pipeline active={live.active} visited={live.visited} relevant={relevant} />
          <h2>{NOW_TEXT[live.active] || "Sending your request"}</h2>
          <p className="now"><span className="spinner" style={{ width: 14, height: 14, verticalAlign: -2 }} /> This usually takes 10–40 seconds</p>
          {live.feed.length > 0 && (
            <ul className="feed">
              {live.feed.slice(-5).map((f, i) => <li key={`${live.feed.length}-${i}`}><Icon name="check" size={15} strokeWidth={2.4} />{f}</li>)}
            </ul>
          )}
        </section>
      )}

      {/* ---- plan ---- */}
      {mode === "plan" && stage === "result" && result?.plan?.days && (
        <PlanResult plan={result.plan} onDownload={() => downloadPdf(result.plan)} />
      )}

      {/* ---- content ---- */}
      {mode === "content" && stage === "result" && result && (
        <>
          {result.study_summary && result.quiz?.length > 0 && (
            <div className="tabs">
              <Segmented label="View" value={view} onChange={setView} options={[{ value: "notes", label: "Notes", icon: "content" }, { value: "quiz", label: `Quiz · ${result.quiz.length}`, icon: "evaluator" }]} />
            </div>
          )}
          {view === "notes" && result.study_summary && (
            <>
              <section className="card">
                <div className="card-title">
                  <h2>{result.subject}</h2>
                  <button type="button" className="btn secondary" onClick={() => downloadBlob(new Blob([result.study_summary], { type: "text/markdown" }), "study_notes.md")}>
                    <Icon name="download" size={16} /> Download
                  </button>
                </div>
                <Markdown text={result.study_summary} />
              </section>
              {result.resources?.length > 0 && (
                <section className="card">
                  <div className="card-title"><h2>Further reading</h2></div>
                  <ul className="sources">
                    {result.resources.map((r) => (
                      <li key={r.url}><a href={r.url} target="_blank" rel="noreferrer"><Icon name="link" size={16} /><span>{r.title || r.url}</span><Icon name="arrowRight" size={14} /></a></li>
                    ))}
                  </ul>
                </section>
              )}
            </>
          )}
          {view === "quiz" && result.quiz?.length > 0 && (quizResults ? <QuizResults results={quizResults} /> : <QuizRunner quiz={result.quiz} onSubmit={submitQuiz} />)}
        </>
      )}

      {/* ---- evaluate ---- */}
      {mode === "evaluate" && stage === "quiz" && result?.quiz && <QuizRunner quiz={result.quiz} onSubmit={submitQuiz} />}
      {mode === "evaluate" && stage === "graded" && quizResults && (
        <QuizResults results={quizResults}>
          {quizResults.weak_topics.length > 0 && (
            <section className="card" style={agentStyle("planner")}>
              <div className="card-title"><h2>Turn weak topics into a revision plan</h2></div>
              <div className="approve">
                <div className="row">
                  <div className="field"><span className="label">Days</span><Counter value={revDays} onChange={setRevDays} min={1} max={14} label="days" /></div>
                  <div className="field"><span className="label">Hours per day</span><Counter value={revHours} onChange={setRevHours} min={0.5} max={8} step={0.5} unit="h" label="hours" /></div>
                </div>
                <button type="button" className="btn primary" onClick={buildRevisionPlan}>
                  <Icon name="planner" size={18} /> Build plan
                </button>
              </div>
            </section>
          )}
        </QuizResults>
      )}
      {mode === "evaluate" && stage === "revision" && revision?.plan?.days && (
        <div style={agentStyle("planner")}>
          <PlanResult plan={revision.plan} focusTopics={quizResults?.weak_topics} onDownload={() => downloadPdf(revision.plan, quizResults?.weak_topics)} />
        </div>
      )}

      {stage !== "setup" && stage !== "running" && (
        <>
          <AgentLog trace={result?.trace} />
          <div className="form-actions" style={{ marginTop: 24, justifyContent: "center" }}>
            <button type="button" className="btn secondary" onClick={restart}><Icon name="refresh" size={16} /> Start over</button>
          </div>
        </>
      )}
    </div>
  );
}
