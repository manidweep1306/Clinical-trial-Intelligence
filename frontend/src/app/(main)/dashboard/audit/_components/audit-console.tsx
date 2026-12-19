"use client";

import { useEffect, useRef, useState } from "react";

import { AlertTriangle, Binary, Clock, Cloud, Cpu, FileText, Play, Save, Timer } from "lucide-react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Slider } from "@/components/ui/slider";
import { Spinner } from "@/components/ui/spinner";
import { Textarea } from "@/components/ui/textarea";
import {
  agentLabel,
  analyze,
  ApiTimeoutError,
  errorMessage,
  LOCAL_TIER_AGENTS,
  type AnalysisResponse,
} from "@/lib/mosaic-api";

const PRESETS = [
  "Find completed clinical trials with missing results",
  "Compare reported adverse events with published papers",
  "Audit sponsor track records and protocol deviations",
] as const;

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
  const [running, setRunning] = useState(false);
  const [elapsedMs, setElapsedMs] = useState(0);
  const [result, setResult] = useState<AnalysisResponse | null>(null);
  const [error, setError] = useState<{ message: string; isTimeout: boolean } | null>(null);
  const startRef = useRef<number>(0);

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
      const response = await analyze({ task: trimmedTask, nct_ids: nctIds, max_studies: maxStudies });
      setResult(response);
    } catch (err) {
      setError({ message: errorMessage(err), isTimeout: err instanceof ApiTimeoutError });
    } finally {
      setRunning(false);
    }
  }

  const routing = result?.routing_metrics;

  return (
    <div className="flex flex-col gap-4 md:gap-6">
      <div className="space-y-1">
        <h1 className="text-2xl font-semibold tracking-tight">Audit Console</h1>
        <p className="text-muted-foreground text-sm">
          Trigger a full MOSAIC+ analysis run. Specialist agents run in parallel and return a compiled executive brief.
        </p>
      </div>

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
                  >
                    {preset}
                  </Button>
                ))}
              </div>
            </div>

            <div className="grid grid-cols-1 gap-5 md:grid-cols-2">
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

      {result && (
        <>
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
              label="Cloud Calls Saved"
              value={routing?.estimated_cloud_calls_saved ?? 0}
              hint={
                routing?.agents_skipped?.length
                  ? `${routing.agents_skipped.length} agents skipped · local calls avoided`
                  : "Estimated cloud calls avoided"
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
              <CardTitle className="flex items-center gap-2 text-base">
                <FileText className="size-4" aria-hidden="true" />
                Executive Brief
              </CardTitle>
              <CardDescription>
                {result.total_signals} signals found · {result.signals_requiring_review} sent to human review
              </CardDescription>
            </CardHeader>
            <CardContent>
              <div className="bg-muted/40 rounded-lg border p-4 text-sm leading-relaxed whitespace-pre-wrap">
                {result.final_brief || "No brief generated."}
              </div>
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <CardTitle className="text-base">Agents activated</CardTitle>
              <CardDescription>Local agents run on Ollama. Cloud agents run on Gemini.</CardDescription>
            </CardHeader>
            <CardContent className="flex flex-wrap gap-2">
              {result.agents_activated.length === 0 ? (
                <p className="text-muted-foreground text-sm">No agents were activated for this run.</p>
              ) : (
                result.agents_activated.map((agent) => {
                  const isLocal = LOCAL_TIER_AGENTS.has(agent);
                  return (
                    <Badge key={agent} variant="outline" className="gap-2 py-1">
                      <span>{agentLabel(agent)}</span>
                      <span
                        className={
                          isLocal
                            ? "rounded bg-sky-500/10 px-1.5 py-0.5 text-[10px] font-medium text-sky-700 dark:text-sky-300"
                            : "rounded bg-violet-500/10 px-1.5 py-0.5 text-[10px] font-medium text-violet-700 dark:text-violet-300"
                        }
                      >
                        {isLocal ? "Local" : "Cloud"}
                      </span>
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
