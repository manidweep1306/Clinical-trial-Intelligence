"use client";

import { useCallback, useEffect, useState } from "react";

import { AlertTriangle, BookOpen, RefreshCw, Search } from "lucide-react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { InputGroup, InputGroupAddon, InputGroupInput } from "@/components/ui/input-group";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Skeleton } from "@/components/ui/skeleton";
import {
  agentLabel,
  errorMessage,
  getEpisodes,
  getProcedures,
  type Episode,
  type ProceduresResponse,
  SPECIALIST_AGENTS,
} from "@/lib/mosaic-api";

function formatTimestamp(value: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString();
}

export function InstitutionalMemory() {
  const [agent, setAgent] = useState<string>(SPECIALIST_AGENTS[0].id);
  const [procedures, setProcedures] = useState<ProceduresResponse | null>(null);
  const [proceduresLoading, setProceduresLoading] = useState(true);
  const [proceduresError, setProceduresError] = useState<string | null>(null);

  const [queryInput, setQueryInput] = useState("");
  const [submittedQuery, setSubmittedQuery] = useState("");
  const [episodes, setEpisodes] = useState<Episode[]>([]);
  const [episodesLoading, setEpisodesLoading] = useState(true);
  const [episodesError, setEpisodesError] = useState<string | null>(null);

  const loadProcedures = useCallback(async (agentName: string) => {
    setProceduresLoading(true);
    setProceduresError(null);
    try {
      setProcedures(await getProcedures(agentName));
    } catch (err) {
      setProceduresError(errorMessage(err));
    } finally {
      setProceduresLoading(false);
    }
  }, []);

  const loadEpisodes = useCallback(async (query: string) => {
    setEpisodesLoading(true);
    setEpisodesError(null);
    try {
      const response = await getEpisodes({ query: query || undefined, limit: 20 });
      setEpisodes(response.episodes);
    } catch (err) {
      setEpisodesError(errorMessage(err));
    } finally {
      setEpisodesLoading(false);
    }
  }, []);

  useEffect(() => {
    void loadProcedures(agent);
  }, [agent, loadProcedures]);

  useEffect(() => {
    void loadEpisodes(submittedQuery);
  }, [submittedQuery, loadEpisodes]);

  function handleEpisodeSearch(event: React.FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setSubmittedQuery(queryInput.trim());
  }

  return (
    <div className="flex flex-col gap-4 md:gap-6">
      <div className="space-y-1">
        <h1 className="text-2xl font-semibold tracking-tight">Institutional Memory</h1>
        <p className="text-muted-foreground text-sm">
          Inspect each agent&apos;s reasoning rules and search past reasoning sessions.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-4 xl:grid-cols-12">
        <Card className="xl:col-span-5">
          <CardHeader>
            <CardTitle className="flex items-center gap-2 text-base">
              <BookOpen className="size-4" aria-hidden="true" />
              Procedural memory
            </CardTitle>
            <CardDescription>Default and learned reasoning rules for one specialist agent.</CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-4">
            <div className="flex flex-wrap items-center gap-2">
              <Select value={agent} onValueChange={setAgent}>
                <SelectTrigger className="w-full sm:w-64" aria-label="Select specialist agent">
                  <SelectValue />
                </SelectTrigger>
                <SelectContent>
                  <SelectGroup>
                    {SPECIALIST_AGENTS.map((item) => (
                      <SelectItem key={item.id} value={item.id}>
                        {item.label}
                      </SelectItem>
                    ))}
                  </SelectGroup>
                </SelectContent>
              </Select>
              <Button
                variant="outline"
                size="sm"
                onClick={() => void loadProcedures(agent)}
                disabled={proceduresLoading}
              >
                <RefreshCw data-icon="inline-start" className={proceduresLoading ? "animate-spin" : undefined} />
                Refresh
              </Button>
            </div>

            {procedures && (
              <div className="flex flex-wrap gap-2">
                <Badge variant="outline">Total {procedures.total_rules}</Badge>
                <Badge variant="outline">Default {procedures.default_rules}</Badge>
                <Badge
                  variant="outline"
                  className="border-emerald-500/30 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300"
                >
                  Learned {procedures.learned_rules}
                </Badge>
              </div>
            )}

            {proceduresError && (
              <Alert variant="destructive">
                <AlertTriangle />
                <AlertTitle>Could not load procedures</AlertTitle>
                <AlertDescription>{proceduresError}</AlertDescription>
              </Alert>
            )}

            {proceduresLoading ? (
              <div className="flex flex-col gap-2">
                {Array.from({ length: 4 }, (_, index) => (
                  <Skeleton key={`procedure-skeleton-${index + 1}`} className="h-16 w-full" />
                ))}
              </div>
            ) : procedures && procedures.procedures.length === 0 ? (
              <div className="border-border text-muted-foreground flex h-24 items-center justify-center rounded-lg border border-dashed text-sm">
                No procedures recorded for this agent.
              </div>
            ) : (
              <ul className="flex flex-col gap-2">
                {procedures?.procedures.map((procedure) => (
                  <li key={procedure.procedure_id} className="rounded-lg border p-3">
                    <div className="mb-1.5 flex flex-wrap items-center gap-2">
                      <Badge
                        variant="outline"
                        className={
                          procedure.rule_type === "learned"
                            ? "border-emerald-500/30 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300"
                            : "border-border bg-muted text-muted-foreground"
                        }
                      >
                        {procedure.rule_type}
                      </Badge>
                      <span className="text-muted-foreground text-xs">{procedure.source}</span>
                      <span className="text-muted-foreground ml-auto text-xs">
                        {formatTimestamp(procedure.created_at)}
                      </span>
                    </div>
                    <p className="text-sm leading-relaxed">{procedure.rule_text}</p>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>

        <Card className="xl:col-span-7">
          <CardHeader>
            <CardTitle className="text-base">Episodic memory</CardTitle>
            <CardDescription>Search past agent reasoning sessions by meaning, or browse recent episodes.</CardDescription>
          </CardHeader>
          <CardContent className="flex flex-col gap-4">
            <form onSubmit={handleEpisodeSearch} className="flex flex-wrap items-center gap-2">
              <InputGroup className="h-8 min-w-0 flex-1 sm:min-w-64">
                <InputGroupAddon>
                  <Search className="size-3.5" />
                </InputGroupAddon>
                <InputGroupInput
                  className="h-8"
                  placeholder="Search episodes by meaning…"
                  aria-label="Search episodes"
                  value={queryInput}
                  onChange={(event) => setQueryInput(event.target.value)}
                />
              </InputGroup>
              <Button type="submit" size="sm" disabled={episodesLoading}>
                Search
              </Button>
              {submittedQuery && (
                <Button
                  type="button"
                  variant="ghost"
                  size="sm"
                  onClick={() => {
                    setQueryInput("");
                    setSubmittedQuery("");
                  }}
                >
                  Clear
                </Button>
              )}
            </form>

            {episodesError && (
              <Alert variant="destructive">
                <AlertTriangle />
                <AlertTitle>Could not load episodes</AlertTitle>
                <AlertDescription>{episodesError}</AlertDescription>
              </Alert>
            )}

            {episodesLoading ? (
              <div className="flex flex-col gap-2">
                {Array.from({ length: 4 }, (_, index) => (
                  <Skeleton key={`episode-skeleton-${index + 1}`} className="h-20 w-full" />
                ))}
              </div>
            ) : episodes.length === 0 ? (
              <div className="border-border text-muted-foreground flex h-24 items-center justify-center rounded-lg border border-dashed text-sm">
                {submittedQuery ? "No episodes match this search." : "No episodes recorded yet."}
              </div>
            ) : (
              <ul className="flex flex-col gap-2">
                {episodes.map((episode) => (
                  <li key={episode.episode_id} className="rounded-lg border p-3">
                    <div className="mb-1.5 flex flex-wrap items-center gap-2">
                      <Badge variant="outline">{agentLabel(episode.agent_name)}</Badge>
                      {episode.nct_id && <span className="font-mono text-xs">{episode.nct_id}</span>}
                      {episode.outcome && (
                        <Badge variant="secondary" className="rounded-md">
                          {episode.outcome}
                        </Badge>
                      )}
                      {typeof episode.similarity === "number" && (
                        <Badge variant="outline" className="tabular-nums">
                          Similarity {(episode.similarity * 100).toFixed(0)}%
                        </Badge>
                      )}
                      <span className="text-muted-foreground ml-auto text-xs">
                        {formatTimestamp(episode.created_at)}
                      </span>
                    </div>
                    <p className="text-sm leading-relaxed">{episode.content}</p>
                  </li>
                ))}
              </ul>
            )}
          </CardContent>
        </Card>
      </div>
    </div>
  );
}
