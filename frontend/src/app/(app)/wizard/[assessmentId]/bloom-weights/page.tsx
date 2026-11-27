"use client";

import { FormEvent, useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { CheckCircle2, AlertTriangle } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { ErrorBanner } from "@/components/ui/error-banner";
import { getBloomConfig, putBloomConfig } from "@/lib/api/bloom";
import { ApiError } from "@/lib/api-client";
import { cn } from "@/lib/utils";
import type { BloomWeights } from "@/types/bloom";

const BLOOM_LEVELS: { key: keyof BloomWeights; label: string; description: string }[] = [
  { key: "remember", label: "Remember", description: "Recall facts and basic concepts" },
  { key: "understand", label: "Understand", description: "Explain ideas or concepts" },
  { key: "apply", label: "Apply", description: "Use information in new situations" },
  { key: "analyze", label: "Analyze", description: "Draw connections among ideas" },
  { key: "evaluate", label: "Evaluate", description: "Justify a stand or decision" },
  { key: "create", label: "Create", description: "Produce new or original work" },
];

type WeightInputs = Record<keyof BloomWeights, string>;

function fieldError(value: string): string | undefined {
  if (value.trim() === "") return "Required";
  const n = Number(value);
  if (!Number.isInteger(n) || n < 0 || n > 100) return "0–100";
  return undefined;
}

export default function BloomWeightsStepPage() {
  const router = useRouter();
  const { assessmentId } = useParams<{ assessmentId: string }>();
  const [weights, setWeights] = useState<WeightInputs | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [touched, setTouched] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    getBloomConfig(assessmentId)
      .then((config) => {
        if (cancelled) return;
        const asStrings = Object.fromEntries(
          BLOOM_LEVELS.map(({ key }) => [key, String(config[key])])
        ) as WeightInputs;
        setWeights(asStrings);
      })
      .catch((err) => {
        if (cancelled) return;
        setError(err instanceof ApiError ? err.message : "Couldn't load your Bloom weights.");
      });
    return () => {
      cancelled = true;
    };
  }, [assessmentId]);

  function updateWeight(key: keyof BloomWeights, value: string) {
    setTouched(true);
    setWeights((prev) => (prev ? { ...prev, [key]: value } : prev));
  }

  const total = weights
    ? BLOOM_LEVELS.reduce((sum, { key }) => sum + (Number(weights[key]) || 0), 0)
    : 0;
  const isBalanced = total === 100;
  const hasFieldErrors = weights ? BLOOM_LEVELS.some(({ key }) => fieldError(weights[key])) : true;
  const canSubmit = isBalanced && !hasFieldErrors;

  async function submitWeights() {
    if (!weights) return;
    setError(null);
    if (!canSubmit) {
      setTouched(true);
      return;
    }

    setSubmitting(true);
    try {
      const payload = Object.fromEntries(
        BLOOM_LEVELS.map(({ key }) => [key, Number(weights[key])])
      ) as unknown as BloomWeights;
      await putBloomConfig(assessmentId, payload);
      router.push(`/wizard/${assessmentId}/question-types`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Something went wrong. Please try again.");
    } finally {
      setSubmitting(false);
    }
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setTouched(true);
    void submitWeights();
  }

  return (
    <div className="animate-fade-in-up space-y-8">
      <div className="space-y-1.5">
        <h1 className="font-display text-2xl font-semibold tracking-tight text-foreground">
          Bloom&apos;s taxonomy weights
        </h1>
        <p className="max-w-xl text-sm text-muted-foreground">
          Distribute exam emphasis across Bloom&apos;s six cognitive levels. The weights must add
          up to 100% — this drives how questions get allocated in the table of specifications.
        </p>
      </div>

      {error && (
        <ErrorBanner message={error} onRetry={() => void submitWeights()} retrying={submitting} />
      )}

      {!weights ? (
        <p className="text-sm text-muted-foreground">Loading your Bloom weights…</p>
      ) : (
        <form onSubmit={handleSubmit} noValidate className="space-y-6">
          <TotalIndicator total={total} isBalanced={isBalanced} />

          <div className="grid gap-3 sm:grid-cols-2">
            {BLOOM_LEVELS.map(({ key, label, description }) => {
              const err = touched ? fieldError(weights[key]) : undefined;
              return (
                <div
                  key={key}
                  className="space-y-1.5 rounded-lg border border-border bg-surface p-4"
                >
                  <div className="flex items-center justify-between gap-3">
                    <label className="text-sm font-medium text-foreground" htmlFor={`bloom-${key}`}>
                      {label}
                    </label>
                    <div className="relative w-24">
                      <Input
                        id={`bloom-${key}`}
                        type="number"
                        min="0"
                        max="100"
                        step="1"
                        inputMode="numeric"
                        value={weights[key]}
                        onChange={(e) => updateWeight(key, e.target.value)}
                        error={Boolean(err)}
                        className="pr-7 text-right"
                      />
                      <span className="pointer-events-none absolute inset-y-0 right-3 flex items-center text-sm text-muted-foreground">
                        %
                      </span>
                    </div>
                  </div>
                  <p className="text-xs text-muted-foreground">{description}</p>
                  {err && <p className="text-xs text-danger">{err}</p>}
                </div>
              );
            })}
          </div>

          <div className="flex justify-end border-t border-border pt-6">
            <Button type="submit" variant="primary" loading={submitting} disabled={!canSubmit}>
              {submitting ? "Saving…" : "Next: Question Types"}
            </Button>
          </div>
        </form>
      )}
    </div>
  );
}

function TotalIndicator({ total, isBalanced }: { total: number; isBalanced: boolean }) {
  const over = total > 100;
  const statusColor = isBalanced ? "text-success" : over ? "text-danger" : "text-warning";
  const barColor = isBalanced ? "bg-success" : over ? "bg-danger" : "bg-warning";
  const message = isBalanced
    ? "Totals 100%"
    : over
      ? `Over by ${total - 100}% — reduce some levels`
      : `${100 - total}% left to allocate`;

  return (
    <div className="rounded-lg border border-border bg-surface p-4">
      <div className="flex items-center justify-between">
        <div className="flex items-center gap-2">
          {isBalanced ? (
            <CheckCircle2 className={cn("h-5 w-5", statusColor)} aria-hidden="true" />
          ) : (
            <AlertTriangle className={cn("h-5 w-5", statusColor)} aria-hidden="true" />
          )}
          <span className={cn("text-sm font-medium", statusColor)}>{message}</span>
        </div>
        <span className="font-display text-lg font-semibold tabular-nums text-foreground">
          {total}%
        </span>
      </div>
      <div className="mt-3 h-1.5 overflow-hidden rounded-full bg-muted">
        <div
          className={cn("h-full rounded-full transition-all duration-200", barColor)}
          style={{ width: `${Math.min(total, 100)}%` }}
        />
      </div>
    </div>
  );
}
