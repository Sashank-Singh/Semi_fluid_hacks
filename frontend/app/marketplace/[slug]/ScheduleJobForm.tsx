"use client";

import { useState } from "react";

const API_BASE = process.env.NEXT_PUBLIC_API_BASE ?? "http://localhost:8000";

type ScheduleJobFormProps = {
  selectedGpu?: { name: string; price_per_hour: number } | null;
};

export function ScheduleJobForm({ selectedGpu }: ScheduleJobFormProps) {
  const [startTime, setStartTime] = useState<string>(new Date().toISOString());
  const [hours, setHours] = useState<string>("100");
  const [notes, setNotes] = useState<string>("");
  const [status, setStatus] = useState<string>("");

  const handleSchedule = async () => {
    try {
      const res = await fetch(`${API_BASE}/jobs`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          listing_name: selectedGpu?.name || "Unknown GPU",
          start_time: startTime,
          hours: Math.max(Number(hours) || 0, 0.1),
          notes: notes || undefined,
        }),
      });
      if (!res.ok) throw new Error("Job scheduling failed");
      const data = await res.json();
      setStatus(`${data.job_id}: ${data.status.toUpperCase()} ${data.hours}h starting ${data.start_time}`);
    } catch (err) {
      console.error(err);
      setStatus("Scheduling failed – ensure backend is running");
    }
  };

  return (
    <div style={{ display: "flex", flexDirection: "column", gap: "0.75rem" }}>
      <label style={{ fontSize: "0.9rem" }}>
        Start time (ISO)
        <input
          type="datetime-local"
          value={startTime.slice(0, 16)}
          onChange={(e) => {
            const value = e.target.value;
            setStartTime(value ? new Date(value).toISOString() : new Date().toISOString());
          }}
          style={{
            marginLeft: "0.5rem",
            background: "var(--surface-alt)",
            border: "1px solid var(--border)",
            borderRadius: "0.6rem",
            color: "var(--text)",
            padding: "0.4rem 0.6rem",
          }}
        />
      </label>
      <label style={{ fontSize: "0.9rem" }}>
        Hours
        <input
          type="number"
          min="0.1"
          step="0.1"
          value={hours}
          onChange={(e) => setHours(e.target.value)}
          style={{
            marginLeft: "0.5rem",
            background: "var(--surface-alt)",
            border: "1px solid var(--border)",
            borderRadius: "0.6rem",
            color: "var(--text)",
            padding: "0.4rem 0.6rem",
          }}
        />
      </label>
      <label style={{ fontSize: "0.9rem" }}>
        Notes
        <textarea
          value={notes}
          onChange={(e) => setNotes(e.target.value)}
          rows={3}
          style={{
            width: "100%",
            marginTop: "0.4rem",
            background: "var(--surface-alt)",
            border: "1px solid var(--border)",
            borderRadius: "0.6rem",
            color: "var(--text)",
            padding: "0.4rem 0.6rem",
          }}
          placeholder="Optional instructions"
        />
      </label>
      <button
        onClick={handleSchedule}
        style={{
          padding: "0.6rem 1.2rem",
          borderRadius: "0.8rem",
          border: "1px solid var(--border)",
          background: "var(--surface-alt)",
          color: "var(--text)",
          fontWeight: 600,
          cursor: "pointer",
        }}
      >
        Schedule job
      </button>
      {status && <p style={{ fontSize: "0.9rem", color: "var(--muted)" }}>{status}</p>}
    </div>
  );
}
              <span className="pill muted-pill">Every {status?.poll_seconds ?? 5}s</span>
            </div>
          </div>
          <div className="market-switcher">
            {status?.market_snapshots.map((snapshot) => (
              <button
                key={`${snapshot.sku}-${snapshot.region}`}
                className={`market-button ${
                  selectedMarket?.sku === snapshot.sku && selectedMarket?.region === snapshot.region
                    ? "is-active"
                    : ""
                }`}
                type="button"
                onClick={() => setSelectedMarket({ sku: snapshot.sku, region: snapshot.region })}
              >
                <span>{snapshot.sku}</span>
                <small>{snapshot.region}</small>
              </button>
            ))}
          </div>
          <div className="chart-meta-grid">
            <div className="stat-strip">
              <span className="muted">Active rules</span>
              <strong>{selectedMarketSnapshot?.active_rule_count ?? 0}</strong>
            </div>
            <div className="stat-strip">
              <span className="muted">Armed jobs</span>
              <strong>{selectedMarketSnapshot?.armed_job_count ?? 0}</strong>
            </div>
            <div className="stat-strip">
              <span className="muted">Quote age</span>
              <strong>{selectedMarketSnapshot?.quote_age_seconds ?? 0}s</strong>
            </div>
          </div>
          <div className="chart-height">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={priceFeed} margin={{ top: 12, right: 12, left: -18, bottom: 0 }}>
                <defs>
                  <linearGradient id="marketGradient" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="0%" stopColor="#f5f5f5" stopOpacity={0.35} />
                    <stop offset="100%" stopColor="#f5f5f5" stopOpacity={0.03} />
                  </linearGradient>
                </defs>
                <CartesianGrid stroke="rgba(255,255,255,0.06)" vertical={false} />
                <XAxis
                  dataKey="timestamp"
                  tickFormatter={formatTimestamp}
                  stroke="#4d4d4d"
                  tick={{ fill: "#8a8a8a", fontSize: 12 }}
                />
                <YAxis
                  stroke="#4d4d4d"
                  tick={{ fill: "#8a8a8a", fontSize: 12 }}
                  domain={["dataMin - 0.2", "dataMax + 0.2"]}
                />
                <Tooltip
                  labelFormatter={(value) => `Time ${formatTimestamp(Number(value))}`}
                  formatter={(value) => [`$${Number(value).toFixed(2)}/hr`, "Spot"]}
                  contentStyle={{
                    background: "#090909",
                    border: "1px solid rgba(255,255,255,0.08)",
                    borderRadius: "16px",
                    color: "#f5f5f5",
                  }}
                />
                <Area
                  type="monotone"
                  dataKey="price"
                  stroke="#f5f5f5"
                  fill="url(#marketGradient)"
                  strokeWidth={2.75}
                />
              </AreaChart>
            </ResponsiveContainer>
          </div>
          <div className="selected-market-jobs">
            {selectedMarketJobs.map((job) => (
              <div className="mini-card" key={job.id}>
                <div>
                  <p className="mini-title">{job.name}</p>
                  <p className="muted">
                    {job.workload_type} · {job.estimated_gpu_hours} GPUh
                  </p>
                </div>
                <strong>{formatCurrency(job.current_estimate?.estimated_total_cost_usd)}</strong>
              </div>
            ))}
          </div>
        </article>

        <aside className="panel control-stack">
          <div className="stack-block">
            <div className="stack-header">
              <div>
                <span className="section-title">{editingJobId ? "Edit Workflow" : "New Job"}</span>
                <h2>{editingJobId ? "Job + price stops" : "Create job"}</h2>
              </div>
              {editingJobId && (
                <button className="button ghost" type="button" onClick={resetComposer}>
                  Cancel
                </button>
              )}
            </div>
            <form className="form-grid compact-form" onSubmit={handleJobSubmit}>
              <label className="field">
                <span>Name</span>
                <input
                  value={jobForm.name}
                  onChange={(event) =>
                    setJobForm((current) => ({ ...current, name: event.target.value }))
                  }
                  placeholder="Llama 3 fine-tune sprint"
                  required
                />
              </label>
              <label className="field">
                <span>SKU</span>
                <input
                  value={jobForm.sku}
                  onChange={(event) =>
                    setJobForm((current) => ({ ...current, sku: event.target.value }))
                  }
                  required
                />
              </label>
              <label className="field">
                <span>Region</span>
                <input
                  value={jobForm.region}
                  onChange={(event) =>
                    setJobForm((current) => ({ ...current, region: event.target.value }))
                  }
                  required
                />
              </label>
              <label className="field">
                <span>GPU hours</span>
                <input
                  type="number"
                  min="1"
                  step="0.1"
                  value={jobForm.estimatedGpuHours}
                  onChange={(event) =>
                    setJobForm((current) => ({ ...current, estimatedGpuHours: event.target.value }))
                  }
                  required
                />
              </label>
              <label className="field">
                <span>Max budget</span>
                <input
                  type="number"
                  min="1"
                  step="1"
                  value={jobForm.maxBudgetUsd}
                  onChange={(event) =>
                    setJobForm((current) => ({ ...current, maxBudgetUsd: event.target.value }))
                  }
                  required
                />
              </label>
              <label className="field">
                <span>Deadline</span>
                <input
                  type="datetime-local"
                  value={jobForm.deadlineAt}
                  onChange={(event) =>
                    setJobForm((current) => ({ ...current, deadlineAt: event.target.value }))
                  }
                  required
                />
              </label>

              <div className="field-wide estimate-strip">
                <div className="estimate-strip-header">
                  <span className="section-title">Live estimate</span>
                  <span className="pill muted-pill">{isPreviewing ? "Updating..." : "Live"}</span>
                </div>
                {jobPreview ? (
                  <>
                    <div className="estimate-grid">
                      <div className="estimate-stat">
                        <span className="metric-label">Spot</span>
                        <strong>{formatCompactCurrency(jobPreview.estimate.market_price_per_gpu_hour)}/hr</strong>
                      </div>
                      <div className="estimate-stat">
                        <span className="metric-label">Total</span>
                        <strong>{formatCurrency(jobPreview.estimate.estimated_total_cost_usd)}</strong>
                      </div>
                      <div className="estimate-stat">
                        <span className="metric-label">Budget gap</span>
                        <strong>{formatCurrency(jobPreview.budget_gap_usd)}</strong>
                      </div>
                    </div>
                    <div className="estimate-footer">
                      <p className="muted estimate-copy">
                        Suggested stops: Buy at {formatCurrency(composerSuggestedRule?.buy_target_total_cost)} · Deadline
                        cap {formatCurrency(composerSuggestedRule?.fallback_buy_cap_total_cost)} · Sell if unused{" "}
                        {formatCurrency(composerSuggestedRule?.sell_target_total_cost)}
                      </p>
                      <button className="button ghost tiny" type="button" onClick={loadSuggestedStops}>
                        Use suggested
                      </button>
                    </div>
                  </>
                ) : (
                  <p className="muted estimate-copy">
                    {previewError ?? "Fill in the job essentials to see current cost and suggested stop levels."}
                  </p>
                )}
              </div>

              <div className="field field-wide compact-section">
                <div className="compact-section-header">
                  <div>
                    <span>Price stops</span>
                    <p className="muted field-help">
                      Buy at reserves compute. Deadline cap is the highest total cost we will still accept near the
                      deadline. Sell if unused unwinds idle reserved inventory.
                    </p>
                  </div>
                  <label className="checkbox-field">
                    <input
                      type="checkbox"
                      checked={jobForm.armNow}
                      onChange={(event) =>
                        setJobForm((current) => ({ ...current, armNow: event.target.checked }))
                      }
                    />
                    <span>Arm now</span>
                  </label>
                </div>
                <div className="inline-stop-grid">
                  <label className="field">
                    <span>Buy at</span>
                    <input
                      type="number"
                      min="1"
                      step="1"
                      value={jobForm.buyTargetTotalCost}
                      onChange={(event) =>
                        setJobForm((current) => ({
                          ...current,
                          buyTargetTotalCost: event.target.value,
                        }))
                      }
                      placeholder="Optional"
                    />
                  </label>
                  <label className="field">
                    <span>Deadline cap</span>
                    <input
                      type="number"
                      min="1"
                      step="1"
                      value={jobForm.fallbackBuyCapTotalCost}
                      onChange={(event) =>
                        setJobForm((current) => ({
                          ...current,
                          fallbackBuyCapTotalCost: event.target.value,
                        }))
                      }
                      placeholder="Optional"
                    />
                  </label>
                  <label className="field">
                    <span>Sell if unused</span>
                    <input
                      type="number"
                      min="1"
                      step="1"
                      value={jobForm.sellTargetTotalCost}
                      onChange={(event) =>
                        setJobForm((current) => ({
                          ...current,
                          sellTargetTotalCost: event.target.value,
                        }))
                      }
                      placeholder="Optional"
                    />
                  </label>
                </div>
                <p className="muted field-help">
                  Leave all three stop fields blank to save a normal job without auto-trading.
                  {composerHasStops && !jobForm.armNow ? " The stops will be saved in a paused state." : ""}
                </p>
              </div>

              <details className="field-wide advanced-panel">
                <summary className="advanced-summary">Advanced</summary>
                <div className="advanced-grid">
                  <label className="field">
                    <span>Workload type</span>
                    <input
                      value={jobForm.workloadType}
                      onChange={(event) =>
                        setJobForm((current) => ({ ...current, workloadType: event.target.value }))
                      }
                      required
                    />
                  </label>
                  <label className="field">
                    <span>Runtime hours</span>
                    <input
                      type="number"
                      min="1"
                      step="0.1"
                      value={jobForm.estimatedRuntimeHours}
                      onChange={(event) =>
                        setJobForm((current) => ({
                          ...current,
                          estimatedRuntimeHours: event.target.value,
                        }))
                      }
                      required
                    />
                  </label>
                  <label className="field">
                    <span>Power draw (kW)</span>
                    <input
                      type="number"
                      min="0"
                      step="0.1"
                      value={jobForm.estimatedPowerKw}
                      onChange={(event) =>
                        setJobForm((current) => ({ ...current, estimatedPowerKw: event.target.value }))
                      }
                      required
                    />
                  </label>
                  <label className="field field-wide">
                    <span>Description</span>
                    <textarea
                      rows={2}
                      value={jobForm.description}
                      onChange={(event) =>
                        setJobForm((current) => ({ ...current, description: event.target.value }))
                      }
                    />
                  </label>
                  <label className="field field-wide">
                    <span>Launch payload</span>
                    <textarea
                      rows={5}
                      value={jobForm.launchPayloadText}
                      onChange={(event) =>
                        setJobForm((current) => ({
                          ...current,
                          launchPayloadText: event.target.value,
                        }))
                      }
                      required
                    />
                  </label>
                </div>
              </details>

              <div className="button-row field-wide composer-actions">
                <button className="button" type="submit">
                  {editingJobId ? "Save workflow" : "Create job"}
                </button>
                {(editingJobId || editingRuleId) && (
                  <button className="button ghost" type="button" onClick={resetComposer}>
                    Cancel
                  </button>
                )}
              </div>
            </form>
          </div>
        </aside>
      </section>

      <section className="panel queue-board">
        <div className="stack-header">
          <div>
            <span className="section-title">Job Queue</span>
            <h2>Live scheduling pipeline</h2>
          </div>
          <span className="pill muted-pill">
            {status?.running ? "Backend active" : "Backend idle"}
          </span>
        </div>
        <div className="queue-lanes">
          {queueLanes.map((lane) => (
            <article key={lane.key} className="queue-lane">
              <div className="lane-header">
                <div>
                  <h3>{lane.title}</h3>
                  <p className="muted lane-copy">{lane.description}</p>
                </div>
                <span className="status-chip chip-neutral">{lane.jobs.length}</span>
              </div>
              <div className="lane-body">
                {lane.jobs.length === 0 ? (
                  <p className="empty-inline">{lane.emptyLabel}</p>
                ) : (
                  lane.jobs.map((job) => {
                    const rule = rulesByJobId.get(job.id) ?? null;
                    return (
                      <div key={`${lane.key}-${job.id}`} className="queue-card">
                        <div className="card-topline">
                          <div className="queue-card-head">
                            <span className={`status-chip ${statusClassMap[job.status] ?? "chip-neutral"}`}>
                              {job.status}
                            </span>
                            {rule && (
                              <span className={`status-chip ${statusClassMap[rule.status] ?? "chip-neutral"}`}>
                                {rule.status}
                              </span>
                            )}
                          </div>
                          <button className="button ghost tiny" type="button" onClick={() => beginJobEdit(job)}>
                            Edit
                          </button>
                        </div>
                        <div className="queue-card-main">
                          <strong>{job.name}</strong>
                          <p className="muted">
                            {job.sku}/{job.region} · {job.estimated_gpu_hours} GPUh ·{" "}
                            {formatCompactCurrency(job.current_estimate?.market_price_per_gpu_hour)}/hr
                          </p>
                          <p className="muted">
                            Est. {formatCurrency(job.current_estimate?.estimated_total_cost_usd)} against{" "}
                            {formatCurrency(job.max_budget_usd)}
                          </p>
                        </div>
                        <div className="action-row">
                          {job.status === "SCHEDULED" && (
                            <button
                              className="button ghost tiny"
                              type="button"
                              onClick={() => handleJobStatus(job.id, "RUNNING", "Job moved into the running queue.")}
                            >
                              Start now
                            </button>
                          )}
                          {job.status === "RUNNING" && (
                            <button
                              className="button ghost tiny"
                              type="button"
                              onClick={() => handleJobStatus(job.id, "COMPLETED", "Job marked complete.")}
                            >
                              Complete
                            </button>
                          )}
                          {rule?.status === "ACTIVE" && job.status === "ARMED" && (
                            <button
                              className="button ghost tiny"
                              type="button"
                              onClick={() => handleRuleStatus(rule, "PAUSED")}
                            >
                              Pause
                            </button>
                          )}
                          {rule?.status === "PAUSED" && (
                            <button
                              className="button ghost tiny"
                              type="button"
                              onClick={() => handleRuleStatus(rule, "ACTIVE")}
                            >
                              Resume
                            </button>
                          )}
                          {rule && ["FAILED", "UNWOUND", "EXPIRED"].includes(job.status) && (
                            <button
                              className="button ghost tiny"
                              type="button"
                              onClick={() => handleRuleReset(rule.id)}
                            >
                              Re-arm
                            </button>
                          )}
                        </div>
                      </div>
                    );
                  })
                )}
              </div>
            </article>
          ))}
        </div>
      </section>

      <section className="cards-grid">
        {jobs.map((job) => {
          const rule = rulesByJobId.get(job.id) ?? null;
          return (
            <article className="panel job-card" key={job.id}>
              <div className="card-topline">
                <span className={`status-chip ${statusClassMap[job.status] ?? "chip-neutral"}`}>
                  {job.status}
                </span>
                <button className="button ghost tiny" type="button" onClick={() => beginJobEdit(job)}>
                  Edit
                </button>
              </div>
              <h3>{job.name}</h3>
              <p className="muted card-copy">{job.description ?? "No description"}</p>
              <div className="card-metrics">
                <div>
                  <span className="metric-label">Market</span>
                  <strong>
                    {job.sku} / {job.region}
                  </strong>
                </div>
                <div>
                  <span className="metric-label">Est. total cost</span>
                  <strong>{formatCurrency(job.current_estimate?.estimated_total_cost_usd)}</strong>
                </div>
                <div>
                  <span className="metric-label">Spot now</span>
                  <strong>{formatCompactCurrency(job.current_estimate?.market_price_per_gpu_hour)}/hr</strong>
                </div>
                <div>
                  <span className="metric-label">Budget</span>
                  <strong>{formatCurrency(job.max_budget_usd)}</strong>
                </div>
                <div>
                  <span className="metric-label">Deadline</span>
                  <strong>{formatDate(job.deadline_at)}</strong>
                </div>
              </div>
              <div className="budget-bar">
                <span
                  style={{
                    width: `${Math.min(
                      ((job.current_estimate?.estimated_total_cost_usd ?? 0) / job.max_budget_usd) * 100,
                      100,
                    )}%`,
                  }}
                />
              </div>
              {rule ? (
                <div className="card-rule">
                  <span className={`status-chip ${statusClassMap[rule.status] ?? "chip-neutral"}`}>
                    {rule.status}
                  </span>
                  <p className="muted">
                    Buy {formatCurrency(rule.buy_target_total_cost)} · Fallback{" "}
                    {formatCurrency(rule.fallback_buy_cap_total_cost)}
                    {rule.sell_target_total_cost
                      ? ` · Sell ${formatCurrency(rule.sell_target_total_cost)}`
                      : ""}
                  </p>
                </div>
              ) : (
                <div className="card-rule empty-inline">No trade rule armed yet.</div>
              )}
            </article>
          );
        })}
      </section>

      <section className="grid grid-2-columns">
        <article className="panel">
          <div className="stack-header">
            <div>
              <span className="section-title">Rules</span>
              <h2>Trading book</h2>
            </div>
          </div>
          <div className="table-wrap">
            <table className="table">
              <thead>
                <tr>
                  <th>Job</th>
                  <th>Market</th>
                  <th>Estimate</th>
                  <th>Status</th>
                  <th>Targets</th>
                  <th>Actions</th>
                </tr>
              </thead>
              <tbody>
                {rules.map((rule) => (
                  <tr key={rule.id}>
                    <td>{rule.job_name}</td>
                    <td>
                      {rule.sku}/{rule.region}
                    </td>
                    <td>{formatCurrency(rule.current_estimate?.estimated_total_cost_usd)}</td>
                    <td>
                      <span className={`status-chip ${statusClassMap[rule.status] ?? "chip-neutral"}`}>
                        {rule.status}
                      </span>
                    </td>
                    <td>
                      {formatCurrency(rule.buy_target_total_cost)} /{" "}
                      {formatCurrency(rule.fallback_buy_cap_total_cost)}
                    </td>
                    <td>
                      <div className="action-row">
                        <button className="button ghost tiny" type="button" onClick={() => beginRuleEdit(rule)}>
                          Edit
                        </button>
                        {rule.status === "ACTIVE" ? (
                          <button
                            className="button ghost tiny"
                            type="button"
                            onClick={() => handleRuleStatus(rule, "PAUSED")}
                          >
                            Pause
                          </button>
                        ) : (
                          <button
                            className="button ghost tiny"
                            type="button"
                            onClick={() => handleRuleStatus(rule, "ACTIVE")}
                          >
                            Resume
                          </button>
                        )}
                        <button className="button ghost tiny" type="button" onClick={() => handleRuleReset(rule.id)}>
                          Reset
                        </button>
                      </div>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </article>

        <article className="panel">
          <div className="stack-header">
            <div>
              <span className="section-title">Reservations</span>
              <h2>Inventory + execution tape</h2>
            </div>
          </div>
          <div className="split-stack">
            <div>
              <h3 className="subheading">Reservations</h3>
              <ul className="tape-list">
                {reservations.length === 0 && <li className="empty-inline">No reserved inventory yet.</li>}
                {reservations.map((reservation) => (
                  <li key={reservation.id} className="tape-item">
                    <div>
                      <strong>
                        {reservation.sku}/{reservation.region}
                      </strong>
                      <p className="muted">
                        {reservation.reason} · {reservation.reserved_gpu_hours} GPUh
                      </p>
                    </div>
                    <div className="align-right">
                      <span className={`status-chip ${statusClassMap[reservation.status] ?? "chip-neutral"}`}>
                        {reservation.status}
                      </span>
                      <p className="muted">{formatCurrency(reservation.total_cost_usd)}</p>
                    </div>
                  </li>
                ))}
              </ul>
            </div>
            <div>
              <h3 className="subheading">Execution runs</h3>
              <ul className="tape-list">
                {runs.length === 0 && <li className="empty-inline">No execution runs yet.</li>}
                {runs.slice(0, 8).map((run) => (
                  <li key={run.id} className="tape-item">
                    <div>
                      <strong>
                        {run.action} · {run.trigger_reason}
                      </strong>
                      <p className="muted">
                        Job {jobsById.get(run.job_id)?.name ?? run.job_id} · {formatDate(run.updated_at)}
                      </p>
                    </div>
                    <div className="align-right">
                      <span className={`status-chip ${statusClassMap[run.status] ?? "chip-neutral"}`}>
                        {run.status}
                      </span>
                      {run.error_message && <p className="muted danger-copy">{run.error_message}</p>}
                    </div>
                  </li>
                ))}
              </ul>
            </div>
          </div>
        </article>
      </section>
    </main>
  );
}