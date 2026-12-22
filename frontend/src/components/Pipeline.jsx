import { AGENT_META, agentStyle } from "../agents.js";
import Icon from "./Icon.jsx";

// Node positions in a 100 x 62 box (see .pipeline aspect-ratio). Mirrors the
// proposal's workflow: You -> Router (supervisor) -> specialised agents, with
// Supabase memory shared underneath.
const NODES = {
  user: [11, 31],
  router: [42, 31],
  planner: [84, 9],
  content: [84, 31],
  evaluator: [84, 53],
  memory: [42, 55],
};
const EDGES = [
  ["user", "router"],
  ["router", "planner"],
  ["router", "content"],
  ["router", "evaluator"],
  ["router", "memory", "mem"],
];

/**
 * active:   node id currently working (or null)
 * visited:  Set of node ids that already ran
 * relevant: Set of agent ids used by this task (others are dimmed); null = all
 */
export default function Pipeline({ active = null, visited = new Set(), relevant = null }) {
  const isDim = (id) => relevant && ["planner", "content", "evaluator"].includes(id) && !relevant.has(id);
  const working = ["planner", "content", "evaluator"].includes(active);
  const edgeOn = ([a, b]) =>
    (a === "router" && b === active) || // router hands work to the active agent
    (a === "user" && active === "router") || // request arrives at the router
    (b === "memory" && working); // agents read/write memory while working

  return (
    <div className="pipeline" role="img" aria-label="Agent workflow: You, Router, Planner, Content, Evaluator and Supabase memory">
      <svg viewBox="0 0 100 62" preserveAspectRatio="none">
        {EDGES.map((e) => {
          const [a, b, kind] = e;
          const [x1, y1] = NODES[a];
          const [x2, y2] = NODES[b];
          const mid = (x1 + x2) / 2;
          const d = y1 === y2 || kind ? `M${x1} ${y1} L${x2} ${y2}` : `M${x1} ${y1} C${mid} ${y1} ${mid} ${y2} ${x2} ${y2}`;
          const target = b === "memory" ? active : b;
          return (
            <path
              key={`${a}-${b}`}
              d={d}
              className={`edge ${kind || ""} ${edgeOn(e) ? "on" : ""}`}
              style={{ "--c": AGENT_META[target]?.color }}
              opacity={isDim(b) ? 0.35 : 1}
            />
          );
        })}
      </svg>
      {Object.entries(NODES).map(([id, [x, y]]) => {
        const m = AGENT_META[id];
        const state = active === id ? "active" : visited.has(id) ? "done" : isDim(id) ? "dim" : "";
        return (
          <div key={id} className={`pnode ${state}`} style={{ left: `${x}%`, top: `${(y / 62) * 100}%`, ...agentStyle(id) }}>
            <span className="pic">
              <Icon name={visited.has(id) && active !== id && id !== "memory" ? "check" : m.icon} size={15} strokeWidth={2} />
            </span>
            <span>
              {m.name}
              <small>{m.sub}</small>
            </span>
          </div>
        );
      })}
    </div>
  );
}
