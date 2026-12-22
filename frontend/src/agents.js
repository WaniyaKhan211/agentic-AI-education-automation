// One entry per specialised agent, plus the three tasks the user can choose.
export const AGENT_META = {
  router: { name: "Router", sub: "Supervisor", icon: "router", color: "var(--router)", soft: "var(--router-soft)" },
  planner: { name: "Planner", sub: "Plan & schedule", icon: "planner", color: "var(--planner)", soft: "var(--planner-soft)" },
  content: { name: "Content", sub: "Notes & quizzes", icon: "content", color: "var(--content)", soft: "var(--content-soft)" },
  evaluator: { name: "Evaluator", sub: "Scores & gaps", icon: "evaluator", color: "var(--evaluator)", soft: "var(--evaluator-soft)" },
  memory: { name: "Supabase", sub: "Memory", icon: "database", color: "var(--memory)", soft: "var(--memory-soft)" },
  user: { name: "You", sub: "Goal & notes", icon: "user", color: "var(--brand)", soft: "var(--brand-soft)" },
};

export const TASKS = {
  plan: {
    agent: "planner",
    title: "Plan & schedule",
    blurb: "A day-by-day study plan that fits your time, ready to download as PDF.",
    steps: ["Your goal", "Planning", "Your plan"],
  },
  content: {
    agent: "content",
    title: "Study content",
    blurb: "Read your lecture or a topic and get clear notes, a quiz, or both.",
    steps: ["Source", "Preparing", "Study material"],
  },
  evaluate: {
    agent: "evaluator",
    title: "Test yourself",
    blurb: "Take a quiz, see your score and turn weak topics into a plan.",
    steps: ["Set up", "Take quiz", "Results", "Revision plan"],
  },
};

export function agentStyle(id) {
  const m = AGENT_META[id] || AGENT_META.user;
  return { "--c": m.color, "--soft": m.soft };
}
