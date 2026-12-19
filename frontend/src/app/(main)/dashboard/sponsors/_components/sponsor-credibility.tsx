"use client";

import { useCallback, useEffect, useMemo, useState } from "react";

import { AlertTriangle, ArrowDown, ArrowUp, ArrowUpDown, RefreshCw, Search } from "lucide-react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { InputGroup, InputGroupAddon, InputGroupInput } from "@/components/ui/input-group";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { errorMessage, getSponsor, getSponsors, type SponsorProfile } from "@/lib/mosaic-api";

type SortKey = "sponsor" | "credibility_score" | "total_studies" | "results_missing" | "broken_promises" | "avg_delay_days";

const SORT_COLUMNS: { key: SortKey; label: string; numeric: boolean }[] = [
  { key: "sponsor", label: "Sponsor", numeric: false },
  { key: "credibility_score", label: "Credibility", numeric: true },
  { key: "total_studies", label: "Studies", numeric: true },
  { key: "results_missing", label: "Missing results", numeric: true },
  { key: "broken_promises", label: "Broken promises", numeric: true },
  { key: "avg_delay_days", label: "Avg delay (days)", numeric: true },
];

function riskLevel(score: number): { label: string; className: string } {
  if (score < 0.6) {
    return { label: "High risk", className: "border-destructive/30 bg-destructive/10 text-destructive" };
  }
  if (score < 0.8) {
    return {
      label: "Medium risk",
      className: "border-amber-500/30 bg-amber-500/10 text-amber-700 dark:text-amber-300",
    };
  }
  return {
    label: "Low risk",
    className: "border-emerald-500/30 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300",
  };
}

function formatTimestamp(value: string): string {
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return date.toLocaleString();
}

function SortIcon({ direction }: { direction: false | "asc" | "desc" }) {
  if (direction === "asc") return <ArrowUp className="size-3.5" aria-hidden="true" />;
  if (direction === "desc") return <ArrowDown className="size-3.5" aria-hidden="true" />;
  return <ArrowUpDown className="size-3.5" aria-hidden="true" />;
}

export function SponsorCredibility() {
  const [sponsors, setSponsors] = useState<SponsorProfile[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [search, setSearch] = useState("");
  const [sortKey, setSortKey] = useState<SortKey>("credibility_score");
  const [sortDirection, setSortDirection] = useState<"asc" | "desc">("asc");

  const [selectedName, setSelectedName] = useState<string | null>(null);
  const [sheetOpen, setSheetOpen] = useState(false);
  const [detail, setDetail] = useState<SponsorProfile | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const response = await getSponsors(200);
      setSponsors(response.sponsors);
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const openDetail = useCallback(async (sponsorName: string) => {
    setSelectedName(sponsorName);
    setSheetOpen(true);
    setDetail(null);
    setDetailError(null);
    setDetailLoading(true);
    try {
      setDetail(await getSponsor(sponsorName));
    } catch (err) {
      setDetailError(errorMessage(err));
    } finally {
      setDetailLoading(false);
    }
  }, []);

  function toggleSort(key: SortKey) {
    if (key === sortKey) {
      setSortDirection((current) => (current === "asc" ? "desc" : "asc"));
    } else {
      setSortKey(key);
      setSortDirection(key === "sponsor" ? "asc" : "asc");
    }
  }

  const rows = useMemo(() => {
    const query = search.trim().toLowerCase();
    const filtered = query
      ? sponsors.filter((sponsor) => sponsor.sponsor.toLowerCase().includes(query))
      : sponsors;
    const sorted = [...filtered].sort((a, b) => {
      if (sortKey === "sponsor") {
        const result = a.sponsor.localeCompare(b.sponsor);
        return sortDirection === "asc" ? result : -result;
      }
      const result = a[sortKey] - b[sortKey];
      return sortDirection === "asc" ? result : -result;
    });
    return sorted;
  }, [sponsors, search, sortKey, sortDirection]);

  return (
    <div className="flex flex-col gap-4 md:gap-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-1">
          <h1 className="text-2xl font-semibold tracking-tight">Sponsor Credibility</h1>
          <p className="text-muted-foreground text-sm">
            Search and sort sponsor profiles. Lower credibility scores indicate higher compliance risk.
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={() => void load()} disabled={loading}>
          <RefreshCw data-icon="inline-start" className={loading ? "animate-spin" : undefined} />
          Refresh
        </Button>
      </div>

      {error && (
        <Alert variant="destructive">
          <AlertTriangle />
          <AlertTitle>Could not load sponsor profiles</AlertTitle>
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      )}

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Sponsor profiles</CardTitle>
          <CardDescription>{rows.length} sponsors shown. Click a row for the full profile.</CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-4 px-0">
          <div className="px-4">
            <InputGroup className="h-8 w-full sm:w-72">
              <InputGroupAddon>
                <Search className="size-3.5" />
              </InputGroupAddon>
              <InputGroupInput
                className="h-8"
                placeholder="Search sponsors…"
                aria-label="Search sponsors"
                value={search}
                onChange={(event) => setSearch(event.target.value)}
              />
            </InputGroup>
          </div>

          {loading ? (
            <div className="flex flex-col gap-2 px-4">
              {Array.from({ length: 6 }, (_, index) => (
                <Skeleton key={`sponsor-skeleton-${index + 1}`} className="h-10 w-full" />
              ))}
            </div>
          ) : (
            <div className="overflow-x-auto">
              <Table>
                <TableHeader>
                  <TableRow className="hover:bg-transparent">
                    {SORT_COLUMNS.map((column) => (
                      <TableHead key={column.key} className="text-muted-foreground h-10 font-medium">
                        <button
                          type="button"
                          onClick={() => toggleSort(column.key)}
                          className="hover:text-foreground inline-flex items-center gap-1.5"
                        >
                          {column.label}
                          <SortIcon direction={sortKey === column.key ? sortDirection : false} />
                        </button>
                      </TableHead>
                    ))}
                    <TableHead className="text-muted-foreground h-10 font-medium">Risk</TableHead>
                  </TableRow>
                </TableHeader>
                <TableBody>
                  {rows.length ? (
                    rows.map((sponsor) => {
                      const risk = riskLevel(sponsor.credibility_score);
                      return (
                        <TableRow
                          key={sponsor.sponsor}
                          className="hover:bg-muted/30 cursor-pointer"
                          onClick={() => void openDetail(sponsor.sponsor)}
                        >
                          <TableCell className="py-3 font-medium">{sponsor.sponsor}</TableCell>
                          <TableCell className="py-3 tabular-nums">
                            {(sponsor.credibility_score * 100).toFixed(0)}%
                          </TableCell>
                          <TableCell className="py-3 tabular-nums">{sponsor.total_studies}</TableCell>
                          <TableCell className="py-3 tabular-nums">{sponsor.results_missing}</TableCell>
                          <TableCell className="py-3 tabular-nums">{sponsor.broken_promises}</TableCell>
                          <TableCell className="py-3 tabular-nums">{sponsor.avg_delay_days.toFixed(1)}</TableCell>
                          <TableCell className="py-3">
                            <Badge variant="outline" className={risk.className}>
                              {risk.label}
                            </Badge>
                          </TableCell>
                        </TableRow>
                      );
                    })
                  ) : (
                    <TableRow>
                      <TableCell colSpan={SORT_COLUMNS.length + 1} className="h-24 text-center">
                        <span className="text-muted-foreground text-sm">No sponsor profiles found.</span>
                      </TableCell>
                    </TableRow>
                  )}
                </TableBody>
              </Table>
            </div>
          )}
        </CardContent>
      </Card>

      <Sheet open={sheetOpen} onOpenChange={setSheetOpen}>
        <SheetContent side="right" className="w-full overflow-y-auto sm:max-w-md">
          <SheetHeader>
            <SheetTitle>{selectedName ?? "Sponsor profile"}</SheetTitle>
            <SheetDescription>Full credibility profile from GET /api/v1/sponsors/{"{sponsor_name}"}.</SheetDescription>
          </SheetHeader>

          <div className="flex flex-col gap-4 px-4 pb-6">
            {detailLoading && (
              <div className="flex flex-col gap-2">
                <Skeleton className="h-6 w-40" />
                <Skeleton className="h-32 w-full" />
              </div>
            )}

            {detailError && (
              <Alert variant="destructive">
                <AlertTriangle />
                <AlertTitle>Could not load sponsor profile</AlertTitle>
                <AlertDescription>{detailError}</AlertDescription>
              </Alert>
            )}

            {detail && (
              <>
                <div className="flex items-center justify-between rounded-lg border px-3 py-2">
                  <span className="text-muted-foreground text-sm">Credibility score</span>
                  <span className="text-lg font-semibold tabular-nums">
                    {(detail.credibility_score * 100).toFixed(0)}%
                  </span>
                </div>
                <div className="grid grid-cols-2 gap-3 text-sm">
                  <div>
                    <p className="text-muted-foreground text-xs">Total studies</p>
                    <p className="tabular-nums">{detail.total_studies}</p>
                  </div>
                  <div>
                    <p className="text-muted-foreground text-xs">Results posted</p>
                    <p className="tabular-nums">{detail.results_posted}</p>
                  </div>
                  <div>
                    <p className="text-muted-foreground text-xs">Results missing</p>
                    <p className="tabular-nums">{detail.results_missing}</p>
                  </div>
                  <div>
                    <p className="text-muted-foreground text-xs">Broken promises</p>
                    <p className="tabular-nums">{detail.broken_promises}</p>
                  </div>
                  <div>
                    <p className="text-muted-foreground text-xs">Average delay</p>
                    <p className="tabular-nums">{detail.avg_delay_days.toFixed(1)} days</p>
                  </div>
                  <div>
                    <p className="text-muted-foreground text-xs">Last updated</p>
                    <p className="text-xs">{formatTimestamp(detail.last_updated)}</p>
                  </div>
                </div>
              </>
            )}
          </div>
        </SheetContent>
      </Sheet>
    </div>
  );
}
