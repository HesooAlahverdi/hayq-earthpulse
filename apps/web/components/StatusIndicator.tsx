import type { HealthResponse, ReadyResponse } from "@/lib/types";

type StatusIndicatorProps = {
  health: HealthResponse | null;
  ready: ReadyResponse | null;
};

export default function StatusIndicator({ health, ready }: StatusIndicatorProps) {
  const apiOk = health?.status === "ok";
  const dbOk = ready?.status === "ready";

  return (
    <section className="status-indicator" aria-label="Backend status">
      <h2>Status</h2>
      <div className="status-row">
        <span className={`status-dot ${apiOk ? "status-ok" : "status-down"}`} aria-hidden="true" />
        <span>API {apiOk ? "online" : "unreachable"}</span>
      </div>
      <div className="status-row">
        <span className={`status-dot ${dbOk ? "status-ok" : "status-down"}`} aria-hidden="true" />
        <span>Database {dbOk ? "ready" : "unreachable"}</span>
      </div>
    </section>
  );
}
