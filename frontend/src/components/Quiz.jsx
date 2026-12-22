import { useState } from "react";
import Icon from "./Icon.jsx";

const LETTERS = ["A", "B", "C", "D"];

/** Take the quiz one question at a time, then submit all answers. */
export function QuizRunner({ quiz, onSubmit, submitting }) {
  const [i, setI] = useState(0);
  const [answers, setAnswers] = useState({});
  const q = quiz[i];
  const key = String(q.id);
  const answered = quiz.filter((x) => (answers[String(x.id)] || "").trim()).length;
  const last = i === quiz.length - 1;
  const set = (v) => setAnswers((a) => ({ ...a, [key]: v }));

  return (
    <section className="card">
      <div className="quiz-top">
        <span>Question {i + 1} of {quiz.length}</span>
        <span>{answered} answered</span>
      </div>
      <div className="progress-bar"><span style={{ width: `${((i + 1) / quiz.length) * 100}%` }} /></div>

      <span className="q-topic">{q.topic}</span>
      <h2 className="q-text">{q.question}</h2>

      {q.type === "short" ? (
        <textarea
          className="textarea"
          rows={4}
          placeholder="Write your answer in 1–3 sentences"
          value={answers[key] || ""}
          onChange={(e) => set(e.target.value)}
          aria-label="Your answer"
        />
      ) : (
        <div className="options" role="radiogroup">
          {q.options.map((opt, idx) => (
            <button
              type="button"
              key={idx}
              role="radio"
              aria-checked={answers[key] === opt}
              className={`option ${answers[key] === opt ? "on" : ""}`}
              onClick={() => set(opt)}
            >
              <span className="letter">{LETTERS[idx]}</span>
              {opt}
            </button>
          ))}
        </div>
      )}

      <div className="quiz-nav">
        <button type="button" className="btn ghost" onClick={() => setI(i - 1)} disabled={i === 0}>
          <Icon name="arrowLeft" size={16} /> Back
        </button>
        <div className="dots">
          {quiz.map((x, idx) => (
            <button
              type="button"
              key={x.id}
              aria-label={`Go to question ${idx + 1}`}
              className={`${idx === i ? "current" : ""} ${(answers[String(x.id)] || "").trim() ? "answered" : ""}`}
              onClick={() => setI(idx)}
            />
          ))}
        </div>
        {last ? (
          <button type="button" className="btn primary" onClick={() => onSubmit(answers)} disabled={submitting || answered === 0}>
            {submitting ? <span className="spinner" /> : <Icon name="check" size={16} />} Submit
          </button>
        ) : (
          <button type="button" className="btn secondary" onClick={() => setI(i + 1)}>
            Next <Icon name="arrowRight" size={16} />
          </button>
        )}
      </div>
    </section>
  );
}

/** Score and right/wrong first; correct answers only after "Reveal answers". */
export function QuizResults({ results, children }) {
  const [revealed, setRevealed] = useState(false);
  const pct = Math.round(results.score_percent);
  const ring = pct >= 80 ? "var(--good)" : pct >= 50 ? "var(--evaluator)" : "var(--bad)";
  const headline = pct >= 80 ? "Great work!" : pct >= 50 ? "Good effort" : "Keep practising";

  return (
    <>
      <section className="card">
        <div className="score">
          <div className="ring" style={{ "--p": pct, "--ring": ring }}>
            <div><strong>{pct}%</strong><span>{results.correct_count}/{results.total_questions} correct</span></div>
          </div>
          <div>
            <h2>{headline}</h2>
            <p>{results.weak_topics.length ? "Topics to review:" : "No weak topics — you know this material."}</p>
            {results.weak_topics.length > 0 && (
              <div className="weak">{results.weak_topics.map((t) => <span key={t}>{t}</span>)}</div>
            )}
          </div>
        </div>
      </section>

      {children}

      <div className="reveal-bar">
        <h3>Your answers</h3>
        <button type="button" className="btn secondary" onClick={() => setRevealed((r) => !r)} aria-expanded={revealed}>
          <Icon name={revealed ? "eyeOff" : "eye"} size={16} /> {revealed ? "Hide answers" : "Reveal answers"}
        </button>
      </div>
      <ul className="review">
        {results.breakdown.map((b, idx) => (
          <li key={b.id}>
            <div className="rq">
              <span className={`mark ${b.is_correct ? "ok" : "no"}`}>
                <Icon name={b.is_correct ? "check" : "x"} size={14} strokeWidth={2.6} />
              </span>
              <strong>{idx + 1}. {b.question}</strong>
            </div>
            <div className="detail">
              <div><b>Your answer</b>{b.selected || <em className="muted">No answer</em>}</div>
              {revealed && (
                <>
                  <div className="right"><b>Correct answer</b>{b.correct_answer}</div>
                  {(b.feedback || b.explanation) && (
                    <div><b>Why</b>{b.feedback ? `${b.feedback} ` : ""}{b.explanation}</div>
                  )}
                </>
              )}
            </div>
          </li>
        ))}
      </ul>
    </>
  );
}
