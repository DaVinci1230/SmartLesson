"use client";

import { useEffect, useMemo, useState } from "react";
import { useRouter } from "next/navigation";
import Link from "next/link";
import { CheckCircle2, Download, FileSpreadsheet, RefreshCw, ArrowRight } from "lucide-react";
import { Button } from "@/components/ui/button";
import { ErrorBanner } from "@/components/ui/error-banner";
import { getQuestionTypes } from "@/lib/api/question-types";
import { generateTos, getTos, exportTos } from "@/lib/api/tos";
import { unlockWizardStep } from "@/lib/wizard/progress";
import { ApiError } from "@/lib/api-client";
import type { TOSResponse, TOSSlot } from "@/types/tos";

// Matches services/tos_service.py's BLOOM_LEVELS — the exact Title-Case
// strings the backend stamps onto each slot's bloom_level.
const BLOOM_ORDER = ["Remember", "Understand", "Apply", "Analyze", "Evaluate", "Create"];

function groupSlotsByBloom(tos: TOSResponse) {
  const groups = new Map<string, TOSSlot[]>();
  for (const slot of tos.slots) {
    const list = groups.get(slot.bloom_level) ?? [];
    list.push(slot);
    groups.set(slot.bloom_level, list);
  }
  const extraLevels = Array.from(groups.keys()).filter((k) => !BLOOM_ORDER.includes(k));
  const order = [...BLOOM_ORDER, ...extraLevels];
  return order
    .filter((level) => groups.has(level))
    .map((level) => {
      const slots = groups.get(level)!;
      return { level, slots, points: slots.reduce((sum, s) => sum + s.points, 0) };
    });
}

function downloadBlob(blob: Blob, filename: string) {
  const url = URL.createObjectURL(blob);
  const a = document.createElement("a");
  a.href = url;
  a.download = filename;
  document.body.appendChild(a);
  a.click();
  a.remove();
  URL.revokeObjectURL(url);
}

export default function TosStepPage() {
  const router = useRouter();
  const [plannedTotalItems, setPlannedTotalItems] = useState<number | null>(null);
  const [tos, setTos] = useState<TOSResponse | null>(null);
  const [loadingInitial, setLoadingInitial] = useState(true);
  const [generating, setGenerating] = useState(false);
  const [exporting, setExporting] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const types = await getQuestionTypes();
        if (!cancelled) setPlannedTotalItems(types.reduce((sum, t) => sum + t.items, 0));
      } catch {
        // Non-critical: Generate just stays disabled with a hint below.
      }
      try {
        const existing = await getTos();
        if (!cancelled) setTos(existing);
      } catch (err) {
        // 404 just means nothing generated yet this session — not an error.
        if (!cancelled && err instanceof ApiError && err.status !== 404) {
          setError(err.message);
        }
      } finally {
        if (!cancelled) setLoadingInitial(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, []);

  // A TOS existing at all (freshly generated or loaded from a prior visit)
  // is what "this step is done" means — unlike the item-by-item unlocking
  // in earlier steps, there's no separate "submit" here beyond generating.
  useEffect(() => {
    if (tos) unlockWizardStep(5);
  }, [tos]);

  const groups = useMemo(() => (tos ? groupSlotsByBloom(tos) : []), [tos]);
  const outcomeText = useMemo(
    () => new Map((tos?.outcomes ?? []).map((o) => [o.id, o.text])),
    [tos]
  );

  async function handleGenerate() {
    if (!plannedTotalItems || plannedTotalItems <= 0) return;
    setError(null);
    setGenerating(true);
    try {
      const result = await generateTos(plannedTotalItems);
      setTos(result);
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Something went wrong. Please try again.");
    } finally {
      setGenerating(false);
    }
  }

  async function handleExport() {
    setError(null);
    setExporting(true);
    try {
      const { blob, filename } = await exportTos();
      downloadBlob(blob, filename || "TOS.xlsx");
    } catch (err) {
      setError(err instanceof ApiError ? err.message : "Export failed. Please try again.");
    } finally {
      setExporting(false);
    }
  }

  return (
    <div className="animate-fade-in-up space-y-8">
      <div className="space-y-1.5">
        <h1 className="font-display text-2xl font-semibold tracking-tight text-foreground">
          Table of specifications
        </h1>
        <p className="max-w-xl text-sm text-muted-foreground">
          Generates the exam blueprint: each item slot mapped to a learning outcome, Bloom&apos;s
          level, and question type. Reflects your outcomes, Bloom weights, and question types as
          of when you generate it — regenerate anytime after changing an earlier step.
        </p>
      </div>

      {error && (
        <ErrorBanner
          message={error}
          onRetry={() => void handleGenerate()}
          retrying={generating}
        />
      )}

      {loadingInitial ? (
        <p className="text-sm text-muted-foreground">Loading…</p>
      ) : (
        <>
          <div className="flex flex-wrap items-center gap-4 rounded-lg border border-border bg-surface p-4">
            <Button
              type="button"
              variant="primary"
              onClick={() => void handleGenerate()}
              loading={generating}
              disabled={!plannedTotalItems}
            >
              <RefreshCw className="h-4 w-4" aria-hidden="true" />
              {generating ? "Generating…" : tos ? "Regenerate TOS" : "Generate TOS"}
            </Button>
            {plannedTotalItems ? (
              <p className="text-sm text-muted-foreground">
                Will generate <span className="font-medium text-foreground">{plannedTotalItems}</span>{" "}
                item slots, based on your question types configuration.
              </p>
            ) : (
              <p className="text-sm text-muted-foreground">
                Set up your{" "}
                <Link href="/wizard/question-types" className="text-primary hover:underline">
                  question types
                </Link>{" "}
                first — no items are configured yet.
              </p>
            )}
          </div>

          {tos && (
            <>
              <div className="rounded-lg border border-border bg-surface p-4">
                <div className="flex items-center gap-2">
                  <CheckCircle2 className="h-5 w-5 text-success" aria-hidden="true" />
                  <span className="text-sm font-medium text-success">TOS generated</span>
                </div>
                <div className="mt-3 grid grid-cols-2 gap-4 sm:w-64">
                  <div>
                    <p className="text-xs text-muted-foreground">Total slots</p>
                    <p className="font-display text-xl font-semibold tabular-nums text-foreground">
                      {tos.total_items}
                    </p>
                  </div>
                  <div>
                    <p className="text-xs text-muted-foreground">Total points</p>
                    <p className="font-display text-xl font-semibold tabular-nums text-foreground">
                      {tos.total_points}
                    </p>
                  </div>
                </div>
              </div>

              <div className="overflow-hidden rounded-lg border border-border">
                {groups.map(({ level, slots, points }) => (
                  <div key={level}>
                    <div className="flex items-center justify-between bg-muted px-4 py-2">
                      <span className="text-sm font-medium text-foreground">{level}</span>
                      <span className="text-xs text-muted-foreground">
                        {slots.length} item{slots.length === 1 ? "" : "s"} · {points} pts
                      </span>
                    </div>
                    <div className="divide-y divide-border">
                      {slots.map((slot) => (
                        <div
                          key={slot.slot_id}
                          className="flex items-center gap-4 bg-surface px-4 py-2.5 text-sm"
                        >
                          <span className="w-20 shrink-0 font-mono text-xs text-muted-foreground">
                            {slot.slot_id}
                          </span>
                          <span className="w-40 shrink-0 text-foreground">{slot.question_type}</span>
                          <span
                            className="flex-1 truncate text-muted-foreground"
                            title={outcomeText.get(slot.outcome_id) ?? ""}
                          >
                            {outcomeText.get(slot.outcome_id) ?? `Outcome #${slot.outcome_id}`}
                          </span>
                          <span className="w-14 shrink-0 text-right tabular-nums text-foreground">
                            {slot.points} pts
                          </span>
                        </div>
                      ))}
                    </div>
                  </div>
                ))}
              </div>

              <div className="flex flex-wrap items-center justify-between gap-4 border-t border-border pt-6">
                <Button type="button" variant="secondary" onClick={() => void handleExport()} loading={exporting}>
                  <Download className="h-4 w-4" aria-hidden="true" />
                  {exporting ? "Exporting…" : "Export to Excel"}
                </Button>
                <Button type="button" variant="primary" onClick={() => router.push("/wizard/questions")}>
                  Continue to Questions
                  <ArrowRight className="h-4 w-4" aria-hidden="true" />
                </Button>
              </div>
            </>
          )}

          {!tos && !generating && (
            <div className="flex flex-col items-center gap-2 rounded-lg border border-dashed border-border py-12 text-center">
              <FileSpreadsheet className="h-8 w-8 text-muted-foreground" aria-hidden="true" />
              <p className="text-sm text-muted-foreground">No TOS generated yet.</p>
            </div>
          )}
        </>
      )}
    </div>
  );
}
