"use client";

import { FormEvent, useEffect, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import Link from "next/link";
import { FileDown, Plus, Trash2 } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { ErrorBanner } from "@/components/ui/error-banner";
import { bulkSetOutcomes, listOutcomes } from "@/lib/api/outcomes";
import { getSyllabusOutcomes } from "@/lib/api/syllabus";
import { ApiError } from "@/lib/api-client";
import { cn } from "@/lib/utils";
import type { ExamTerm } from "@/types/syllabus";

interface OutcomeRow {
  key: string;
  text: string;
  hours: string;
  /** Set only for rows pulled in via "Use PDF Learning Outcomes" -- purely a
   * client-side label (the backend's OutcomeCreateRequest has no provenance
   * field), so it won't survive a page reload once saved. */
  source?: ExamTerm;
}

interface RowErrors {
  text?: string;
  hours?: string;
}

function validateRow(row: OutcomeRow): RowErrors {
  const errors: RowErrors = {};
  if (!row.text.trim()) errors.text = "Required";
  const hours = Number(row.hours);
  if (!row.hours.trim() || !Number.isFinite(hours) || hours <= 0) {
    errors.hours = "Must be greater than 0";
  }
  return errors;
}

function newRow(): OutcomeRow {
  return { key: crypto.randomUUID(), text: "", hours: "" };
}

// Learning outcomes extracted from a syllabus don't carry an hours figure --
// default new imported rows to 1 hour each; the field stays fully editable.
const DEFAULT_IMPORTED_HOURS = "1";

export default function OutcomesStepPage() {
  const router = useRouter();
  const { assessmentId } = useParams<{ assessmentId: string }>();
  const [rows, setRows] = useState<OutcomeRow[]>(() => [newRow()]);
  const [loadingInitial, setLoadingInitial] = useState(true);
  const [submitting, setSubmitting] = useState(false);
  const [touched, setTouched] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const [syllabusOutcomes, setSyllabusOutcomes] = useState<string[]>([]);
  const [syllabusExamTerm, setSyllabusExamTerm] = useState<ExamTerm | null>(null);
  const [checkingSyllabus, setCheckingSyllabus] = useState(true);

  // Prefill from any outcomes already saved for this assessment, so navigating
  // back to a completed step doesn't present an empty form.
  useEffect(() => {
    let cancelled = false;
    listOutcomes(assessmentId)
      .then((existing) => {
        if (cancelled || existing.length === 0) return;
        setRows(
          existing.map((o) => ({ key: crypto.randomUUID(), text: o.text, hours: String(o.hours) }))
        );
      })
      .catch(() => {
        // Non-critical: worst case the user re-enters outcomes they already saved.
      })
      .finally(() => {
        if (!cancelled) setLoadingInitial(false);
      });
    return () => {
      cancelled = true;
    };
  }, [assessmentId]);

  // Check whether a syllabus was already uploaded for this assessment (Course/Syllabus
  // step is optional, so this may well come back empty -- that's expected).
  useEffect(() => {
    let cancelled = false;
    getSyllabusOutcomes(assessmentId)
      .then((result) => {
        if (cancelled) return;
        setSyllabusOutcomes(result.learning_outcomes);
        setSyllabusExamTerm(result.exam_term);
      })
      .catch(() => {
        // Non-critical: worst case the import button just stays disabled.
      })
      .finally(() => {
        if (!cancelled) setCheckingSyllabus(false);
      });
    return () => {
      cancelled = true;
    };
  }, [assessmentId]);

  function updateRow(key: string, field: "text" | "hours", value: string) {
    setRows((prev) => prev.map((r) => (r.key === key ? { ...r, [field]: value } : r)));
  }

  function addRow() {
    setRows((prev) => [...prev, newRow()]);
  }

  function removeRow(key: string) {
    setRows((prev) => (prev.length > 1 ? prev.filter((r) => r.key !== key) : prev));
  }

  function importSyllabusOutcomes() {
    if (syllabusOutcomes.length === 0) return;
    setRows((prev) => {
      const existingText = new Set(prev.map((r) => r.text.trim().toLowerCase()));
      const imported: OutcomeRow[] = syllabusOutcomes
        .filter((text) => !existingText.has(text.trim().toLowerCase()))
        .map((text) => ({
          key: crypto.randomUUID(),
          text,
          hours: DEFAULT_IMPORTED_HOURS,
          source: syllabusExamTerm ?? undefined,
        }));
      if (imported.length === 0) return prev;

      // Replace a single still-blank starter row instead of leaving it stranded
      // in the middle of the imported list.
      const isLoneBlankRow =
        prev.length === 1 && !prev[0].text.trim() && !prev[0].hours.trim();
      return isLoneBlankRow ? imported : [...prev, ...imported];
    });
  }

  const hasErrors = rows.some((r) => Object.keys(validateRow(r)).length > 0);

  async function submitOutcomes() {
    setError(null);
    if (hasErrors) return;

    setSubmitting(true);
    try {
      await bulkSetOutcomes(
        assessmentId,
        rows.map((r) => ({ text: r.text.trim(), hours: Number(r.hours) }))
      );
      router.push(`/wizard/${assessmentId}/bloom-weights`);
    } catch (err) {
      // Surfaces the backend's 409 ("Regenerate the TOS to apply outcome changes.")
      // the same way as any other error -- ApiError.message already carries it.
      setError(err instanceof ApiError ? err.message : "Something went wrong. Please try again.");
    } finally {
      setSubmitting(false);
    }
  }

  function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setTouched(true);
    void submitOutcomes();
  }

  return (
    <div className="animate-fade-in-up space-y-8">
      <div className="space-y-1.5">
        <h1 className="font-display text-2xl font-semibold tracking-tight text-foreground">
          Course outcomes
        </h1>
        <p className="max-w-xl text-sm text-muted-foreground">
          List each learning outcome this exam should cover, with the instructional hours spent
          on it. These weight how Bloom&apos;s levels and questions get distributed in the next
          steps.
        </p>
      </div>

      {error && (
        <ErrorBanner message={error} onRetry={() => void submitOutcomes()} retrying={submitting} />
      )}

      <div className="flex flex-wrap items-center gap-3 rounded-lg border border-border bg-surface p-4">
        <Button
          type="button"
          variant="secondary"
          onClick={importSyllabusOutcomes}
          disabled={checkingSyllabus || syllabusOutcomes.length === 0}
        >
          <FileDown className="h-4 w-4" aria-hidden="true" />
          Use PDF Learning Outcomes
        </Button>
        {checkingSyllabus ? (
          <p className="text-sm text-muted-foreground">Checking for an uploaded syllabus…</p>
        ) : syllabusOutcomes.length === 0 ? (
          <p className="text-sm text-muted-foreground">
            No syllabus uploaded yet — visit the{" "}
            <Link href={`/wizard/${assessmentId}/course-syllabus`} className="text-primary-strong hover:underline">
              Course/Syllabus step
            </Link>{" "}
            to import outcomes automatically, or add them manually below.
          </p>
        ) : (
          <p className="text-sm text-muted-foreground">
            {syllabusOutcomes.length} outcome{syllabusOutcomes.length === 1 ? "" : "s"} available from
            your uploaded syllabus{syllabusExamTerm ? ` (${syllabusExamTerm})` : ""}.
          </p>
        )}
      </div>

      {loadingInitial ? (
        <p className="text-sm text-muted-foreground">Loading your outcomes…</p>
      ) : (
        <form onSubmit={handleSubmit} noValidate className="space-y-6">
          <div className="space-y-3">
            {rows.map((row, index) => {
              const rowErrors = touched ? validateRow(row) : {};
              return (
                <div
                  key={row.key}
                  className="flex items-start gap-3 rounded-lg border border-border bg-surface p-4"
                >
                  <div className="flex h-11 w-6 shrink-0 items-center justify-center text-sm text-muted-foreground">
                    {index + 1}
                  </div>
                  <div className="flex-1 space-y-1.5">
                    <div className="flex items-center gap-2">
                      <label className="text-xs font-medium text-muted-foreground" htmlFor={`text-${row.key}`}>
                        Outcome
                      </label>
                      {row.source && (
                        <span className="rounded-full bg-primary-muted px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-primary-strong">
                          Imported from syllabus — {row.source}
                        </span>
                      )}
                    </div>
                    <Input
                      id={`text-${row.key}`}
                      placeholder="e.g. Apply Newton's laws to solve motion problems"
                      value={row.text}
                      onChange={(e) => updateRow(row.key, "text", e.target.value)}
                      error={Boolean(rowErrors.text)}
                    />
                    {rowErrors.text && <p className="text-xs text-danger">{rowErrors.text}</p>}
                  </div>
                  <div className="w-28 shrink-0 space-y-1.5">
                    <label className="text-xs font-medium text-muted-foreground" htmlFor={`hours-${row.key}`}>
                      Hours
                    </label>
                    <Input
                      id={`hours-${row.key}`}
                      type="number"
                      min="0"
                      step="0.5"
                      inputMode="decimal"
                      placeholder="0"
                      value={row.hours}
                      onChange={(e) => updateRow(row.key, "hours", e.target.value)}
                      error={Boolean(rowErrors.hours)}
                    />
                    {rowErrors.hours && <p className="text-xs text-danger">{rowErrors.hours}</p>}
                  </div>
                  <button
                    type="button"
                    onClick={() => removeRow(row.key)}
                    disabled={rows.length === 1}
                    className={cn(
                      "mt-6 flex h-9 w-9 shrink-0 items-center justify-center rounded-lg text-muted-foreground transition-colors hover:bg-surface-hover hover:text-danger disabled:cursor-not-allowed disabled:opacity-40"
                    )}
                    aria-label="Remove outcome"
                  >
                    <Trash2 className="h-4 w-4" />
                  </button>
                </div>
              );
            })}
          </div>

          <Button type="button" variant="secondary" onClick={addRow}>
            <Plus className="h-4 w-4" aria-hidden="true" />
            Add outcome
          </Button>

          <div className="flex justify-end border-t border-border pt-6">
            <Button type="submit" variant="primary" loading={submitting}>
              {submitting ? "Saving…" : "Next: Bloom Weights"}
            </Button>
          </div>
        </form>
      )}
    </div>
  );
}
