"""MLflow run tracking for multi-agent workflow executions (MLOps - Tasks 6 & 7).

Every workflow run (study goal or quiz evaluation) is logged as one MLflow run with:
- params:  workflow type, task mode, constraints, LLM / embedding / agent-config versions
- metrics: duration, steps, retries, success flag, router accuracy, per-agent latency,
           output sizes and quiz score
- artifacts: the full agent trace and routing log (JSON)

Tracking is strictly non-fatal: if MLflow is disabled, missing or errors, the
application keeps working and only a warning is logged. Goal text is truncated
and no API keys or secrets are ever logged.
"""

from __future__ import annotations

import os
from typing import Any

from backend.config import config
from backend.logging_config import logger

os.environ.setdefault("MLFLOW_DISABLE_AGENT_HINT", "1")

_initialized = False


def _get_mlflow():
    """Import and configure MLflow once; return None if unavailable/disabled."""
    global _initialized
    if not config.mlflow_enabled:
        return None
    try:
        import mlflow  # imported lazily: heavy package
    except ImportError:
        logger.warning("MLflow not installed; run tracking disabled.")
        return None
    if not _initialized:
        mlflow.set_tracking_uri(config.mlflow_tracking_uri)
        mlflow.set_experiment(config.mlflow_experiment)
        _initialized = True
    return mlflow


def summarize_run(final_state: dict[str, Any], agent_timings: dict[str, list[float]]) -> dict[str, float]:
    """Compute workflow metrics from the final state (also returned to the UI)."""
    route_log = final_state.get("route_log", []) or []
    decisions = [r for r in route_log if r.get("llm_choice") != "fail"]
    agreed = sum(1 for r in decisions if not r.get("corrected"))
    metrics: dict[str, float] = {
        "steps": float(final_state.get("step_count", 0)),
        "retries": float(final_state.get("retries", 0)),
        "success": 1.0 if final_state.get("status") == "completed" else 0.0,
        "router_decisions": float(len(route_log)),
        "router_accuracy": round(agreed / len(decisions), 4) if decisions else 1.0,
        "router_corrections": float(len(decisions) - agreed),
        "plan_days": float(len((final_state.get("plan") or {}).get("days", []))),
        "quiz_questions": float(len(final_state.get("quiz") or [])),
        "resources": float(len(final_state.get("resources") or [])),
    }
    results = final_state.get("quiz_results") or {}
    if results:
        metrics["quiz_score"] = float(results.get("score_percent", 0.0))
        metrics["weak_topics"] = float(len(results.get("weak_topics", [])))
    for agent, durations in agent_timings.items():
        metrics[f"{agent}_calls"] = float(len(durations))
        metrics[f"{agent}_seconds"] = round(sum(durations), 3)
    return metrics


def log_workflow_run(
    workflow: str,
    params: dict[str, Any],
    final_state: dict[str, Any],
    metrics: dict[str, float],
    duration_s: float,
) -> str | None:
    """Log one workflow execution to MLflow. Returns the run id, or None on failure."""
    mlflow = _get_mlflow()
    if mlflow is None:
        return None
    try:
        with mlflow.start_run(run_name=f"{workflow}-{params.get('task_mode', 'plan')}") as run:
            mlflow.set_tags(
                {
                    "workflow": workflow,
                    "status": final_state.get("status", "unknown"),
                    "app_version": config.app_version,
                }
            )
            mlflow.log_params(
                {
                    **{k: str(v)[:250] for k, v in params.items()},
                    "llm_model": config.gemini_model,
                    "embedding_model": config.embedding_model,
                    "agent_config_version": config.agent_config_version,
                    "max_agent_steps": config.max_agent_steps,
                    "max_tool_retries": config.max_tool_retries,
                }
            )
            mlflow.log_metrics({**metrics, "duration_seconds": round(duration_s, 3)})
            mlflow.log_dict(
                {
                    "trace": final_state.get("trace", []),
                    "route_log": final_state.get("route_log", []),
                    "error": final_state.get("error", ""),
                },
                "agent_trace.json",
            )
            return run.info.run_id
    except Exception as exc:  # never break the app because of tracking
        logger.warning("MLflow logging failed (non-fatal): %s", exc)
        return None
