"use client";

import { useCallback, useEffect, useMemo, useState } from "react";

import { AlertTriangle, ClipboardCheck, Database, Layers, RefreshCw, Radar } from "lucide-react";
import { Bar, BarChart, CartesianGrid, XAxis, YAxis } from "recharts";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardAction, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { type ChartConfig, ChartContainer, ChartTooltip, ChartTooltipContent } from "@/components/ui/chart";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import {
  agentLabel,
  errorMessage,
  getHealth,
  getSignals,
  type HealthResponse,
  type Signal,
  signalSeverity,
} from "@/lib/mosaic-api";

const chartConfig = {
  high: { label: "High", color: "var(--chart-4)" },
  medium: { label: "Medium", color: "var(--chart-2)" },
  low: { label: "Low", color: "var(--chart-1)" },
} satisfies ChartConfig;

const severityBadgeClass: Record<string, string> = {
  High: "border-destructive/30 bg-destructive/10 text-destructive",
  Medium: "border-amber-500/30 bg-amber-500/10 text-amber-700 dark:text-amber-300",
  Low: "border-border bg-muted text-muted-foreground",
};

const statusBadgeClass: Record<string, string> = {
  approved: "border-emerald-500/30 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300",
  pending: "border-amber-500/30 bg-amber-500/10 text-amber-700 dark:text-amber-300",
  rejected: "border-destructive/30 bg-destructive/10 text-destructive",
};

function formatTimestamp(value: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString();
}

function KpiCard({
  title,
  value,
  description,
  icon: Icon,
  loading,
}: {
  title: string;
  value: number | string;
  description: string;
  icon: typeof Database;
  loading: boolean;
}) {
  return (
    <Card size="sm">
      <CardHeader>
        <CardDescription className="flex items-center gap-2">
          <Icon className="size-3.5" aria-hidden="true" />
          {title}
        </CardDescription>
        <CardTitle className="text-2xl tabular-nums">{loading ? <Skeleton className="h-7 w-16" /> : value}</CardTitle>
      </CardHeader>
      <CardContent>
        <p className="text-muted-foreground text-xs">{description}</p>
      </CardContent>
    </Card>
  );
}

export function OverviewDashboard() {
  const [health, setHealth] = useState<HealthResponse | null>(null);
  const [signals, setSignals] = useState<Signal[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [waking, setWaking] = useState(false);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    // The free-tier backend sleeps after 15 minutes. If the first health
    // call takes more than 3 seconds, say that it is waking.
    const wakingTimer = setTimeout(() => setWaking(true), 3000);
    try {
      const [healthData, signalData] = await Promise.all([getHealth(), getSignals(50)]);
      setHealth(healthData);
      setSignals(signalData);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      clearTimeout(wakingTimer);
      setWaking(false);
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const severityCounts = useMemo(() => {
    const counts = { High: 0, Medium: 0, Low: 0 };
    for (const signal of signals) {
      counts[signalSeverity(signal.confidence)] += 1;
    }
    return counts;
  }, [signals]);

  const chartData = useMemo(() => {
    const byAgent = new Map<string, { agent: string; high: number; medium: number; low: number }>();
    for (const signal of signals) {
      const key = signal.agent;
      const entry = byAgent.get(key) ?? { agent: agentLabel(key), high: 0, medium: 0, low: 0 };
      const severity = signalSeverity(signal.confidence);
      if (severity === "High") entry.high += 1;
      else if (severity === "Medium") entry.medium += 1;
      else entry.low += 1;
      byAgent.set(key, entry);
    }
    return [...byAgent.values()];
  }, [signals]);

  const details = health?.details ?? {};
  const healthy = health?.status === "healthy" && health?.database === "connected";

  // Demo runs repeat the same studies, so rows and distinct studies differ.
  const distinctNctCount = useMemo(
    () => new Set(signals.map((signal) => signal.nct_id)).size,
    [signals],
  );

  return (
    <div className="flex flex-col gap-4 md:gap-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-1">
          <h1 className="text-2xl font-semibold tracking-tight">Overview</h1>
          <p className="text-muted-foreground text-sm">
            Live system health, signal counts, and recent integrity signals from the TrialGuard API.
          </p>
        </div>
        <div className="flex items-center gap-2">
          {health && (
            <Badge
              variant="outline"
              className={
                healthy
                  ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300"
                  : "border-destructive/30 bg-destructive/10 text-destructive"
              }
            >
              <span
                className={`size-1.5 rounded-full ${healthy ? "bg-emerald-500" : "bg-destructive"}`}
                aria-hidden="true"
              />
              API {health.status} · PostgreSQL {health.database}
            </Badge>
          )}
          <Button variant="outline" size="sm" onClick={() => void load()} disabled={loading}>
            <RefreshCw data-icon="inline-start" className={loading ? "animate-spin" : undefined} />
            Refresh
          </Button>
        </div>
      </div>

      {waking && !error && (
        <Alert>
          <AlertTriangle />
          <AlertTitle>Waking up backend server (30–50s on free tier)...</AlertTitle>
          <AlertDescription>
            The Render free tier sleeps after 15 minutes of inactivity. The first request wakes it.
          </AlertDescription>
        </Alert>
      )}

      {error && (
        <Alert variant="destructive">
          <AlertTriangle />
          <AlertTitle>Could not load overview data</AlertTitle>
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      )}

      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <KpiCard
          title="Signals in DB"
          value={details.signals_in_db ?? 0}
          description="Total integrity signals stored"
          icon={Radar}
          loading={loading}
        />
        <KpiCard
          title="Pending Reviews"
          value={details.pending_reviews ?? 0}
          description="Signals awaiting human review"
          icon={ClipboardCheck}
          loading={loading}
        />
        <KpiCard
          title="Episodes"
          value={details.episodes_count ?? 0}
          description="Agent reasoning sessions in memory"
          icon={Layers}
          loading={loading}
        />
        <KpiCard
          title="Queue Depth"
          value={details.queue_depth ?? 0}
          description="Current HITL queue depth"
          icon={Database}
          loading={loading}
        />
      </div>

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
        <Card className="xl:col-span-8">
          <CardHeader>
            <CardTitle className="text-base">Signal breakdown by agent and severity</CardTitle>
            <CardDescription>
              Based on the most recent {signals.length} signal rows ({distinctNctCount} distinct NCT IDs).
            </CardDescription>
          </CardHeader>
          <CardContent>
            {loading ? (
              <Skeleton className="h-64 w-full" />
            ) : chartData.length === 0 ? (
              <div className="border-border text-muted-foreground flex h-64 items-center justify-center rounded-lg border border-dashed text-sm">
                No signals recorded yet.
              </div>
            ) : (
              <ChartContainer config={chartConfig} className="h-64 w-full">
                <BarChart accessibilityLayer data={chartData} margin={{ left: 0, right: 8, top: 8 }}>
                  <CartesianGrid vertical={false} />
                  <XAxis
                    dataKey="agent"
                    tickLine={false}
                    axisLine={false}
                    tickMargin={8}
                    tick={{ fontSize: 11 }}
                    interval={0}
                    angle={-15}
                    textAnchor="end"
                    height={56}
                  />
                  <YAxis allowDecimals={false} tickLine={false} axisLine={false} tick={{ fontSize: 11 }} width={28} />
                  <ChartTooltip content={<ChartTooltipContent />} />
                  <Bar dataKey="high" stackId="severity" fill="var(--color-high)" radius={[0, 0, 0, 0]} />
                  <Bar dataKey="medium" stackId="severity" fill="var(--color-medium)" />
                  <Bar dataKey="low" stackId="severity" fill="var(--color-low)" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ChartContainer>
            )}
          </CardContent>
        </Card>

        <Card className="xl:col-span-4">
          <CardHeader>
            <CardTitle className="text-base">Severity summary</CardTitle>
            <CardDescription>Confidence bands across recent signals.</CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-3">
            {(["High", "Medium", "Low"] as const).map((severity) => (
              <div key={severity} className="flex items-center justify-between rounded-lg border px-3 py-2">
                <Badge variant="outline" className={severityBadgeClass[severity]}>
                  {severity}
                </Badge>
                <span className="text-lg font-semibold tabular-nums">{severityCounts[severity]}</span>
              </div>
            ))}
            <p className="text-muted-foreground text-xs">
              High: confidence 0.85 or higher. Medium: 0.65 to 0.85. Low: below 0.65.
            </p>
          </CardContent>
        </Card>
      </div>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Recent signals</CardTitle>
          <CardDescription>
            Newest signals returned by GET /api/v1/signals?limit=50. {distinctNctCount} distinct NCT IDs in
            these {signals.length} rows; repeated runs on the same studies add rows.
          </CardDescription>
          <CardAction>
            <Badge variant="outline" className="tabular-nums">
              {distinctNctCount} NCTs · {signals.length} rows
            </Badge>
          </CardAction>
        </CardHeader>
        <CardContent className="px-0">
          {loading ? (
            <div className="flex flex-col gap-2 px-4">
              {Array.from({ length: 5 }, (_, index) => (
                <Skeleton key={`skeleton-${index + 1}`} className="h-10 w-full" />
              ))}
            </div>
          ) : signals.length === 0 ? (
            <div className="border-border text-muted-foreground mx-4 flex h-32 items-center justify-center rounded-lg border border-dashed text-sm">
              No signals found. Run an audit from the Audit Console.
            </div>
          ) : (
            <div className="overflow-x-auto">
              <Table>
                <TableHeader>
                  <TableRow className="hover:bg-transparent">
                    <TableHead className="pl-4">NCT ID</TableHead>
                    <TableHead>Signal type</TableHead>
                    <TableHead>Agent</TableHead>
                    <TableHead>Severity</TableHead>
                    <TableHead>Status</TableHead>
                    <TableHead className="pr-4 text-right">Created</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {signals.slice(0, 10).map((signal) => {
                    const severity = signalSeverity(signal.confidence);
                    return (
                      <TableRow key={signal.signal_id}>
                        <TableCell className="pl-4 font-mono text-xs">{signal.nct_id}</TableCell>
                        <TableCell className="text-sm">{signal.signal_type}</TableCell>
                        <TableCell className="text-muted-foreground text-sm">{agentLabel(signal.agent)}</TableCell>
                        <TableCell>
                          <Badge variant="outline" className={severityBadgeClass[severity]}>
                            {severity} · {Math.round(signal.confidence * 100)}%
                          </Badge>
                        </TableCell>
                        <TableCell>
                          <Badge
                            variant="outline"
                            className={statusBadgeClass[signal.status] ?? "border-border bg-muted"}
                          >
                            {signal.status}
                          </Badge>
                        </TableCell>
                        <TableCell className="text-muted-foreground pr-4 text-right text-xs whitespace-nowrap">
                          {formatTimestamp(signal.created_at)}
                        </TableCell>
                      </TableRow>
                    );
                  })}
                </TableBody>
              </Table>
            </div>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
