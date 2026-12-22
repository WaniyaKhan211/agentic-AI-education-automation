import { useCallback, useEffect, useState } from "react";
import { getHealth, getHistory } from "./api.js";
import ChooseTask from "./components/ChooseTask.jsx";
import Icon from "./components/Icon.jsx";
import Landing from "./components/Landing.jsx";
import ProgressView from "./components/ProgressView.jsx";
import TaskFlow from "./components/TaskFlow.jsx";

// Pages: landing -> choose -> task (plan | content | evaluate). Progress is reachable from the top bar.
export default function App() {
  const [page, setPage] = useState("landing");
  const [mode, setMode] = useState(null);
  const [health, setHealth] = useState(undefined); // undefined = checking, null = offline
  const [toast, setToast] = useState(null);
  const [scrolled, setScrolled] = useState(false);
  const [history, setHistory] = useState(null);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [historyError, setHistoryError] = useState("");

  const notify = useCallback((message, kind = "error") => setToast({ message, kind, id: Date.now() }), []);

  useEffect(() => {
    getHealth().then(setHealth).catch(() => setHealth(null));
    const onScroll = () => setScrolled(window.scrollY > 4);
    window.addEventListener("scroll", onScroll);
    return () => window.removeEventListener("scroll", onScroll);
  }, []);

  useEffect(() => {
    if (!toast) return undefined;
    const t = setTimeout(() => setToast(null), 5000);
    return () => clearTimeout(t);
  }, [toast]);

  useEffect(() => {
    window.scrollTo({ top: 0 });
  }, [page, mode]);

  async function openProgress() {
    setPage("progress");
    setHistoryLoading(true);
    setHistoryError("");
    try {
      setHistory(await getHistory());
    } catch (err) {
      setHistoryError(err.message);
    } finally {
      setHistoryLoading(false);
    }
  }

  return (
    <>
      <header className={`topbar ${scrolled ? "scrolled" : ""}`}>
        <button type="button" className="brand" onClick={() => setPage("landing")}>
          <span className="logo"><Icon name="spark" size={18} /></span>
          <strong>StudyFlow</strong>
        </button>
        <span className="spacer" />
        {page !== "landing" && (
          <button type="button" className={`nav-link ${page === "choose" || page === "task" ? "on" : ""}`} onClick={() => setPage("choose")}>
            Tasks
          </button>
        )}
        <button type="button" className={`nav-link ${page === "progress" ? "on" : ""}`} onClick={openProgress}>
          Progress
        </button>
        <span
          className={`status-dot ${health ? "ok" : health === null ? "down" : ""}`}
          title={health === undefined ? "Connecting…" : health ? "Agents online" : "Backend offline"}
          aria-label={health ? "Agents online" : "Backend offline"}
        />
      </header>

      {health === null && (
        <div className="banner">
          <Icon name="alert" size={18} />
          Can't reach the agents. Start the backend with <code>uvicorn backend.main:app --reload</code> and refresh.
        </div>
      )}

      {page === "landing" && <Landing onStart={() => setPage("choose")} />}
      {page === "choose" && <ChooseTask onBack={() => setPage("landing")} onChoose={(m) => { setMode(m); setPage("task"); }} />}
      {page === "task" && mode && <TaskFlow key={mode} mode={mode} notify={notify} onBack={() => setPage("choose")} />}
      {page === "progress" && (
        <div className="page">
          {historyError ? (
            <div className="card empty-note">{historyError}</div>
          ) : (
            <ProgressView data={history} loading={historyLoading} onRefresh={openProgress} />
          )}
        </div>
      )}

      {toast && (
        <div className={`toast ${toast.kind}`} role="status" key={toast.id}>
          <Icon name={toast.kind === "success" ? "check" : "alert"} size={18} />
          <span>{toast.message}</span>
          <button type="button" className="icon-btn" onClick={() => setToast(null)} aria-label="Dismiss">
            <Icon name="x" size={14} />
          </button>
        </div>
      )}
    </>
  );
}
