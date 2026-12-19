"use client";

import { useCallback, useEffect, useState } from "react";

import { AlertTriangle, Check, RefreshCw, X } from "lucide-react";
import { toast } from "sonner";

import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { Spinner } from "@/components/ui/spinner";
import {
  agentLabel,
  errorMessage,
  getReviewQueue,
  type ReviewQueueItem,
  type ReviewQueueResponse,
  signalSeverity,
  submitReviewDecision,
} from "@/lib/mosaic-api";

export function ReviewQueue() {
  const [data, setData] = useState<ReviewQueueResponse | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);
  const [notes, setNotes] = useState<Record<string, string>>({});
  const [submittingId, setSubmittingId] = useState<string | null>(null);

  const load = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      setData(await getReviewQueue());
    } catch (err) {
      setError(errorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  async function handleDecision(item: ReviewQueueItem, decision: "approve" | "reject") {
    setSubmittingId(item.review_id);
    try {
      const note = notes[item.review_id]?.trim() ?? "";
      const response = await submitReviewDecision(item.review_id, {
        decision,
        reviewer: "analyst",
        rejection_reason: decision === "reject" ? note : "",
      });
      toast.success(response.message);
      setNotes((current) => {
        const next = { ...current };
        delete next[item.review_id];
        return next;
      });
      await load();
    } catch (err) {
      toast.error(errorMessage(err));
    } finally {
      setSubmittingId(null);
    }
  }

  const queue = data?.queue ?? [];

  return (
    <div className="flex flex-col gap-4 md:gap-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-1">
          <h1 className="text-2xl font-semibold tracking-tight">HITL Review Queue</h1>
          <p className="text-muted-foreground text-sm">
            Review low-confidence signals. Rejections with a reason update the agent&apos;s procedural memory.
          </p>
        </div>
        <Button variant="outline" size="sm" onClick={() => void load()} disabled={loading}>
          <RefreshCw data-icon="inline-start" className={loading ? "animate-spin" : undefined} />
          Refresh
        </Button>
      </div>

      {data && (
        <div className="flex flex-wrap gap-2">
          <Badge variant="outline" className="border-amber-500/30 bg-amber-500/10 text-amber-700 dark:text-amber-300">
            Pending {data.total_pending}
          </Badge>
          <Badge
            variant="outline"
            className="border-emerald-500/30 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300"
          >
            Approved {data.total_approved}
          </Badge>
          <Badge variant="outline" className="border-destructive/30 bg-destructive/10 text-destructive">
            Rejected {data.total_rejected}
          </Badge>
        </div>
      )}

      {error && (
        <Alert variant="destructive">
          <AlertTriangle />
          <AlertTitle>Could not load the review queue</AlertTitle>
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      )}

      {loading ? (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          {Array.from({ length: 4 }, (_, index) => (
            <Skeleton key={`review-skeleton-${index + 1}`} className="h-56 w-full" />
          ))}
        </div>
      ) : queue.length === 0 ? (
        <Card>
          <CardContent className="flex h-40 items-center justify-center">
            <p className="text-muted-foreground text-sm">The review queue is empty. All signals are processed.</p>
          </CardContent>
        </Card>
      ) : (
        <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
          {queue.map((item) => {
            const severity = signalSeverity(item.confidence);
            const isSubmitting = submittingId === item.review_id;
            return (
              <Card key={item.review_id}>
                <CardHeader>
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <CardTitle className="font-mono text-base">{item.nct_id}</CardTitle>
                    <Badge variant="outline" className="tabular-nums">
                      {severity} · {Math.round(item.confidence * 100)}%
                    </Badge>
                  </div>
                  <CardDescription>
                    {item.signal_type} · {agentLabel(item.agent)}
                  </CardDescription>
                </CardHeader>
                <CardContent className="flex flex-col gap-4">
                  <p className="text-sm leading-relaxed">{item.summary}</p>

                  <div className="flex flex-col gap-2">
                    <Label htmlFor={`notes-${item.review_id}`}>Reviewer notes</Label>
                    <Input
                      id={`notes-${item.review_id}`}
                      value={notes[item.review_id] ?? ""}
                      onChange={(event) =>
                        setNotes((current) => ({ ...current, [item.review_id]: event.target.value }))
                      }
                      placeholder="Reason for rejection or review note…"
                      disabled={isSubmitting}
                    />
                  </div>

                  <div className="flex flex-wrap gap-2">
                    <Button
                      size="sm"
                      disabled={isSubmitting}
                      onClick={() => void handleDecision(item, "approve")}
                    >
                      {isSubmitting ? <Spinner data-icon="inline-start" /> : <Check data-icon="inline-start" />}
                      Approve
                    </Button>
                    <Button
                      size="sm"
                      variant="outline"
                      className="border-destructive/40 text-destructive hover:bg-destructive/10"
                      disabled={isSubmitting}
                      onClick={() => void handleDecision(item, "reject")}
                    >
                      {isSubmitting ? <Spinner data-icon="inline-start" /> : <X data-icon="inline-start" />}
                      Reject
                    </Button>
                  </div>
                </CardContent>
              </Card>
            );
          })}
        </div>
      )}
    </div>
  );
}
