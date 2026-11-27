"use client";

import { FormEvent, useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { CheckCircle2, AlertTriangle } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { ErrorBanner } from "@/components/ui/error-banner";
import { getQuestionTypes, putQuestionTypes } from "@/lib/api/question-types";
import { ApiError } from "@/lib/api-client";
import { cn } from "@/lib/utils";

// Fixed catalog matching the backend's 6 canonical question types exactly
// (services/question_type_service.py's CANONICAL_QUESTION_TYPES / the
// question_type_cfg.question_type CHECK constraint) -- this was already a
// fixed grid, not free text, so there's no dropdown to add; the `label` is
// sent as the `type` field on submit and must match a recognized label so
// the backend can normalize it back to the canonical id.
const QUESTION_TYPES = [
  { key: "mcq", label: "Multiple Choice (MCQ)", defaultPoints: 1 },
  { key: "short_answer", label: "Short Answer", defaultPoints: 2 },
  { key: "essay", label: "Essay", defaultPoints: 5 },
  { key: "problem_solving", label: "Problem Solving", defaultPoints: 3 },
  { key: "drawing_diagram", label: "Drawing/Diagram", defaultPoints: 2 },
  { key: "identification", label: "Identification", defaultPoints: 1 },
] as const;

type TypeKey = (typeof QUESTION_TYPES)[number]["key"];
type Rows = Record<TypeKey, { items: string; points: string }>;

function itemsError(value: string): string | undefined {
  if (value.trim() === "") return "Required";
  const n = Number(value);
  if (!Number.isInteger(n) || n < 0) return "Whole number ≥ 0";
  return undefined;
}

function pointsError(itemsValue: string, pointsValue: string): string | undefined {
  // A type with 0 items is "not in use" — its points value is irrelevant.
  if ((Number(itemsValue) || 0) <= 0) return undefined;
  if (pointsValue.trim() === "") return "Required";
  const n = Number(pointsValue);
  if (!Number.isFinite(n) || n <= 0) return "Must be > 0";
  return undefined;
}

function targetError(value: string): string | undefined {
  if (value.trim() === "") return "Required";
  const n = Number(value);
  if (!Number.isInteger(n) || n <= 0) return "Whole number > 0";
  return undefined;
}

export default function QuestionTypesStepPage() {
  const router = useRouter();
  const { assessmentId } = useParams<{ assessmentId: string }>();
  const [rows, setRows] = useState<Rows | null>(null);
  const [totalTestItems, setTotalTestItems] = useState("");
  const [submitting, setSubmitting] = useState(false);
  const [touched, setTouched] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    getQuestionTypes(assessmentId)
      .then((existing) => {
        if (cancelled) return;
        const byLabel = new Map(existing.map((qt) => [qt.type, qt]));
        const nextRows = Object.fromEntries(
          QUESTION_TYPES.map(({ key, label, defaultPoints }) => {
            const match = byLabel.get(label);
            return [
              key,
              {
                items: String(match?.items ?? 0),
                points: String(match?.points_per_item ?? defaultPoints),
              },
            ];
          })
        ) as Rows;
        setRows(nextRows);

        // total_test_items isn't persisted by the backend on its own — infer
        // it from the saved distribution (a successful save always implies
        // sum(items) === total_test_items at that time). Falls back to a
        // reasonable starting target for a brand-new, all-zero session.
        const savedSum = QUESTION_TYPES.reduce(
          (sum, { key }) => sum + Number(nextRows[key].items),
          0
        );
        setTotalTestItems(savedSum > 0 ? String(savedSum) : "50");
      })
      .catch((err) => {
        if (cancelled) return;
        setError(err instanceof ApiError ? err.message : "Couldn't load your question types.");
      });
    return () => {
      cancelled = true;
    };
  }, [assessmentId]);

  function updateRow(key: TypeKey, field: "items" | "points", value: string) {
    setTouched(true);
    setRows((prev) => (prev ? { ...prev, [key]: { ...prev[key], [field]: value } } : prev));
  }

  function updateTarget(value: string) {
    setTouched(true);
    setTotalTestItems(value);
  }

  const totalItems = rows
    ? QUESTION_TYPES.reduce((sum, { key }) => sum + (Number(rows[key].items) || 0), 0)
    : 0;
  const totalPoints = rows
    ? QUESTION_TYPES.reduce(
        (sum, { key }) => sum + (Number(rows[key].items) || 0) * (Number(rows[key].points) || 0),
        0
      )
    : 0;
  const target = Number(totalTestItems) || 0;
  const isBalanced = target > 0 && totalItems === target;
  const hasAnyType = totalItems > 0;
  const hasFieldErrors = rows
    ? QUESTION_TYPES.some(
        ({ key }) => itemsError(rows[key].items) || pointsError(rows[key].items, rows[key].points)
      )
    : true;
  const hasTargetError = Boolean(targetError(totalTestItems));
  const canSubmit = isBalanced && hasAnyType && !hasFieldErrors && !hasTargetError;

  async function submitQuestionTypes() {
    if (!rows) return;
    setError(null);
    if (!canSubmit) {
      setTouched(true);
      return;
    }

    setSubmitting(true);
    try {
      const question_types = QUESTION_TYPES.filter(({ key }) => Number(rows[key].items) > 0).map(
        ({ key, label }) => ({
          type: label,
          items: Number(rows[key].items),
          points_per_item: Number(rows[key].points),
        })
      );
      await putQuestionTypes(assessmentId, { question_types, total_test_items: target });
      router.push(`/wizard/${assessmentId}/tos`);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Something went wrong. Please try again.");
    } finally {
      setSubmitting(false);
    }
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setTouched(true);
    void submitQuestionTypes();
  }

  return (
    <div className="animate-fade-in-up space-y-8">
      <div className="space-y-1.5">
        <h1 className="font-display text-2xl font-semibold tracking-tight text-foreground">
          Question types
        </h1>
        <p className="max-w-xl text-sm text-muted-foreground">
          Set how many items of each question type this exam uses, and how many points each item
          is worth. Leave a type at 0 items to skip it. The items across all types must add up to
          your target total.
        </p>
      </div>

      {error && (
        <ErrorBanner
          message={error}
          onRetry={() => void submitQuestionTypes()}
          retrying={submitting}
        />
      )}

      {!rows ? (
        <p className="text-sm text-muted-foreground">Loading your question types…</p>
      ) : (
        <form onSubmit={handleSubmit} noValidate className="space-y-6">
          <SummaryCard
            totalTestItems={totalTestItems}
            onTargetChange={updateTarget}
            targetError={touched ? targetError(totalTestItems) : undefined}
            totalItems={totalItems}
            totalPoints={totalPoints}
            target={target}
            isBalanced={isBalanced}
          />

          <div className="grid gap-3 sm:grid-cols-2">
            {QUESTION_TYPES.map(({ key, label }) => {
              const row = rows[key];
              const itemsErr = touched ? itemsError(row.items) : undefined;
              const pointsErr = touched ? pointsError(row.items, row.points) : undefined;
              return (
                <div key={key} className="rounded-lg border border-border bg-surface p-4">
                  <p className="text-sm font-medium text-foreground">{label}</p>
                  <div className="mt-3 grid grid-cols-2 gap-3">
                    <div className="space-y-1.5">
                      <label
                        className="text-xs font-medium text-muted-foreground"
                        htmlFor={`qt-items-${key}`}
                      >
                        Items
                      </label>
                      <Input
                        id={`qt-items-${key}`}
                        type="number"
                        min="0"
                        step="1"
                        inputMode="numeric"
                        value={row.items}
                        onChange={(e) => updateRow(key, "items", e.target.value)}
                        error={Boolean(itemsErr)}
                      />
                      {itemsErr && <p className="text-xs text-danger">{itemsErr}</p>}
                    </div>
                    <div className="space-y-1.5">
                      <label
                        className="text-xs font-medium text-muted-foreground"
                        htmlFor={`qt-points-${key}`}
                      >
                        Points/item
                      </label>
                      <Input
                        id={`qt-points-${key}`}
                        type="number"
                        min="0"
                        step="0.5"
                        inputMode="decimal"
                        value={row.points}
                        onChange={(e) => updateRow(key, "points", e.target.value)}
                        error={Boolean(pointsErr)}
                      />
                      {pointsErr && <p className="text-xs text-danger">{pointsErr}</p>}
                    </div>
                  </div>
                </div>
              );
            })}
          </div>

          <div className="flex justify-end border-t border-border pt-6">
            <Button type="submit" variant="primary" loading={submitting} disabled={!canSubmit}>
              {submitting ? "Saving…" : "Next: TOS"}
            </Button>
          </div>
        </form>
      )}
    </div>
  );
}

function SummaryCard({
  totalTestItems,
  onTargetChange,
  targetError,
  totalItems,
  totalPoints,
  target,
  isBalanced,
}: {
  totalTestItems: string;
  onTargetChange: (value: string) => void;
  targetError: string | undefined;
  totalItems: number;
  totalPoints: number;
  target: number;
  isBalanced: boolean;
}) {
  const over = target > 0 && totalItems > target;
  const statusColor = isBalanced ? "text-success" : over ? "text-danger" : "text-warning";
  const barColor = isBalanced ? "bg-success" : over ? "bg-danger" : "bg-warning";
  const message =
    target <= 0
      ? "Set a target item count below"
      : isBalanced
        ? "Matches target"
        : over
          ? `${totalItems - target} over target — remove some items`
          : `${target - totalItems} more item(s) needed`;

  return (
    <div className="space-y-4 rounded-lg border border-border bg-surface p-4">
      <div className="flex items-center justify-between gap-4">
        <div>
          <label className="text-sm font-medium text-foreground" htmlFor="total-test-items">
            Target total items
          </label>
          <p className="text-xs text-muted-foreground">How many items this exam should have.</p>
        </div>
        <div className="w-24 shrink-0 space-y-1">
          <Input
            id="total-test-items"
            type="number"
            min="1"
            step="1"
            inputMode="numeric"
            value={totalTestItems}
            onChange={(e) => onTargetChange(e.target.value)}
            error={Boolean(targetError)}
            className="text-right"
          />
          {targetError && <p className="text-right text-xs text-danger">{targetError}</p>}
        </div>
      </div>

      <div className="border-t border-border pt-4">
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
            {totalItems} / {target || 0}
          </span>
        </div>
        <div className="mt-3 h-1.5 overflow-hidden rounded-full bg-muted">
          <div
            className={cn("h-full rounded-full transition-all duration-200", barColor)}
            style={{ width: `${target > 0 ? Math.min((totalItems / target) * 100, 100) : 0}%` }}
          />
        </div>
      </div>

      <div className="flex items-center justify-between border-t border-border pt-4 text-sm">
        <span className="text-muted-foreground">Total points</span>
        <span className="font-display text-base font-semibold tabular-nums text-foreground">
          {totalPoints}
        </span>
      </div>
    </div>
  );
}
