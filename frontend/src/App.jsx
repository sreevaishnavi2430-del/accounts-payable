import React, { useCallback, useEffect, useMemo, useRef, useState } from "react";
import { API_BASE, api } from "./api.js";

function Icon({ name, size = 18 }) {
  const common = { width: size, height: size, viewBox: "0 0 24 24", fill: "none", stroke: "currentColor", strokeWidth: 1.8, strokeLinecap: "round", strokeLinejoin: "round", "aria-hidden": true };
  const paths = {
    grid: <><rect x="3" y="3" width="7" height="7" rx="1.5"/><rect x="14" y="3" width="7" height="7" rx="1.5"/><rect x="3" y="14" width="7" height="7" rx="1.5"/><rect x="14" y="14" width="7" height="7" rx="1.5"/></>,
    search: <><circle cx="11" cy="11" r="7"/><path d="m20 20-4-4"/></>,
    clock: <><circle cx="12" cy="12" r="9"/><path d="M12 7v5l3 2"/></>,
    check: <path d="m5 12 4 4L19 6"/>,
    arrow: <><path d="M5 12h14"/><path d="m13 6 6 6-6 6"/></>,
    spark: <><path d="m12 3 1.9 5.8L20 11l-6.1 2.2L12 19l-1.9-5.8L4 11l6.1-2.2L12 3Z"/><path d="m19 15 1 3 3 1-3 1-1 3-1-3-3-1 3-1 1-3Z"/></>,
    building: <><rect x="4" y="3" width="16" height="18" rx="2"/><path d="M9 7h.01M15 7h.01M9 11h.01M15 11h.01M9 15h.01M15 15h.01M10 21v-3h4v3"/></>,
    chevron: <path d="m9 18 6-6-6-6"/>,
    refresh: <><path d="M20 7v5h-5"/><path d="M4 17v-5h5"/><path d="M5.6 9a7 7 0 0 1 11.6-2L20 12M4 12l2.8 5a7 7 0 0 0 11.6-2"/></>,
    close: <><path d="m18 6-12 12M6 6l12 12"/></>,
    info: <><circle cx="12" cy="12" r="9"/><path d="M12 11v5M12 8h.01"/></>,
    file: <><path d="M14 2H6a2 2 0 0 0-2 2v16a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2V8z"/><path d="M14 2v6h6M8 13h8M8 17h8"/></>,
  };
  return <svg {...common}>{paths[name] || paths.info}</svg>;
}

function StatusBadge({ status }) {
  const value = (status || "pending").toLowerCase();
  const kind = value === "paid" || value === "approved" ? "green" : value === "duplicate" || value === "rejected" ? "red" : value === "query_vendor" ? "violet" : "amber";
  return <span className={`badge badge-${kind}`}><i />{value.replaceAll("_", " ")}</span>;
}

function DecisionBadge({ decision }) {
  if (!decision) return <span className="decision-label muted">Waiting for review</span>;
  const style = decision === "APPROVE" ? "green" : decision === "HOLD" ? "amber" : "violet";
  return <span className={`decision-label ${style}`}><span className="decision-dot" />{decision.replaceAll("_", " ")}</span>;
}

function LoadingBlock({ label = "Loading" }) {
  return <div className="loading-block"><span className="spinner" />{label}</div>;
}

function ErrorMessage({ message, onRetry }) {
  if (!message) return null;
  return <div className="error-message" role="alert"><Icon name="info" size={16} /><span>{message}</span>{onRetry && <button className="text-button" onClick={onRetry}>Retry</button>}</div>;
}

function LearningChart({ data }) {
  const points = data?.points || [];
  const width = 760;
  const height = 220;
  const left = 42;
  const right = width - 12;
  const top = 16;
  const bottom = height - 30;
  const coordinates = points.map((point, index) => ({
    ...point,
    x: points.length <= 1 ? (left + right) / 2 : left + (index / (points.length - 1)) * (right - left),
    y: bottom - point.agreement_rate * (bottom - top),
  }));
  const line = coordinates.map((point, index) => `${index ? "L" : "M"}${point.x},${point.y}`).join(" ");
  const area = coordinates.length ? `${line} L${coordinates.at(-1).x},${bottom} L${coordinates[0].x},${bottom} Z` : "";
  const rate = data?.agreement_rate ?? 0;

  return <section className="panel learning-panel">
    <div className="panel-heading chart-heading">
      <div><div className="eyebrow"><Icon name="grid" size={14} /> LEARNING SIGNAL</div><h2>Clerk agreement over time</h2><p>Running agreement between the agent recommendation and final clerk decision.</p></div>
      <div className="chart-summary"><strong>{Math.round(rate * 100)}%</strong><span>{data?.agreements ?? 0} of {data?.interactions ?? 0} aligned</span></div>
    </div>
    {points.length ? <div className="chart-wrap">
      <div className="chart-y-labels"><span>100%</span><span>75%</span><span>50%</span><span>25%</span><span>0%</span></div>
      <svg className="learning-chart" viewBox={`0 0 ${width} ${height}`} role="img" aria-label="Running clerk agreement rate chart">
        <defs><linearGradient id="curve-fill" x1="0" y1="0" x2="0" y2="1"><stop offset="0%" stopColor="#238b75" stopOpacity=".19"/><stop offset="100%" stopColor="#238b75" stopOpacity="0"/></linearGradient></defs>
        {[0, .25, .5, .75, 1].map((value) => { const y = bottom - value * (bottom - top); return <line key={value} className="chart-grid" x1={left} x2={right} y1={y} y2={y} />; })}
        {area && <path d={area} fill="url(#curve-fill)" />}
        {line && <path d={line} className="chart-line" />}
        {coordinates.filter((_, index) => index === coordinates.length - 1 || index % Math.max(1, Math.floor(coordinates.length / 12)) === 0).map((point) => <circle key={point.interaction} cx={point.x} cy={point.y} r="3.4" className="chart-point"><title>{`Interaction ${point.interaction}: ${Math.round(point.agreement_rate * 100)}% running agreement`}</title></circle>)}
      </svg>
      <div className="chart-x-labels"><span>Interaction 1</span><span>Interaction {points.length}</span></div>
    </div> : <div className="chart-empty"><Icon name="info" size={18} /><span>Clerk feedback will build the learning curve here.</span></div>}
  </section>;
}

function ResultCard({ title, result, loading, mode }) {
  return <div className={`comparison-card ${mode === "on" ? "comparison-memory" : ""}`}>
    <div className="comparison-head"><span className={`mode-dot ${mode}`} /><span>{title}</span><span className="comparison-mode">{mode === "on" ? "HINDSIGHT" : "BASELINE"}</span></div>
    {loading ? <div className="comparison-loading"><span className="spinner" />Checking invoice…</div> : result ? <>
      <DecisionBadge decision={result.decision} />
      <p>{result.reason}</p>
      <div className="comparison-foot">{result.source === "gemini" ? "Gemini" : "Rules fallback"} · {Math.round((result.confidence ?? 0) * 100)}%{result.memories_used?.length ? <span><Icon name="spark" size={13} /> {result.memories_used.length} memory used</span> : null}</div>
    </> : <div className="comparison-placeholder">Run a comparison to see this result.</div>}
  </div>;
}

export default function App() {
  const [invoices, setInvoices] = useState([]);
  const [vendors, setVendors] = useState([]);
  const [learning, setLearning] = useState(null);
  const [health, setHealth] = useState("checking");
  const [selectedId, setSelectedId] = useState(null);
  const [memoryEnabled, setMemoryEnabled] = useState(true);
  const [results, setResults] = useState({});
  const [processing, setProcessing] = useState({});
  const [pageLoading, setPageLoading] = useState(true);
  const [pageError, setPageError] = useState("");
  const [decisionError, setDecisionError] = useState("");
  const [vendorMemory, setVendorMemory] = useState([]);
  const [vendorMemoryLoading, setVendorMemoryLoading] = useState(false);
  const [vendorMemoryError, setVendorMemoryError] = useState("");
  const [vendorPolicy, setVendorPolicy] = useState("");
  const [vendorPolicyLoading, setVendorPolicyLoading] = useState(false);
  const [feedbackLoading, setFeedbackLoading] = useState(false);
  const [feedbackMessage, setFeedbackMessage] = useState("");
  const [feedbackError, setFeedbackError] = useState("");
  const [correctionOpen, setCorrectionOpen] = useState(false);
  const [correctedDecision, setCorrectedDecision] = useState("APPROVE");
  const [note, setNote] = useState("");
  const [search, setSearch] = useState("");
  const [statusFilter, setStatusFilter] = useState("all");
  const [panelTab, setPanelTab] = useState("memory");
  const selectedRef = useRef(null);
  selectedRef.current = selectedId;
  const resultsRef = useRef(results);
  resultsRef.current = results;

  const reloadDashboard = useCallback(async () => {
    setPageLoading(true);
    setPageError("");
    try {
      const [invoiceRows, vendorRows, learningData, healthData] = await Promise.all([
        api.invoices(), api.vendors(), api.learningCurve(), api.health(),
      ]);
      setInvoices(invoiceRows);
      setVendors(vendorRows);
      setLearning(learningData);
      setHealth(healthData?.status === "ok" ? "online" : "offline");
      setSelectedId((current) => current && invoiceRows.some((invoice) => invoice.id === current)
        ? current
        : invoiceRows.find((invoice) => invoice.status === "pending")?.id || invoiceRows[0]?.id || null);
    } catch (error) {
      setHealth("offline");
      setPageError(error.message);
    } finally {
      setPageLoading(false);
    }
  }, []);

  useEffect(() => { reloadDashboard(); }, [reloadDashboard]);

  const selectedInvoice = useMemo(() => invoices.find((invoice) => invoice.id === selectedId) || null, [invoices, selectedId]);
  const selectedVendor = useMemo(() => vendors.find((vendor) => vendor.id === selectedInvoice?.vendor_id) || null, [vendors, selectedInvoice]);
  const activeResult = results[selectedId]?.[memoryEnabled ? "on" : "off"] || null;
  const alternate = results[selectedId] || {};

  const runProcess = useCallback(async (invoiceId, useMemory) => {
    if (!invoiceId) return null;
    const mode = useMemory ? "on" : "off";
    const key = `${invoiceId}:${mode}`;
    setProcessing((current) => ({ ...current, [key]: true }));
    setDecisionError("");
    try {
      const result = await api.processInvoice(invoiceId, useMemory);
      setResults((current) => ({ ...current, [invoiceId]: { ...current[invoiceId], [mode]: result } }));
      setInvoices((current) => current.map((invoice) => invoice.id === invoiceId && !invoice.clerk_decision ? { ...invoice, agent_decision: result.decision, agent_reason: result.reason } : invoice));
      return result;
    } catch (error) {
      if (selectedRef.current === invoiceId) setDecisionError(error.message);
      return null;
    } finally {
      setProcessing((current) => ({ ...current, [key]: false }));
    }
  }, []);

  useEffect(() => {
    if (!selectedId || pageLoading) return;
    const mode = memoryEnabled ? "on" : "off";
    if (!resultsRef.current[selectedId]?.[mode]) {
      runProcess(selectedId, memoryEnabled);
    }
  }, [selectedId, memoryEnabled, pageLoading, runProcess]);

  useEffect(() => {
    if (!selectedVendor) return;
    let cancelled = false;
    setVendorMemoryLoading(true);
    setVendorMemoryError("");
    setVendorPolicy("");
    setVendorPolicyLoading(true);
    api.vendorMemory(selectedVendor.id)
      .then((response) => { if (!cancelled) setVendorMemory(response.memories || []); })
      .catch((error) => { if (!cancelled) { setVendorMemory([]); setVendorMemoryError(error.message); } })
      .finally(() => { if (!cancelled) setVendorMemoryLoading(false); });
    api.vendorPolicy(selectedVendor.id)
      .then((response) => { if (!cancelled) setVendorPolicy(response.policy || ""); })
      .catch(() => { if (!cancelled) setVendorPolicy(""); })
      .finally(() => { if (!cancelled) setVendorPolicyLoading(false); });
    return () => { cancelled = true; };
  }, [selectedVendor?.id]);

  const visibleInvoices = useMemo(() => invoices.filter((invoice) => {
    const matchesStatus = statusFilter === "all" || invoice.status === statusFilter;
    const haystack = `${invoice.vendor_name || ""} ${invoice.invoice_number} ${invoice.id}`.toLowerCase();
    return matchesStatus && haystack.includes(search.toLowerCase());
  }), [invoices, search, statusFilter]);

  const runComparison = async () => {
    if (!selectedId) return;
    await runProcess(selectedId, false);
    await runProcess(selectedId, true);
  };

  const submitFeedback = async (action, decision = null) => {
    if (!selectedId) return;
    setFeedbackLoading(true);
    setFeedbackError("");
    setFeedbackMessage("");
    try {
      const body = { action, note: note.trim() || null };
      if (action === "correct") body.corrected_decision = decision || correctedDecision;
      const response = await api.feedback(selectedId, body);
      setFeedbackMessage(response.memory_saved
        ? `Clerk ${action}${action === "correct" ? ` · decision set to ${response.clerk_decision}` : ""}. Outcome added to vendor memory.`
        : `Clerk action saved. Hindsight could not store the outcome: ${response.memory_error || "unknown error"}`);
      setNote("");
      setCorrectionOpen(false);
      // Invalidate cached memory-on evaluations for this vendor so subsequent reviews use the new memory.
      if (selectedInvoice?.vendor_id) {
        const sameVendorIds = new Set(invoices.filter((inv) => inv.vendor_id === selectedInvoice.vendor_id).map((inv) => inv.id));
        setResults((current) => {
          const next = { ...current };
          for (const id of sameVendorIds) {
            if (next[id]?.on) {
              const { on: _omit, ...rest } = next[id];
              next[id] = rest;
            }
          }
          return next;
        });
      }
      await reloadDashboard();
      if (selectedVendor?.id) {
        const [refreshed, policyRes] = await Promise.all([
          api.vendorMemory(selectedVendor.id),
          api.vendorPolicy(selectedVendor.id).catch(() => ({ policy: "" })),
        ]);
        setVendorMemory(refreshed.memories || []);
        setVendorPolicy(policyRes.policy || "");
      }
    } catch (error) {
      setFeedbackError(error.message);
    } finally {
      setFeedbackLoading(false);
    }
  };

  const pendingCount = invoices.filter((invoice) => !["paid", "approved", "rejected", "duplicate"].includes(invoice.status)).length;
  const currentBusy = !!processing[`${selectedId}:${memoryEnabled ? "on" : "off"}`];
  const recalled = activeResult?.recalled_memories || [];
  const usedMemoryIds = activeResult?.memories_used || [];
  const alternateLoading = (mode) => !!processing[`${selectedId}:${mode}`];

  return <div className="app-shell">
    <header className="topbar">
      <div className="brand-lockup"><div className="brand-mark"><span /><span /><span /></div><span className="brand-name">ledgerline<span>.</span></span><span className="brand-divider" /><span className="brand-product">AP WORKSPACE</span></div>
      <div className="topbar-right">
        <div className={`api-status ${health}`}><span className="status-pulse" />API {health === "checking" ? "CONNECTING" : health === "online" ? "CONNECTED" : "OFFLINE"}</div>
        <div className="user-avatar" title="AP clerk">AP</div>
      </div>
    </header>

    <main className="workspace">
      <section className="page-intro">
        <div>
          <div className="eyebrow"><span className="eyebrow-dot" /> MONTH-END CLOSE <span className="eyebrow-separator">/</span> DECEMBER 2026</div>
          <h1>Accounts payable, <em>in control.</em></h1>
          <p>Review invoices with an agent that learns from every clerk decision.</p>
        </div>
        <div className="intro-actions">
          <button className="button button-quiet" onClick={reloadDashboard} disabled={pageLoading}><Icon name="refresh" size={16} /> Refresh data</button>
          <div className="clerk-chip"><span className="online-dot" /> AP Clerk <span className="chip-caret">⌄</span></div>
        </div>
      </section>

      {pageError && <ErrorMessage message={pageError} onRetry={reloadDashboard} />}

      <section className="overview-strip">
        <div className="overview-item"><span className="overview-icon"><Icon name="file" size={17} /></span><div><strong>{pageLoading ? "—" : invoices.length}</strong><span>Invoices in queue</span></div></div>
        <div className="overview-item"><span className="overview-icon amber-icon"><Icon name="clock" size={17} /></span><div><strong>{pageLoading ? "—" : pendingCount}</strong><span>Need attention</span></div></div>
        <div className="overview-item"><span className="overview-icon green-icon"><Icon name="check" size={17} /></span><div><strong>{learning ? `${Math.round(learning.agreement_rate * 100)}%` : "—"}</strong><span>Clerk agreement</span></div></div>
        <div className="period-caption"><span className="period-icon"><Icon name="grid" size={15} /></span><span>Close period<br /><strong>01—31 Dec 2026</strong></span></div>
      </section>

      <section className="control-bar panel">
        <div className="control-label"><span className="control-icon"><Icon name="spark" size={17} /></span><div><strong>Hindsight memory</strong><small>Let past clerk resolutions guide this review</small></div></div>
        <div className="control-actions">
          <div className="memory-switch" role="group" aria-label="Memory mode">
            <button className={!memoryEnabled ? "selected" : ""} onClick={() => setMemoryEnabled(false)} aria-pressed={!memoryEnabled}>OFF</button>
            <button className={memoryEnabled ? "selected on" : ""} onClick={() => setMemoryEnabled(true)} aria-pressed={memoryEnabled}><span className="switch-led" /> ON</button>
          </div>
          <span className="control-hint">{memoryEnabled ? "Vendor history included" : "Invoice + rules only"}</span>
          <button className="button button-primary compare-button" onClick={runComparison} disabled={!selectedId || !!processing[`${selectedId}:off`] || !!processing[`${selectedId}:on`]}><Icon name="spark" size={15} /> Compare both</button>
        </div>
      </section>

      <section className="main-grid">
        <section className="panel review-panel">
          <div className="review-layout">
            <aside className="queue-column">
              <div className="queue-heading"><div><div className="eyebrow">WORKLIST</div><h2>Invoice queue <span>{invoices.length}</span></h2></div><button className="icon-button" title="Refresh queue" onClick={reloadDashboard}><Icon name="refresh" size={16} /></button></div>
              <div className="queue-tools">
                <label className="search-box"><Icon name="search" size={15} /><input value={search} onChange={(event) => setSearch(event.target.value)} placeholder="Search invoices" /></label>
                <select aria-label="Filter invoice status" value={statusFilter} onChange={(event) => setStatusFilter(event.target.value)}><option value="all">All statuses</option>{[...new Set(invoices.map((item) => item.status))].sort().map((status) => <option key={status} value={status}>{status.replaceAll("_", " ")}</option>)}</select>
              </div>
              <div className="invoice-list" aria-label="Invoices">
                {pageLoading ? <LoadingBlock label="Loading invoice queue" /> : visibleInvoices.length ? visibleInvoices.map((invoice) => <button key={invoice.id} className={`invoice-row ${selectedId === invoice.id ? "active" : ""}`} onClick={() => { setSelectedId(invoice.id); setCorrectionOpen(false); setFeedbackMessage(""); }}>
                  <span className="invoice-row-top"><strong>{invoice.vendor_name || invoice.vendor_id}</strong><span className="row-amount">₹{Number(invoice.amount).toLocaleString("en-IN", { maximumFractionDigits: 2 })}</span></span>
                  <span className="invoice-row-bottom"><span>{invoice.invoice_number}</span><StatusBadge status={invoice.status} /></span>
                </button>) : <div className="empty-queue"><span className="empty-icon"><Icon name="search" /></span><strong>No invoices found</strong><span>Try a different search or filter.</span></div>}
              </div>
              <div className="queue-footer"><span><span className="footer-led" /> Queue synced with SQLite</span><span>{visibleInvoices.length} shown</span></div>
            </aside>

            <div className="invoice-detail">
              {selectedInvoice ? <>
                <div className="detail-topline"><div className="eyebrow">INVOICE REVIEW <span className="eyebrow-separator">/</span> {selectedInvoice.id}</div><StatusBadge status={selectedInvoice.status} /></div>
                <div className="invoice-title-row"><div><h2>{selectedInvoice.vendor_name}</h2><p>{selectedInvoice.invoice_number} <span className="detail-dot">·</span> Invoiced {selectedInvoice.invoice_date}</p></div><div className="invoice-total"><span>INVOICE TOTAL</span><strong>₹{Number(selectedInvoice.amount).toLocaleString("en-IN", { minimumFractionDigits: 2 })}</strong><small>GST ₹{Number(selectedInvoice.gst_amount).toLocaleString("en-IN", { minimumFractionDigits: 2 })}</small></div></div>
                <div className="fact-grid">
                  <div><span>Purchase order</span><strong>{selectedInvoice.po_number ? `${selectedInvoice.po_number} (₹${Number(selectedInvoice.po_amount).toLocaleString("en-IN", { minimumFractionDigits: 2 })})` : "No PO linked"}</strong></div>
                  <div><span>Invoice GSTIN</span><strong className={selectedInvoice.invoice_gstin !== selectedVendor?.gstin ? "fact-warning" : ""}>{selectedInvoice.invoice_gstin || "Not provided"}</strong></div>
                  <div><span>Due date</span><strong>{selectedInvoice.due_date}{selectedInvoice.received_date && selectedInvoice.received_date !== selectedInvoice.invoice_date ? ` · Recd ${selectedInvoice.received_date}` : ""}</strong></div>
                  <div><span>Payment terms</span><strong>{selectedVendor?.payment_terms_days ?? "—"} days</strong></div>
                </div>

                <div className="comparison-section">
                  <div className="section-kicker"><span>AGENT RECOMMENDATION</span><span className={`mode-indicator ${memoryEnabled ? "active" : ""}`}><span />{memoryEnabled ? "MEMORY ON" : "MEMORY OFF"}</span></div>
                  {decisionError && <ErrorMessage message={decisionError} onRetry={() => runProcess(selectedId, memoryEnabled)} />}
                  {(activeResult?.memory_error || activeResult?.model_error) && <div className="warning-notice" role="status"><Icon name="info" size={14} /><span>{activeResult.memory_error ? `Hindsight fallback: ${activeResult.memory_error}` : `Gemini fallback: ${activeResult.model_error}`}</span></div>}
                  {currentBusy && !activeResult ? <div className="decision-loading"><LoadingBlock label="Reviewing invoice against rules and vendor history" /></div> : <div className="active-decision">
                    <div className="active-decision-main"><DecisionBadge decision={activeResult?.decision || selectedInvoice.agent_decision} /><span className="confidence-caption">{activeResult ? `${Math.round(activeResult.confidence * 100)}% confidence · ${activeResult.source === "gemini" ? "Gemini" : "rules fallback"}` : "Select review to see recommendation"}</span></div>
                    <p>{activeResult?.reason || selectedInvoice.agent_reason || "The agent is preparing its recommendation."}</p>
                    {!!activeResult?.rule_flags?.length && <div className="flag-list"><span className="flags-label">RULE FLAGS</span>{activeResult.rule_flags.map((flag) => <div className={`flag-row severity-${flag.severity}`} key={flag.code}><span className="flag-icon"><Icon name="info" size={14} /></span><span>{flag.message}</span></div>)}</div>}
                    {activeResult && !activeResult.rule_flags?.length && <div className="all-clear"><Icon name="check" size={14} /> All deterministic checks passed</div>}
                  </div>}

                  <div className="comparison-grid">
                    <ResultCard title="Without Hindsight" result={alternate.off} loading={alternateLoading("off")} mode="off" />
                    <ResultCard title="With Hindsight" result={alternate.on} loading={alternateLoading("on")} mode="on" />
                  </div>
                </div>

                <div className="clerk-actions">
                  <div className="actions-heading"><div><span className="eyebrow">CLERK DECISION</span><span className="actions-caption">Your feedback helps the agent learn.</span></div>{selectedInvoice.clerk_action && <span className="last-action">Last action: {selectedInvoice.clerk_action}</span>}</div>
                  {feedbackError && <ErrorMessage message={feedbackError} />}
                  {feedbackMessage && <div className="success-message"><Icon name="check" size={15} />{feedbackMessage}</div>}
                  {!correctionOpen ? <div className="action-buttons">
                    <button className="button button-approve" onClick={() => submitFeedback("approve")} disabled={feedbackLoading || !activeResult}><Icon name="check" size={16} />Approve</button>
                    <button className="button button-reject" onClick={() => submitFeedback("reject")} disabled={feedbackLoading || !activeResult}><Icon name="close" size={16} />Reject</button>
                    <button className="button button-correct" onClick={() => { setCorrectedDecision(activeResult?.decision || "APPROVE"); setCorrectionOpen(true); }} disabled={feedbackLoading || !activeResult}>Correct decision <Icon name="arrow" size={15} /></button>
                  </div> : <div className="correction-form">
                    <label>Corrected recommendation<select value={correctedDecision} onChange={(event) => setCorrectedDecision(event.target.value)}><option>APPROVE</option><option>HOLD</option><option>QUERY_VENDOR</option></select></label>
                    <label>Note for vendor history<textarea value={note} onChange={(event) => setNote(event.target.value)} placeholder="What should the agent remember about this case?" rows="2" /></label>
                    <div className="correction-actions"><button className="text-button" onClick={() => setCorrectionOpen(false)}>Cancel</button><button className="button button-primary" onClick={() => submitFeedback("correct", correctedDecision)} disabled={feedbackLoading}>{feedbackLoading ? "Saving…" : "Save correction"}</button></div>
                  </div>}
                </div>
              </> : <div className="detail-empty"><Icon name="file" size={26} /><h2>Select an invoice</h2><p>Choose an invoice from the queue to review it with the AP agent.</p></div>}
            </div>
          </div>
        </section>

        <aside className="panel inspector-panel">
          <div className="inspector-heading"><div><div className="eyebrow"><Icon name="spark" size={13} /> MEMORY INSPECTOR</div><h2>What shaped this decision?</h2></div><span className={`memory-state-pill ${memoryEnabled ? "on" : "off"}`}><span />{memoryEnabled ? "ON" : "OFF"}</span></div>
          <div className="inspector-tabs"><button className={panelTab === "memory" ? "active" : ""} onClick={() => setPanelTab("memory")}>Decision memories <span>{recalled.length}</span></button><button className={panelTab === "vendor" ? "active" : ""} onClick={() => setPanelTab("vendor")}>Vendor profile</button></div>
          {panelTab === "memory" ? <div className="memory-content">
            <div className="memory-context"><span className="context-symbol"><Icon name="spark" size={16} /></span><span>{memoryEnabled ? "Retrieved from Hindsight for this invoice" : "Memory is switched off for this review"}<small>{selectedInvoice?.vendor_name || "Select a vendor"}</small></span></div>
            {decisionError && null}
            {memoryEnabled ? activeResult ? recalled.length ? <div className="memory-list">{recalled.map((memory) => { const influenced = usedMemoryIds.includes(memory.id); return <article key={memory.id} className={`memory-card ${influenced ? "influenced" : ""}`}>
              <div className="memory-card-top"><span className="memory-type"><span className="memory-type-icon"><Icon name="spark" size={13} /></span>{memory.type || "VENDOR EXPERIENCE"}</span>{influenced ? <span className="influenced-pill"><Icon name="check" size={12} /> USED</span> : <span className="memory-id">{memory.id}</span>}</div>
              <p>{memory.text}</p>
              {influenced && <div className="influence-note">Influenced the recommendation above</div>}
            </article>; })}</div> : <div className="inspector-empty"><span className="empty-icon"><Icon name="spark" /></span><strong>No matching memories</strong><p>The agent reviewed this invoice without a relevant vendor history.</p></div> : <LoadingBlock label="Recalling vendor experience" /> : <div className="inspector-empty memory-off-empty"><span className="off-glyph">OFF</span><strong>Memory is not in use</strong><p>Turn Hindsight on to include learned vendor quirks and past clerk resolutions.</p><button className="text-button" onClick={() => setMemoryEnabled(true)}>Enable vendor memory <Icon name="arrow" size={13} /></button></div>}
          </div> : <div className="vendor-profile">
            {selectedVendor ? <>
              <div className="vendor-profile-top"><div className="vendor-monogram">{selectedVendor.name.split(" ").slice(0, 2).map((part) => part[0]).join("")}</div><div><h3>{selectedVendor.name}</h3><span>{selectedVendor.category}</span></div></div>
              <div className="vendor-facts"><div><span>GSTIN</span><strong>{selectedVendor.gstin}</strong></div><div><span>Payment terms</span><strong>{selectedVendor.payment_terms_days} days</strong></div><div><span>Invoices on file</span><strong>{selectedVendor.invoice_count}</strong></div></div>
              <div className="profile-learning-label"><Icon name="spark" size={14} /> SYNTHESIZED POLICY (HINDSIGHT REFLECT)</div>
              {vendorPolicyLoading ? <LoadingBlock label="Synthesizing vendor policy" /> : vendorPolicy ? <div className="policy-card"><p>{vendorPolicy}</p></div> : <div className="profile-no-memory">Policy summary unavailable for this vendor.</div>}
              <div className="profile-learning-label"><Icon name="spark" size={14} /> RECALLED VENDOR EXPERIENCES</div>
              {vendorMemoryLoading ? <LoadingBlock label="Loading vendor profile" /> : vendorMemoryError ? <ErrorMessage message={vendorMemoryError} /> : vendorMemory.length ? <div className="profile-memory-list">{vendorMemory.map((memory, index) => <div className="profile-memory" key={memory.id || index}><span className="profile-memory-bullet" /><p>{memory.text}</p></div>)}</div> : <div className="profile-no-memory">No vendor-specific learning found yet.</div>}
            </> : <div className="inspector-empty"><p>Select an invoice to see its vendor profile.</p></div>}
          </div>}
          <div className="inspector-footer"><span className="secure-mark"><Icon name="building" size={13} /></span> Vendor facts in SQLite <span className="footer-sep">·</span> Experience in Hindsight</div>
        </aside>
      </section>

      <LearningChart data={learning} />
      <footer className="page-footer"><span>LEDGERLINE AP AGENT <span className="footer-sep">·</span> HACKWITHHYDERABAD 4.0</span><span>One clerk. One workflow. Better with every invoice.</span></footer>
    </main>
  </div>;
}
