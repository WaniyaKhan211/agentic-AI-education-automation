import { AGENT_META, TASKS, agentStyle } from "../agents.js";
import Icon from "./Icon.jsx";

export default function ChooseTask({ onChoose, onBack }) {
  return (
    <div className="page">
      <button type="button" className="back-link" onClick={onBack}>
        <Icon name="arrowLeft" size={16} /> Home
      </button>
      <header className="page-head">
        <h1>What would you like to do?</h1>
      </header>
      <div className="choices">
        {Object.entries(TASKS).map(([id, t]) => (
          <button type="button" key={id} className="choice" style={agentStyle(t.agent)} onClick={() => onChoose(id)}>
            <span className="cicon"><Icon name={AGENT_META[t.agent].icon} size={26} /></span>
            <h2>{t.title}</h2>
            <p>{t.blurb}</p>
            <span className="go">Start <Icon name="arrowRight" size={16} /></span>
          </button>
        ))}
      </div>
    </div>
  );
}
