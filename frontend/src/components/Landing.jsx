import { useEffect, useState } from "react";
import { AGENT_META } from "../agents.js";
import Icon from "./Icon.jsx";
import Pipeline from "./Pipeline.jsx";

// Loops through the proposal workflow so the diagram shows how a request travels.
const DEMO = ["user", "router", "planner", "router", "content", "router", "evaluator", "router"];

export default function Landing({ onStart }) {
  const [tick, setTick] = useState(0);
  useEffect(() => {
    const t = setInterval(() => setTick((n) => (n + 1) % DEMO.length), 1300);
    return () => clearInterval(t);
  }, []);
  const visited = new Set(DEMO.slice(0, tick));

  return (
    <div className="page">
      <section className="hero">
        <div>
          <span className="eyebrow"><Icon name="spark" size={14} /> Multi-agent study assistant</span>
          <h1>Plan, learn and <em>test yourself</em> in one place.</h1>
          <p className="lead">Three AI agents turn your goal or lecture notes into a study plan, clear notes and quizzes that adapt to you.</p>
          <div className="hero-actions">
            <button type="button" className="btn primary lg" onClick={onStart}>
              Get started <Icon name="arrowRight" size={18} />
            </button>
          </div>
          <div className="agent-chips">
            {["planner", "content", "evaluator"].map((id) => (
              <span className="agent-chip" key={id}>
                <i style={{ background: AGENT_META[id].color }} /> {AGENT_META[id].sub}
              </span>
            ))}
          </div>
        </div>
        <div className="hero-art" aria-hidden="true">
          <Pipeline active={DEMO[tick]} visited={visited} />
        </div>
      </section>
    </div>
  );
}
