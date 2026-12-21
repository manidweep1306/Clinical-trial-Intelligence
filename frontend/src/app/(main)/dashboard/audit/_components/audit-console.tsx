"use client";

import { useEffect, useRef, useState } from "react";

import { AlertTriangle, Binary, Clock, Cloud, Cpu, Download, FileJson, FileText, Play, Save, Timer } from "lucide-react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { NativeSelect, NativeSelectOption } from "@/components/ui/native-select";
import { Slider } from "@/components/ui/slider";
import { Spinner } from "@/components/ui/spinner";
import { Textarea } from "@/components/ui/textarea";
import {
  agentLabel,
  analyze,
  ApiTimeoutError,
  errorMessage,
  frameworkLabel,
  getHealth,
  LOCAL_TIER_AGENTS,
  REGULATORY_FRAMEWORKS,
  type AnalysisResponse,
  type Jurisdiction,
} from "@/lib/mosaic-api";

const PRESETS = [
  "Find completed clinical trials with missing results",
  "Compare reported adverse events with published papers",
  "Audit sponsor track records and protocol deviations",
] as const;

function escapeHtml(value: string): string {
  return value
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

// Show the signal citation when present, else the run framework.
function signalCitation(citation: string | undefined, jurisdiction: string): string {
  return citation?.trim() ? citation : frameworkLabel(jurisdiction);
}

// Small Markdown renderer for briefs. It covers the syntax the agents
// produce: bold, headings and lists. No new dependency is added.
function inlineMarkdown(text: string, keyPrefix: string): React.ReactNode[] {
  const nodes: React.ReactNode[] = [];
  const pattern = /\*\*(.+?)\*\*/g;
  let lastIndex = 0;
  let index = 0;
  let match = pattern.exec(text);
  while (match !== null) {
    if (match.index > lastIndex) nodes.push(text.slice(lastIndex, match.index));
    nodes.push(<strong key={`${keyPrefix}-b-${index}`}>{match[1]}</strong>);
    index += 1;
    lastIndex = pattern.lastIndex;
    match = pattern.exec(text);
  }
  if (lastIndex < text.length) nodes.push(text.slice(lastIndex));
  return nodes;
}

function BriefMarkdown({ text }: { text: string }) {
  const blocks: React.ReactNode[] = [];
  let listItems: string[] = [];

  const flushList = (key: string) => {
    if (listItems.length === 0) return;
    blocks.push(
      <ul key={key} className="list-disc space-y-1 pl-5">
        {listItems.map((item, itemIndex) => (
          <li key={`${key}-li-${itemIndex}`}>{inlineMarkdown(item, `${key}-${itemIndex}`)}</li>
        ))}
      </ul>,
    );
    listItems = [];
  };

  text.split(/\r?\n/).forEach((raw, lineIndex) => {
    const line = raw.trimEnd();
    const heading = /^(#{1,4})\s+(.*)$/.exec(line.trim());
    if (heading) {
      flushList(`ul-${lineIndex}`);
      blocks.push(
        <h3 key={`h-${lineIndex}`} className="text-foreground mt-4 text-base font-semibold first:mt-0">
          {inlineMarkdown(heading[2], `h-${lineIndex}`)}
        </h3>,
      );
      return;
    }

    const bullet = /^\s*[-*]\s+(.*)$/.exec(line);
    if (bullet) {
      listItems.push(bullet[1]);
      return;
    }

    if (!line.trim()) {
      flushList(`ul-${lineIndex}`);
      return;
    }

    flushList(`ul-${lineIndex}`);
    blocks.push(
      <p key={`p-${lineIndex}`} className="whitespace-pre-wrap">
        {inlineMarkdown(line, `p-${lineIndex}`)}
      </p>,
    );
  });
  flushList("ul-end");

  return <div className="space-y-2">{blocks}</div>;
}

// The same Markdown rules, for the print-ready dossier HTML.
function markdownToHtml(text: string): string {
  const lines = escapeHtml(text || "No brief generated.").split(/\r?\n/);
  const out: string[] = [];
  let listOpen = false;

  const inline = (value: string) => value.replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
  const closeList = () => {
    if (!listOpen) return;
    out.push("</ul>");
    listOpen = false;
  };

  for (const raw of lines) {
    const line = raw.trimEnd();
    const heading = /^(#{1,4})\s+(.*)$/.exec(line.trim());
    if (heading) {
      closeList();
      out.push(`<h3>${inline(heading[2])}</h3>`);
      continue;
    }
    const bullet = /^\s*[-*]\s+(.*)$/.exec(line);
    if (bullet) {
      if (!listOpen) {
        out.push("<ul>");
        listOpen = true;
      }
      out.push(`<li>${inline(bullet[1])}</li>`);
      continue;
    }
    closeList();
    if (line.trim()) out.push(`<p>${inline(line)}</p>`);
  }
  closeList();
  return out.join("\n");
}

function dossierPayload(result: AnalysisResponse, query: string) {
  return {
    generated_at: new Date().toISOString(),
    run_id: result.run_id,
    query,
    jurisdiction: result.jurisdiction,
    statutory_framework: result.statutory_framework,
    telemetry: {
      symbolic_calls: result.routing_metrics.symbolic_calls ?? 0,
      agents_symbolic: result.routing_metrics.agents_symbolic ?? [],
      cloud_calls: result.routing_metrics.cloud_calls,
      local_calls: result.routing_metrics.local_calls,
      latency_seconds: result.duration_seconds,
    },
    agent_errors: result.agent_errors ?? [],
    warnings: result.warnings ?? [],
    executive_brief: result.final_brief,
    signals: result.signals,
  };
}

function buildDossierHtml(result: AnalysisResponse, query: string): string {
  const routing = result.routing_metrics;
  const generatedAt = new Date().toLocaleString();
  const rows = result.signals.length
    ? result.signals
        .map(
          (signal) => `<tr>
        <td>${escapeHtml(signal.nct_id)}</td>
        <td>${escapeHtml(agentLabel(signal.agent))}</td>
        <td>${escapeHtml(signal.signal_type)}</td>
        <td class="num">${signal.confidence.toFixed(2)}</td>
        <td>${escapeHtml(signalCitation(signal.statutory_citation, result.jurisdiction))}</td>
        <td>${escapeHtml(signal.summary)}</td>
      </tr>`,
        )
        .join("")
    : '<tr><td colspan="6">No flagged studies in this run.</td></tr>';

  return `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8" />
<title>TrialGuard Regulatory Audit Dossier</title>
<style>
  body { font-family: Arial, Helvetica, sans-serif; color: #1a1a1a; margin: 32px; font-size: 12px; line-height: 1.5; }
  h1 { font-size: 20px; margin: 0 0 4px; }
  h2 { font-size: 13px; margin: 20px 0 6px; text-transform: uppercase; letter-spacing: 0.04em; border-bottom: 1px solid #ccc; padding-bottom: 4px; }
  .muted { color: #555; }
  .meta { display: grid; grid-template-columns: 150px 1fr; gap: 2px 10px; margin-top: 12px; }
  .meta dt { font-weight: bold; }
  .meta dd { margin: 0; }
  .brief { border: 1px solid #ccc; border-radius: 4px; padding: 10px; background: #fafafa; }
  .brief h3 { font-size: 12px; margin: 10px 0 4px; }
  .brief h3:first-child { margin-top: 0; }
  .brief p { margin: 4px 0; }
  .brief ul { margin: 4px 0 8px 18px; padding: 0; }
  .brief li { margin: 2px 0; }
  table { width: 100%; border-collapse: collapse; margin-top: 6px; }
  th, td { border: 1px solid #ccc; padding: 5px 6px; text-align: left; vertical-align: top; }
  th { background: #f0f0f0; font-size: 11px; }
  td.num { text-align: right; white-space: nowrap; }
  .kpis { display: flex; gap: 18px; flex-wrap: wrap; }
  .kpi span { display: block; font-size: 16px; font-weight: bold; }
  @page { margin: 14mm; }
</style>
</head>
<body>
  <h1>TrialGuard Regulatory Audit Dossier</h1>
  <div class="muted">Generated ${escapeHtml(generatedAt)}</div>
  <dl class="meta">
    <dt>Run ID</dt><dd>${escapeHtml(result.run_id)}</dd>
    <dt>Audit query</dt><dd>${escapeHtml(query)}</dd>
    <dt>Regulatory framework</dt><dd>${escapeHtml(result.statutory_framework)}</dd>
  </dl>
  <h2>Routing telemetry</h2>
  <div class="kpis">
    <div class="kpi"><span>${routing.symbolic_calls ?? 0}</span>Symbolic (0-LLM)</div>
    <div class="kpi"><span>${routing.cloud_calls}</span>Cloud (Gemini)</div>
    <div class="kpi"><span>${routing.local_calls}</span>Local (Ollama)</div>
    <div class="kpi"><span>${result.duration_seconds.toFixed(2)}s</span>Latency</div>
  </div>
  <div class="muted" style="margin-top: 6px;">Symbolic agents: ${
    routing.agents_symbolic?.length ? escapeHtml(routing.agents_symbolic.join(", ")) : "none this run"
  }</div>
  <h2>Executive brief</h2>
  <div class="brief">${markdownToHtml(result.final_brief)}</div>
  <h2>Flagged studies and signals (${result.signals.length})</h2>
  <table>
    <thead><tr><th>NCT ID</th><th>Agent</th><th>Signal</th><th>Conf.</th><th>Statutory citation</th><th>Summary</th></tr></thead>
    <tbody>${rows}</tbody>
  </table>
</body>
</html>`;
}

function formatElapsed(ms: number): string {
  const totalSeconds = Math.floor(ms / 1000);
  const minutes = Math.floor(totalSeconds / 60);
  const seconds = totalSeconds % 60;
  const tenths = Math.floor((ms % 1000) / 100);
  return `${String(minutes).padStart(2, "0")}:${String(seconds).padStart(2, "0")}.${tenths}`;
}

function RoutingKpi({
  label,
  value,
  hint,
  icon: Icon,
}: {
  label: string;
  value: string | number;
  hint: string;
  icon: typeof Cpu;
}) {
  return (
    <Card size="sm">
      <CardHeader>
        <CardDescription className="flex items-center gap-2">
          <Icon className="size-3.5" aria-hidden="true" />
          {label}
        </CardDescription>
        <CardTitle className="text-2xl tabular-nums">{value}</CardTitle>
      </CardHeader>
      <CardContent>
        <p className="text-muted-foreground text-xs">{hint}</p>
      </CardContent>
    </Card>
  );
}

export function AuditConsole() {
  const [task, setTask] = useState<string>(PRESETS[0]);
  const [nctInput, setNctInput] = useState("");
  const [maxStudies, setMaxStudies] = useState(2);
  const [jurisdiction, setJurisdiction] = useState<Jurisdiction>("US_FDAAA_801");
  const [running, setRunning] = useState(false);
  const [elapsedMs, setElapsedMs] = useState(0);
  const [result, setResult] = useState<AnalysisResponse | null>(null);
  const [error, setError] = useState<{ message: string; isTimeout: boolean } | null>(null);
  const [exportError, setExportError] = useState<string | null>(null);
  const [waking, setWaking] = useState(false);
  const startRef = useRef<number>(0);

  // The free-tier backend sleeps after 15 minutes. If the first health call
  // takes more than 3 seconds, say that it is waking instead of showing 0s.
  useEffect(() => {
    let cancelled = false;
    const timer = setTimeout(() => {
      if (!cancelled) setWaking(true);
    }, 3000);
    getHealth()
      .catch(() => undefined)
      .finally(() => {
        cancelled = true;
        clearTimeout(timer);
        setWaking(false);
      });
    return () => {
      cancelled = true;
      clearTimeout(timer);
    };
  }, []);

  useEffect(() => {
    if (!running) return;
    const interval = setInterval(() => {
      setElapsedMs(Date.now() - startRef.current);
    }, 100);
    return () => clearInterval(interval);
  }, [running]);

  async function handleSubmit(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const trimmedTask = task.trim();
    if (!trimmedTask || running) return;

    const nctIds = nctInput
      .split(",")
      .map((value) => value.trim())
      .filter(Boolean);

    setRunning(true);
    setError(null);
    setResult(null);
    setElapsedMs(0);
    startRef.current = Date.now();

    try {
      const response = await analyze({
        task: trimmedTask,
        nct_ids: nctIds,
        max_studies: maxStudies,
        jurisdiction,
      });
      setResult(response);
    } catch (err) {
      setError({ message: errorMessage(err), isTimeout: err instanceof ApiTimeoutError });
    } finally {
      setRunning(false);
    }
  }

  function handleExportPdf() {
    if (!result) return;
    setExportError(null);

    // A hidden iframe prints the dossier, so no pop-up window is needed.
    const iframe = document.createElement("iframe");
    iframe.setAttribute("aria-hidden", "true");
    iframe.style.position = "fixed";
    iframe.style.right = "0";
    iframe.style.bottom = "0";
    iframe.style.width = "0";
    iframe.style.height = "0";
    iframe.style.border = "0";
    document.body.appendChild(iframe);

    const frameDocument = iframe.contentWindow?.document;
    if (!frameDocument) {
      iframe.remove();
      setExportError("Could not open the print view. Use the JSON export instead.");
      return;
    }

    frameDocument.open();
    frameDocument.write(buildDossierHtml(result, task.trim()));
    frameDocument.close();

    window.setTimeout(() => {
      const frameWindow = iframe.contentWindow;
      try {
        frameWindow?.focus();
        frameWindow?.print();
      } catch {
        setExportError("Could not open the print dialog. Use the JSON export instead.");
        iframe.remove();
        return;
      }
      // Keep the frame until the print view closes, then remove it.
      frameWindow?.addEventListener("afterprint", () => iframe.remove(), { once: true });
      window.setTimeout(() => iframe.remove(), 60_000);
    }, 300);
  }

  function handleExportJson() {
    if (!result) return;
    const blob = new Blob([JSON.stringify(dossierPayload(result, task.trim()), null, 2)], {
      type: "application/json",
    });
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement("a");
    anchor.href = url;
    anchor.download = `trialguard-dossier-${result.run_id.slice(0, 8)}.json`;
    anchor.click();
    // Revoke after the download starts, not before.
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  }

  const routing = result?.routing_metrics;
  // The backend lists the agents that really ran on the symbolic tier.
  const symbolicAgents = new Set(routing?.agents_symbolic ?? []);
  const auditedFramework = result ? frameworkLabel(result.jurisdiction) : frameworkLabel(jurisdiction);

  return (
    <div className="flex flex-col gap-4 md:gap-6">
      <div className="space-y-1">
        <h1 className="text-2xl font-semibold tracking-tight">Audit Console</h1>
        <p className="text-muted-foreground text-sm">
          Trigger a full TrialGuard analysis run. Specialist agents run in parallel and return a compiled executive brief.
        </p>
      </div>

      {waking && (
        <Alert>
          <Clock />
          <AlertTitle>Waking up backend server (30–50s on free tier)...</AlertTitle>
          <AlertDescription>
            The Render free tier sleeps after 15 minutes of inactivity. The first request wakes it.
          </AlertDescription>
        </Alert>
      )}

      <Card>
        <CardHeader>
          <CardTitle className="text-base">New audit run</CardTitle>
          <CardDescription>Describe the integrity question. Optionally narrow the scope to specific studies.</CardDescription>
        </CardHeader>
        <CardContent>
          <form onSubmit={(event) => void handleSubmit(event)} className="flex flex-col gap-5">
            <div className="flex flex-col gap-2">
              <Label htmlFor="audit-query">Audit query</Label>
              <Textarea
                id="audit-query"
                value={task}
                onChange={(event) => setTask(event.target.value)}
                placeholder="Describe what to audit across clinical trials…"
                rows={3}
                disabled={running}
              />
              <div className="flex flex-wrap gap-2">
                {PRESETS.map((preset) => (
                  <Button
                    key={preset}
                    type="button"
                    variant={task === preset ? "secondary" : "outline"}
                    size="sm"
                    disabled={running}
                    onClick={() => setTask(preset)}
                    className="max-w-full text-left"
                    // Long preset text must wrap on a narrow screen.
                    style={{ height: "auto", whiteSpace: "normal", flexShrink: 1 }}
                  >
                    {preset}
                  </Button>
                ))}
              </div>
            </div>

            <div className="grid grid-cols-1 gap-5 md:grid-cols-3">
              <div className="flex flex-col gap-2">
                <Label htmlFor="audit-nct-ids">NCT IDs (optional)</Label>
                <Input
                  id="audit-nct-ids"
                  value={nctInput}
                  onChange={(event) => setNctInput(event.target.value)}
                  placeholder="NCT04788680, NCT02208921"
                  disabled={running}
                />
                <p className="text-muted-foreground text-xs">Comma-separated. Leave empty to analyse broadly.</p>
              </div>

              <div className="flex flex-col gap-2">
                <div className="flex items-center justify-between">
                  <Label htmlFor="audit-max-studies">Max studies</Label>
                  <span className="text-sm font-medium tabular-nums">{maxStudies}</span>
                </div>
                <Slider
                  id="audit-max-studies"
                  min={1}
                  max={10}
                  step={1}
                  value={[maxStudies]}
                  onValueChange={(value) => {
                    const next = Array.isArray(value) ? value[0] : value;
                    if (typeof next === "number") setMaxStudies(next);
                  }}
                  disabled={running}
                  aria-label="Maximum studies per agent"
                />
                <p className="text-muted-foreground text-xs">Maximum studies analysed per agent (1 to 10).</p>
              </div>

              <div className="flex flex-col gap-2">
                <Label htmlFor="audit-jurisdiction">Regulatory framework</Label>
                <NativeSelect
                  id="audit-jurisdiction"
                  value={jurisdiction}
                  onChange={(event) => setJurisdiction(event.target.value as Jurisdiction)}
                  disabled={running}
                  aria-label="Regulatory framework"
                  className="w-full"
                >
                  {REGULATORY_FRAMEWORKS.map((framework) => (
                    <NativeSelectOption key={framework.id} value={framework.id}>
                      {framework.label}
                    </NativeSelectOption>
                  ))}
                </NativeSelect>
                <p className="text-muted-foreground text-xs">Sets the statutory deadlines the symbolic rules apply.</p>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-3">
              <Button type="submit" disabled={running || !task.trim()}>
                {running ? <Spinner data-icon="inline-start" /> : <Play data-icon="inline-start" />}
                {running ? "Running audit…" : "Run audit"}
              </Button>
              {running && (
                <Badge variant="outline" className="gap-1.5 tabular-nums">
                  <Clock className="size-3" aria-hidden="true" />
                  Elapsed {formatElapsed(elapsedMs)}
                </Badge>
              )}
            </div>
          </form>
        </CardContent>
      </Card>

      {error && (
        <Alert variant="destructive">
          <AlertTriangle />
          <AlertTitle>{error.isTimeout ? "Analysis timed out" : "Analysis failed"}</AlertTitle>
          <AlertDescription>{error.message}</AlertDescription>
        </Alert>
      )}

      {exportError && (
        <Alert variant="destructive">
          <AlertTriangle />
          <AlertTitle>Export failed</AlertTitle>
          <AlertDescription>{exportError}</AlertDescription>
        </Alert>
      )}

      {result && (
        <>
          {(result.agent_errors?.length ?? 0) > 0 && (
            <Alert>
              <AlertTriangle />
              <AlertTitle>This run is partial</AlertTitle>
              <AlertDescription>
                <ul className="list-disc pl-4">
                  {result.agent_errors?.map((item) => (
                    <li key={item}>{item}</li>
                  ))}
                </ul>
              </AlertDescription>
            </Alert>
          )}

          <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-5">
            <RoutingKpi
              label="Local Calls (Ollama)"
              value={routing?.local_calls ?? 0}
              hint="Requests handled by local models"
              icon={Cpu}
            />
            <RoutingKpi
              label="Cloud Calls (Gemini)"
              value={routing?.cloud_calls ?? 0}
              hint="Requests sent to Gemini"
              icon={Cloud}
            />
            <RoutingKpi
              label="Symbolic Calls (0-LLM)"
              value={routing?.symbolic_calls ?? 0}
              hint="Requests handled by deterministic rules"
              icon={Binary}
            />
            <RoutingKpi
              label="Estimated Cloud Calls Saved"
              value={routing?.estimated_cloud_calls_saved ?? 0}
              hint={
                routing?.agents_skipped?.length
                  ? `Heuristic: 7 × ${routing.agents_skipped.length} skipped agents + local calls avoided`
                  : "Heuristic: 7 × skipped agents + local calls avoided"
              }
              icon={Save}
            />
            <RoutingKpi
              label="Latency"
              value={`${result.duration_seconds.toFixed(2)}s`}
              hint={`Run ${result.run_id.slice(0, 8)}`}
              icon={Timer}
            />
          </div>

          <Card>
            <CardHeader>
              <CardTitle className="flex flex-wrap items-center gap-2 text-base">
                <FileText className="size-4" aria-hidden="true" />
                Executive Brief
                <Badge variant="outline" className="gap-1 font-normal">
                  {auditedFramework}
                </Badge>
                {result.used_fallback && (
                  <Badge variant="destructive" className="gap-1 font-normal">
                    {result.provider_used === "deterministic_fallback"
                      ? "Deterministic fallback"
                      : `Fallback: ${result.provider_used ?? "unknown"}`}
                  </Badge>
                )}
              </CardTitle>
              <CardDescription>
                {result.total_signals} signals found · {result.signals_requiring_review} sent to human review ·{" "}
                {result.statutory_framework}
              </CardDescription>
            </CardHeader>
            <CardContent>
              {/* Below the header, so a narrow screen keeps the text readable. */}
              <div className="mb-3 flex flex-wrap justify-end gap-2">
                <Button variant="outline" size="sm" onClick={handleExportJson}>
                  <FileJson data-icon="inline-start" />
                  JSON
                </Button>
                <Button size="sm" onClick={handleExportPdf}>
                  <Download data-icon="inline-start" />
                  Export Dossier (PDF)
                </Button>
              </div>
              <div className="bg-muted/40 rounded-lg border p-4 text-sm leading-relaxed">
                {result.final_brief ? <BriefMarkdown text={result.final_brief} /> : "No brief generated."}
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="text-base">Agents activated</CardTitle>
              <CardDescription>
                Local agents run on Ollama. Cloud agents run on Gemini (Groq on failover). Symbolic agents
                run on deterministic rules with no LLM call.
              </CardDescription>
            </CardHeader>
            <CardContent className="flex flex-wrap gap-2">
              {result.agents_activated.length === 0 ? (
                <p className="text-muted-foreground text-sm">No agents were activated for this run.</p>
              ) : (
                result.agents_activated.map((agent) => {
                  const isSymbolic = symbolicAgents.has(agent);
                  const isLocal = !isSymbolic && LOCAL_TIER_AGENTS.has(agent);
                  const badgeLabel = isSymbolic ? "Symbolic (0-LLM)" : isLocal ? "Local" : "Cloud";
                  const badgeClass = isSymbolic
                    ? "rounded bg-emerald-500/10 px-1.5 py-0.5 text-[10px] font-medium text-emerald-700 dark:text-emerald-300"
                    : isLocal
                      ? "rounded bg-sky-500/10 px-1.5 py-0.5 text-[10px] font-medium text-sky-700 dark:text-sky-300"
                      : "rounded bg-violet-500/10 px-1.5 py-0.5 text-[10px] font-medium text-violet-700 dark:text-violet-300";
                  return (
                    <Badge key={agent} variant="outline" className="gap-2 py-1">
                      <span>{agentLabel(agent)}</span>
                      <span className={badgeClass}>{badgeLabel}</span>
                    </Badge>
                  );
                })
              )}
            </CardContent>
          </Card>
        </>
      )}
    </div>
  );
}
