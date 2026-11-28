"use client";

import { useEffect, useMemo, useState } from "react";
import { useParams } from "next/navigation";
import Link from "next/link";
import { CheckCircle2, AlertTriangle, Download, RefreshCw, Sparkles, HelpCircle } from "lucide-react";
import { Button } from "@/components/ui/button";
import { ErrorBanner } from "@/components/ui/error-banner";
import { getTos } from "@/lib/api/tos";
import {
  listQuestions,
  generateTqs,
  generateMissingTqs,
  regenerateQuestion,
  exportTqs,
  type TqsExportFormat,
} from "@/lib/api/questions";
import { ApiError } from "@/lib/api-client";
import { cn, downloadBlob } from "@/lib/utils";
import { useWizardSubmission } from "@/lib/wizard/submission-context";
import type { TOSResponse } from "@/types/tos";
import type { MissingSlot, QuestionResponse } from "@/types/question";

const EXPORT_FORMATS: TqsExportFormat[] = ["docx", "pdf", "csv"];

// Matches the Question Types step's fixed catalog — used only to order
// groups sensibly; any type not in this list still renders, just last.
const TYPE_ORDER = [
  "Multiple Choice (MCQ)",
  "Short Answer",
  "Essay",
  "Problem Solving",
  "Drawing/Diagram",
  "Identification",
];

function groupByType(questions: QuestionResponse[]) {
  const groups = new Map<string, QuestionResponse[]>();
  for (const q of questions) {
    const list = groups.get(q.type) ?? [];
    list.push(q);
    groups.set(q.type, list);
  }
  const extra = Array.from(groups.keys())
    .filter((t) => !TYPE_ORDER.includes(t))
    .sort();
  const order = [...TYPE_ORDER, ...extra];
  return order
    .filter((type) => groups.has(type))
    .map((type) => ({
      type,
      questions: groups.get(type)!.sort((a, b) => a.question_number - b.question_number),
    }));
}

interface PageError {
  message: string;
  retry: () => void;
}

export default function QuestionsStepPage() {
  const { assessmentId } = useParams<{ assessmentId: string }>();
  // Frozen under review / approved: no (re)generation. The API answers 409 anyway.
  const { locked } = useWizardSubmission();
  const [tos, setTos] = useState<TOSResponse | null>(null);
  const [tosExists, setTosExists] = useState<boolean | null>(null);
  const [questions, setQuestions] = useState<QuestionResponse[]>([]);
  const [missingSlots, setMissingSlots] = useState<MissingSlot[]>([]);
  const [loadingInitial, setLoadingInitial] = useState(true);
  const [generating, setGenerating] = useState(false);
  const [retryingMissing, setRetryingMissing] = useState(false);
  const [regeneratingIds, setRegeneratingIds] = useState<Set<number>>(new Set());
  const [rowErrors, setRowErrors] = useState<Record<number, string>>({});
  const [error, setError] = useState<PageError | null>(null);
  const [exportingFormat, setExportingFormat] = useState<TqsExportFormat | null>(null);
  const [exportError, setExportError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    (async () => {
      let loadedTos: TOSResponse | null = null;
      try {
        loadedTos = await getTos(assessmentId);
        if (!cancelled) {
          setTos(loadedTos);
          setTosExists(true);
        }
      } catch (err) {
        if (!cancelled) {
          setTosExists(false);
          if (err instanceof ApiError && err.status !== 404) {
            setError({ message: err.message, retry: () => window.location.reload() });
          }
        }
      }
      try {
        const existing = await listQuestions(assessmentId);
        if (!cancelled && existing.length > 0) {
          setQuestions(existing);
          if (loadedTos) {
            const covered = new Set(existing.map((q) => q.slot_id));
            const outcomeText = new Map(loadedTos.outcomes.map((o) => [o.id, o.text]));
            setMissingSlots(
              loadedTos.slots
                .filter((s) => !covered.has(s.slot_id))
                .map((s) => ({
                  slot_id: s.slot_id,
                  outcome_id: s.outcome_id,
                  outcome_text: outcomeText.get(s.outcome_id) ?? "",
                  bloom_level: s.bloom_level,
                  question_type: s.question_type,
                  points: s.points,
                }))
            );
          }
        }
      } catch {
        // Non-critical: worst case the user just re-generates.
      } finally {
        if (!cancelled) setLoadingInitial(false);
      }
    })();
    return () => {
      cancelled = true;
    };
  }, [assessmentId]);

  const totalSlots = tos?.slots.length ?? questions.length + missingSlots.length;
  const totalPoints = useMemo(() => questions.reduce((sum, q) => sum + q.points, 0), [questions]);
  const groups = useMemo(() => groupByType(questions), [questions]);
  const isComplete = questions.length > 0 && missingSlots.length === 0;

  async function handleGenerate() {
    setError(null);
    setGenerating(true);
    try {
      const result = await generateTqs(assessmentId, true);
      setQuestions(result.questions);
      setMissingSlots(result.missing_slots);
    } catch (err) {
      setError({
        message: err instanceof ApiError ? err.message : "Something went wrong. Please try again.",
        retry: () => void handleGenerate(),
      });
    } finally {
      setGenerating(false);
    }
  }

  async function handleRetryMissing() {
    setError(null);
    setRetryingMissing(true);
    try {
      const result = await generateMissingTqs(assessmentId);
      setQuestions(result.questions);
      setMissingSlots(result.missing_slots);
    } catch (err) {
      setError({
        message: err instanceof ApiError ? err.message : "Something went wrong. Please try again.",
        retry: () => void handleRetryMissing(),
      });
    } finally {
      setRetryingMissing(false);
    }
  }

  async function handleExport(format: TqsExportFormat) {
    setExportError(null);
    setExportingFormat(format);
    try {
      const { blob, filename } = await exportTqs(assessmentId, format);
      downloadBlob(blob, filename || `TQS.${format}`);
    } catch (err) {
      setExportError(err instanceof ApiError ? err.message : "Export failed. Please try again.");
    } finally {
      setExportingFormat(null);
    }
  }

  async function handleRegenerate(questionNumber: number) {
    setRegeneratingIds((prev) => new Set(prev).add(questionNumber));
    setRowErrors((prev) => {
      const next = { ...prev };
      delete next[questionNumber];
      return next;
    });
    try {
      const updated = await regenerateQuestion(assessmentId, questionNumber);
      setQuestions((prev) => prev.map((q) => (q.question_number === questionNumber ? updated : q)));
    } catch (err) {
      const message =
        err instanceof ApiError ? err.message : "Regeneration failed. Please try again.";
      setRowErrors((prev) => ({ ...prev, [questionNumber]: message }));
    } finally {
      setRegeneratingIds((prev) => {
        const next = new Set(prev);
        next.delete(questionNumber);
        return next;
      });
    }
  }

  return (
    <div className="animate-fade-in-up space-y-8">
      <div className="space-y-1.5">
        <h1 className="font-display text-2xl font-semibold tracking-tight text-foreground">
          Questions
        </h1>
        <p className="max-w-xl text-sm text-muted-foreground">
          Generates the actual exam questions from your TOS blueprint using AI — one question per
          slot. This uses the configured AI model and may take a few minutes; each question can
          be regenerated individually afterward.
        </p>
      </div>

      {error && (
        <ErrorBanner message={error.message} onRetry={error.retry} retrying={generating || retryingMissing} />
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
              disabled={!tosExists || locked}
              title={locked ? "Locked while under review" : undefined}
            >
              <Sparkles className="h-4 w-4" aria-hidden="true" />
              {generating ? "Generating…" : questions.length > 0 ? "Regenerate all" : "Generate Questions"}
            </Button>
            {tosExists ? (
              <p className="text-sm text-muted-foreground">
                Will generate <span className="font-medium text-foreground">{totalSlots}</span>{" "}
                questions from your TOS blueprint.
              </p>
            ) : (
              <p className="text-sm text-muted-foreground">
                Generate a{" "}
                <Link href={`/wizard/${assessmentId}/tos`} className="text-primary-strong hover:underline">
                  TOS
                </Link>{" "}
                first — no blueprint to generate from yet.
              </p>
            )}
          </div>

          {generating && (
            <div className="flex items-center gap-3 rounded-lg border border-border bg-surface p-4">
              <Sparkles className="h-5 w-5 shrink-0 animate-pulse text-primary-strong" aria-hidden="true" />
              <p className="text-sm text-foreground">
                Generating questions… this may take a few minutes. Please don&apos;t close this tab.
              </p>
            </div>
          )}

          {!generating && questions.length > 0 && (
            <>
              <div className="flex flex-wrap items-center gap-3 rounded-lg border border-border bg-surface p-4">
                <span className="text-sm font-medium text-foreground">Export</span>
                {EXPORT_FORMATS.map((format) => (
                  <Button
                    key={format}
                    type="button"
                    variant="secondary"
                    className="h-9 px-3 text-xs"
                    onClick={() => void handleExport(format)}
                    loading={exportingFormat === format}
                    disabled={exportingFormat !== null}
                  >
                    <Download className="h-3.5 w-3.5" aria-hidden="true" />
                    {format.toUpperCase()}
                  </Button>
                ))}
                <span className="text-xs text-muted-foreground">
                  Each file includes the questions and an answer key.
                </span>
              </div>

              {exportError && <ErrorBanner message={exportError} />}

              {isComplete ? (
                <div className="rounded-lg border border-border bg-surface p-4">
                  <div className="flex items-center gap-2">
                    <CheckCircle2 className="h-5 w-5 text-success" aria-hidden="true" />
                    <span className="text-sm font-medium text-success">Test set complete</span>
                  </div>
                  <p className="mt-2 text-sm text-muted-foreground">
                    All {questions.length} questions generated, {totalPoints} points total.
                    You&apos;ve finished the syllabus-to-exam workflow.
                  </p>
                </div>
              ) : (
                <div className="rounded-lg border border-warning/30 bg-warning/10 p-4">
                  <div className="flex items-start gap-3">
                    <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-warning" aria-hidden="true" />
                    <div className="flex-1 space-y-2">
                      <p className="text-sm text-foreground">
                        <span className="font-medium">
                          {missingSlots.length} of {totalSlots}
                        </span>{" "}
                        questions could not be generated.
                      </p>
                      <ul className="space-y-0.5 text-xs text-muted-foreground">
                        {missingSlots.slice(0, 8).map((m) => (
                          <li key={m.slot_id}>
                            {m.slot_id} · {m.question_type} · {m.bloom_level}
                          </li>
                        ))}
                        {missingSlots.length > 8 && <li>…and {missingSlots.length - 8} more</li>}
                      </ul>
                      <Button
                        type="button"
                        variant="secondary"
                        className="h-8 px-3 text-xs"
                        onClick={() => void handleRetryMissing()}
                        disabled={locked}
                        loading={retryingMissing}
                      >
                        <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
                        Retry missing ({missingSlots.length})
                      </Button>
                    </div>
                  </div>
                </div>
              )}

              <div className="space-y-6">
                {groups.map(({ type, questions: groupQuestions }) => (
                  <div key={type} className="space-y-3">
                    <div className="flex items-center justify-between border-b border-border pb-2">
                      <h2 className="text-sm font-semibold text-foreground">{type}</h2>
                      <span className="text-xs text-muted-foreground">
                        {groupQuestions.length} question{groupQuestions.length === 1 ? "" : "s"}
                      </span>
                    </div>
                    <div className="space-y-3">
                      {groupQuestions.map((q) => (
                        <QuestionCard
                          key={q.question_number}
                          question={q}
                          regenerating={regeneratingIds.has(q.question_number)}
                          locked={locked}
                          error={rowErrors[q.question_number]}
                          onRegenerate={() => void handleRegenerate(q.question_number)}
                        />
                      ))}
                    </div>
                  </div>
                ))}
              </div>
            </>
          )}

          {!generating && questions.length === 0 && (
            <div className="flex flex-col items-center gap-2 rounded-lg border border-dashed border-border py-12 text-center">
              <HelpCircle className="h-8 w-8 text-muted-foreground" aria-hidden="true" />
              <p className="text-sm text-muted-foreground">No questions generated yet.</p>
            </div>
          )}
        </>
      )}
    </div>
  );
}

function QuestionCard({
  question,
  regenerating,
  locked,
  error,
  onRegenerate,
}: {
  question: QuestionResponse;
  regenerating: boolean;
  locked?: boolean;
  error?: string;
  onRegenerate: () => void;
}) {
  return (
    <div className="space-y-3 rounded-lg border border-border bg-surface p-4">
      <div className="flex items-start justify-between gap-3">
        <div className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted-foreground">
          <span className="font-mono">{question.slot_id}</span>
          <span aria-hidden="true">·</span>
          <span>{question.bloom_level}</span>
          <span aria-hidden="true">·</span>
          <span>{question.points} pts</span>
        </div>
        <button
          type="button"
          onClick={onRegenerate}
          disabled={regenerating || locked}
          aria-label="Regenerate this question"
          title={locked ? "Locked while under review" : "Regenerate this question"}
          className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg text-muted-foreground transition-colors hover:bg-surface-hover hover:text-foreground disabled:cursor-not-allowed disabled:opacity-60"
        >
          <RefreshCw className={cn("h-4 w-4", regenerating && "animate-spin")} aria-hidden="true" />
        </button>
      </div>

      <p className="text-sm font-medium text-foreground">{question.question_text}</p>

      <QuestionContent question={question} />

      {question.outcome_text && (
        <p className="truncate text-xs text-muted-foreground" title={question.outcome_text}>
          {question.outcome_text}
        </p>
      )}

      {error && <ErrorBanner message={error} onRetry={onRegenerate} retrying={regenerating} />}
    </div>
  );
}

function QuestionContent({ question }: { question: QuestionResponse }) {
  if (question.choices && question.choices.length > 0) {
    return (
      <div className="space-y-1.5">
        <ul className="space-y-1 text-sm text-muted-foreground">
          {question.choices.map((choice, i) => (
            <li
              key={i}
              className={cn(
                choice.trim().startsWith(`${question.correct_answer})`) &&
                  "font-medium text-success"
              )}
            >
              {choice}
            </li>
          ))}
        </ul>
        {question.correct_answer && (
          <p className="text-xs text-muted-foreground">
            Correct answer: <span className="font-medium text-foreground">{question.correct_answer}</span>
          </p>
        )}
      </div>
    );
  }

  if (question.answer_key) {
    return (
      <div className="space-y-1">
        <p className="text-xs font-medium text-muted-foreground">Answer key</p>
        <p className="text-sm text-foreground">{question.answer_key}</p>
      </div>
    );
  }

  if (question.sample_answer) {
    return (
      <div className="space-y-1">
        <p className="text-xs font-medium text-muted-foreground">Sample answer</p>
        <p className="text-sm text-foreground">{question.sample_answer}</p>
      </div>
    );
  }

  return null;
}
