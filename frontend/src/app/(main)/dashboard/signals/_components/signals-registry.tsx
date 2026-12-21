"use client";

import { useCallback, useEffect, useMemo, useState } from "react";

import {
  type ColumnDef,
  type ColumnFiltersState,
  type PaginationState,
  useTable,
} from "@tanstack/react-table";
import { AlertTriangle, ChevronLeft, ChevronRight, RefreshCw, Search } from "lucide-react";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { InputGroup, InputGroupAddon, InputGroupInput } from "@/components/ui/input-group";
import { Select, SelectContent, SelectGroup, SelectItem, SelectTrigger, SelectValue } from "@/components/ui/select";
import { Sheet, SheetContent, SheetDescription, SheetHeader, SheetTitle } from "@/components/ui/sheet";
import { Skeleton } from "@/components/ui/skeleton";
import { Table, TableBody, TableCell, TableHead, TableHeader, TableRow } from "@/components/ui/table";
import { type DataTableFeatures, dataTableFeatures } from "@/lib/data-table-features";
import {
  agentLabel,
  errorMessage,
  getSignal,
  getSignals,
  type Signal,
  type SignalDetail,
  signalSeverity,
} from "@/lib/mosaic-api";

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

function formatEvidence(evidence: string | null): string {
  if (!evidence) return "No evidence recorded for this signal.";
  try {
    const parsed: unknown = JSON.parse(evidence);
    if (parsed !== null && typeof parsed === "object") {
      return JSON.stringify(parsed, null, 2);
    }
    return String(parsed);
  } catch {
    return evidence;
  }
}

export function SignalsRegistry() {
  const [signals, setSignals] = useState<Signal[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [columnFilters, setColumnFilters] = useState<ColumnFiltersState>([]);
  const [pagination, setPagination] = useState<PaginationState>({ pageIndex: 0, pageSize: 10 });

  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [sheetOpen, setSheetOpen] = useState(false);
  const [detail, setDetail] = useState<SignalDetail | null>(null);
  const [detailLoading, setDetailLoading] = useState(false);
  const [detailError, setDetailError] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setSignals(await getSignals(200));
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  const openDetail = useCallback(async (signalId: string) => {
    setSelectedId(signalId);
    setSheetOpen(true);
    setDetail(null);
    setDetailError(null);
    setDetailLoading(true);
    try {
      setDetail(await getSignal(signalId));
    } catch (err) {
      setDetailError(errorMessage(err));
    } finally {
      setDetailLoading(false);
    }
  }, []);

  // Repeated runs on the same study are correct history, not duplicates.
  // This map makes them visible and filterable.
  const nctCounts = useMemo(() => {
    const counts = new Map<string, number>();
    for (const signal of signals) {
      counts.set(signal.nct_id, (counts.get(signal.nct_id) ?? 0) + 1);
    }
    return counts;
  }, [signals]);

  const columns = useMemo<ColumnDef<DataTableFeatures, Signal>[]>(
    () => [
      {
        id: "search",
        accessorFn: (signal) =>
          `${signal.nct_id} ${signal.signal_type} ${signal.agent} ${signal.summary} ${signal.status} ${signal.run_id ?? ""}`,
        filterFn: "includesString",
        enableSorting: false,
      },
      {
        accessorKey: "nct_id",
        header: "NCT ID",
        enableSorting: false,
        cell: ({ row }) => (
          <button
            type="button"
            onClick={() => void openDetail(row.original.signal_id)}
            className="hover:text-primary focus-visible:ring-ring rounded-sm font-mono text-xs outline-none focus-visible:ring-2"
          >
            {row.original.nct_id}
          </button>
        ),
      },
      {
        accessorKey: "signal_type",
        header: "Signal type",
        enableSorting: false,
        cell: ({ row }) => <span className="text-sm">{row.original.signal_type}</span>,
      },
      {
        accessorKey: "agent",
        header: "Agent",
        enableSorting: false,
        cell: ({ row }) => <span className="text-muted-foreground text-sm">{agentLabel(row.original.agent)}</span>,
      },
      {
        id: "severity",
        accessorFn: (signal) => signalSeverity(signal.confidence),
        header: "Severity",
        filterFn: "equalsString",
        enableSorting: false,
        cell: ({ row }) => {
          const severity = signalSeverity(row.original.confidence);
          return (
            <Badge variant="outline" className={severityBadgeClass[severity]}>
              {severity} · {Math.round(row.original.confidence * 100)}%
            </Badge>
          );
        },
      },
      {
        accessorKey: "status",
        header: "Status",
        filterFn: "equalsString",
        enableSorting: false,
        cell: ({ row }) => (
          <Badge variant="outline" className={statusBadgeClass[row.original.status] ?? "border-border bg-muted"}>
            {row.original.status}
          </Badge>
        ),
      },
      {
        id: "repeat",
        accessorFn: (signal) => ((nctCounts.get(signal.nct_id) ?? 1) > 1 ? "Repeated" : "Single"),
        header: "Run history",
        filterFn: "equalsString",
        enableSorting: false,
        cell: ({ row }) => {
          const count = nctCounts.get(row.original.nct_id) ?? 1;
          const runId = row.original.run_id;
          if (count <= 1 && !runId) {
            return <span className="text-muted-foreground text-xs">—</span>;
          }
          return (
            <div className="flex flex-col gap-0.5">
              {count > 1 && (
                <Badge
                  variant="outline"
                  className="w-fit border-amber-500/30 bg-amber-500/10 text-amber-700 dark:text-amber-300"
                >
                  {count} rows across runs
                </Badge>
              )}
              <span className="text-muted-foreground font-mono text-[10px]">
                run {runId ? runId.slice(0, 8) : "—"}
              </span>
            </div>
          );
        },
      },
      {
        accessorKey: "created_at",
        header: "Created",
        enableSorting: false,
        cell: ({ row }) => (
          <span className="text-muted-foreground text-xs whitespace-nowrap">
            {formatTimestamp(row.original.created_at)}
          </span>
        ),
      },
    ],
    [openDetail, nctCounts],
  );

  const table = useTable({
    features: dataTableFeatures,
    data: signals,
    columns,
    state: { columnFilters, pagination },
    onColumnFiltersChange: setColumnFilters,
    onPaginationChange: setPagination,
    getRowId: (row) => row.signal_id,
    autoResetPageIndex: false,
    enableSorting: false,
    initialState: {
      columnVisibility: { search: false },
    },
  });

  const search = (table.getColumn("search")?.getFilterValue() as string | undefined) ?? "";
  const severityFilter = (table.getColumn("severity")?.getFilterValue() as string | undefined) ?? "All";
  const statusFilter = (table.getColumn("status")?.getFilterValue() as string | undefined) ?? "All";
  const repeatFilter = (table.getColumn("repeat")?.getFilterValue() as string | undefined) ?? "All";

  function setFilter(columnId: string, value: string) {
    table.getColumn(columnId)?.setFilterValue(!value || value === "All" ? undefined : value);
    table.setPageIndex(0);
  }

  function resetFilters() {
    table.resetColumnFilters();
    table.setPageIndex(0);
  }

  const pageIndex = table.state.pagination.pageIndex;
  const pageCount = Math.max(1, table.getPageCount());
  const total = table.getFilteredRowModel().rows.length;

  return (
    <div className="flex flex-col gap-4 md:gap-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-1">
          <h1 className="text-2xl font-semibold tracking-tight">Signals Registry</h1>
          <p className="text-muted-foreground text-sm">
            Browse, filter, and inspect integrity signals. Click a row to open the full evidence.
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
          <AlertTitle>Could not load signals</AlertTitle>
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      )}

      <Card>
        <CardHeader>
          <CardTitle className="text-base">All signals</CardTitle>
          <CardDescription>
            {total} signals match the current filters · {nctCounts.size} distinct NCT IDs loaded.
          </CardDescription>
        </CardHeader>
        <CardContent className="flex flex-col gap-4 px-0">
          <div className="flex flex-wrap items-center gap-3 px-4">
            <InputGroup className="h-8 w-full sm:w-72">
              <InputGroupAddon>
                <Search className="size-3.5" />
              </InputGroupAddon>
              <InputGroupInput
                className="h-8"
                placeholder="Search NCT ID, type, agent, summary…"
                aria-label="Search signals"
                value={search}
                onChange={(event) => setFilter("search", event.target.value)}
              />
            </InputGroup>
            <Select value={severityFilter} onValueChange={(value) => setFilter("severity", value)}>
              <SelectTrigger size="sm" className="w-36" aria-label="Filter by severity">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectGroup>
                  <SelectItem value="All">All severities</SelectItem>
                  <SelectItem value="High">High</SelectItem>
                  <SelectItem value="Medium">Medium</SelectItem>
                  <SelectItem value="Low">Low</SelectItem>
                </SelectGroup>
              </SelectContent>
            </Select>
            <Select value={statusFilter} onValueChange={(value) => setFilter("status", value)}>
              <SelectTrigger size="sm" className="w-36" aria-label="Filter by status">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectGroup>
                  <SelectItem value="All">All statuses</SelectItem>
                  <SelectItem value="approved">Approved</SelectItem>
                  <SelectItem value="pending">Pending</SelectItem>
                  <SelectItem value="rejected">Rejected</SelectItem>
                </SelectGroup>
              </SelectContent>
            </Select>
            <Select value={repeatFilter} onValueChange={(value) => setFilter("repeat", value)}>
              <SelectTrigger size="sm" className="w-48" aria-label="Filter by run history">
                <SelectValue />
              </SelectTrigger>
              <SelectContent>
                <SelectGroup>
                  <SelectItem value="All">All studies</SelectItem>
                  <SelectItem value="Repeated">Repeated NCT only</SelectItem>
                  <SelectItem value="Single">Single run only</SelectItem>
                </SelectGroup>
              </SelectContent>
            </Select>
            {(search || severityFilter !== "All" || statusFilter !== "All" || repeatFilter !== "All") && (
              <Button variant="ghost" size="sm" onClick={resetFilters}>
                Clear filters
              </Button>
            )}
          </div>

          {loading ? (
            <div className="flex flex-col gap-2 px-4">
              {Array.from({ length: 6 }, (_, index) => (
                <Skeleton key={`signal-skeleton-${index + 1}`} className="h-10 w-full" />
              ))}
            </div>
          ) : (
            <div className="overflow-x-auto">
              <Table>
                <TableHeader>
                  {table.getHeaderGroups().map((headerGroup) => (
                    <TableRow key={headerGroup.id} className="hover:bg-transparent">
                      {headerGroup.headers.map((header) => (
                        <TableHead key={header.id} className="text-muted-foreground h-10 font-medium">
                          {header.isPlaceholder ? null : <table.FlexRender header={header} />}
                        </TableHead>
                      ))}
                    </TableRow>
                  ))}
                </TableHeader>
                <TableBody>
                  {table.getRowModel().rows.length ? (
                    table.getRowModel().rows.map((row) => (
                      <TableRow
                        key={row.id}
                        className="hover:bg-muted/30 cursor-pointer"
                        onClick={() => void openDetail(row.original.signal_id)}
                      >
                        {row.getVisibleCells().map((cell) => (
                          <TableCell key={cell.id} className="py-3 align-middle">
                            <table.FlexRender cell={cell} />
                          </TableCell>
                        ))}
                      </TableRow>
                    ))
                  ) : (
                    <TableRow>
                      <TableCell colSpan={table.getVisibleLeafColumns().length} className="h-24 text-center">
                        <span className="text-muted-foreground text-sm">No signals match these filters.</span>
                      </TableCell>
                    </TableRow>
                  )}
                </TableBody>
              </Table>
            </div>
          )}

          <div className="flex flex-wrap items-center justify-between gap-3 border-t px-4 pt-3">
            <span className="text-muted-foreground text-sm tabular-nums">
              Page {Math.min(pageIndex + 1, pageCount)} of {pageCount}
            </span>
            <div className="flex items-center gap-1">
              <Button
                variant="outline"
                size="icon-sm"
                aria-label="Previous page"
                disabled={!table.getCanPreviousPage()}
                onClick={() => table.previousPage()}
              >
                <ChevronLeft />
              </Button>
              <Button
                variant="outline"
                size="icon-sm"
                aria-label="Next page"
                disabled={!table.getCanNextPage()}
                onClick={() => table.nextPage()}
              >
                <ChevronRight />
              </Button>
            </div>
          </div>
        </CardContent>
      </Card>

      <Sheet open={sheetOpen} onOpenChange={setSheetOpen}>
        <SheetContent side="right" className="w-full overflow-y-auto sm:max-w-xl">
          <SheetHeader>
            <SheetTitle>Signal detail</SheetTitle>
            <SheetDescription className="font-mono text-xs">{selectedId ?? ""}</SheetDescription>
          </SheetHeader>

          <div className="flex flex-col gap-4 px-4 pb-6">
            {detailLoading && (
              <div className="flex flex-col gap-2">
                <Skeleton className="h-6 w-40" />
                <Skeleton className="h-20 w-full" />
                <Skeleton className="h-40 w-full" />
              </div>
            )}

            {detailError && (
              <Alert variant="destructive">
                <AlertTriangle />
                <AlertTitle>Could not load signal detail</AlertTitle>
                <AlertDescription>{detailError}</AlertDescription>
              </Alert>
            )}

            {detail && (
              <>
                <div className="grid grid-cols-2 gap-3 text-sm">
                  <div>
                    <p className="text-muted-foreground text-xs">NCT ID</p>
                    <p className="font-mono">{detail.nct_id}</p>
                  </div>
                  <div>
                    <p className="text-muted-foreground text-xs">Agent</p>
                    <p>{agentLabel(detail.agent)}</p>
                  </div>
                  <div>
                    <p className="text-muted-foreground text-xs">Signal type</p>
                    <p>{detail.signal_type}</p>
                  </div>
                  <div>
                    <p className="text-muted-foreground text-xs">Confidence</p>
                    <p className="tabular-nums">
                      {Math.round(detail.confidence * 100)}% · {signalSeverity(detail.confidence)}
                    </p>
                  </div>
                  <div>
                    <p className="text-muted-foreground text-xs">Status</p>
                    <Badge variant="outline" className={statusBadgeClass[detail.status] ?? "border-border bg-muted"}>
                      {detail.status}
                    </Badge>
                  </div>
                  <div>
                    <p className="text-muted-foreground text-xs">Created</p>
                    <p className="text-xs">{formatTimestamp(detail.created_at)}</p>
                  </div>
                  <div>
                    <p className="text-muted-foreground text-xs">Run</p>
                    <p className="font-mono text-xs">{detail.run_id ? detail.run_id.slice(0, 8) : "Before run tracking"}</p>
                  </div>
                </div>

                <div>
                  <p className="text-muted-foreground mb-1 text-xs">Summary</p>
                  <p className="text-sm leading-relaxed">{detail.summary}</p>
                </div>

                <div>
                  <p className="text-muted-foreground mb-1 text-xs">Evidence</p>
                  <pre className="bg-muted/40 max-h-96 overflow-auto rounded-lg border p-3 font-mono text-xs whitespace-pre-wrap">
                    {formatEvidence(detail.evidence)}
                  </pre>
                </div>
              </>
            )}
          </div>
        </SheetContent>
      </Sheet>
    </div>
  );
}
