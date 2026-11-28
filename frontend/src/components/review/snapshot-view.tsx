import { Card, CardTitle } from "@/components/ui/card";
import { cn } from "@/lib/utils";
import type { ExamSnapshot } from "@/types/review";

const BLOOM_LEVELS = ["Remember", "Understand", "Apply", "Analyze", "Evaluate", "Create"] as const;
const BLOOM_KEYS = ["remember", "understand", "apply", "analyze", "evaluate", "create"] as const;
const LETTERS = ["A", "B", "C", "D"];

function Field({ label, value }: { label: string; value: React.ReactNode }) {
  return (
    <div className="space-y-0.5">
      <dt className="text-xs uppercase tracking-wide text-muted-foreground">{label}</dt>
      <dd className="text-sm text-foreground">{value || <span className="text-muted-foreground">—</span>}</dd>
    </div>
  );
}

/** Read-only rendering of a frozen exam snapshot (exactly what was submitted). */
export function SnapshotView({ snapshot }: { snapshot: ExamSnapshot }) {
  const { course, outcomes, bloom, question_types, tos_slots, questions } = snapshot;
  const slotById = new Map(tos_slots.map((s) => [s.slot_id, s]));
  const ordered = [...outcomes].sort((a, b) => a.sort_order - b.sort_order);

  // TOS matrix: outcome x bloom level -> item count (and points).
  const matrix = new Map<number, Record<string, { items: number; points: number }>>();
  for (const s of tos_slots) {
    const row = matrix.get(s.outcome_id) ?? {};
    const cell = row[s.bloom_level] ?? { items: 0, points: 0 };
    cell.items += 1;
    cell.points += s.points;
    row[s.bloom_level] = cell;
    matrix.set(s.outcome_id, row);
  }
  const totalPoints = tos_slots.reduce((sum, s) => sum + s.points, 0);
  const colTotals = BLOOM_LEVELS.map((b) => tos_slots.filter((s) => s.bloom_level === b).length);

  return (
    <div className="space-y-6">
      <Card className="space-y-4">
        <CardTitle>Course details</CardTitle>
        <dl className="grid grid-cols-2 gap-4 sm:grid-cols-4">
          <Field label="Code" value={course.course_code} />
          <Field label="Title" value={course.course_title} />
          <Field label="Exam term" value={course.exam_term} />
          <Field label="Instructor" value={course.instructor} />
          <Field label="Semester" value={course.semester} />
          <Field label="Academic year" value={course.academic_year} />
          <Field label="Total hours" value={course.total_hours} />
          <Field label="Items / points" value={`${tos_slots.length} items · ${totalPoints} pts`} />
        </dl>
      </Card>

      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <Card className="space-y-3 lg:col-span-2">
          <CardTitle>Learning outcomes</CardTitle>
          <ol className="space-y-2 text-sm">
            {ordered.map((o, i) => (
              <li key={o.id} className="flex gap-3">
                <span className="w-6 shrink-0 text-muted-foreground">{o.code || i + 1}.</span>
                <span className="flex-1 text-foreground">{o.description}</span>
                <span className="shrink-0 tabular-nums text-muted-foreground">{o.hours} h</span>
              </li>
            ))}
          </ol>
        </Card>
        <Card className="space-y-3">
          <CardTitle>Bloom weights</CardTitle>
          {bloom ? (
            <ul className="space-y-1.5 text-sm">
              {BLOOM_KEYS.map((k, i) => (
                <li key={k} className="flex items-center gap-2">
                  <span className="w-24 text-muted-foreground">{BLOOM_LEVELS[i]}</span>
                  <span className="h-1.5 flex-1 overflow-hidden rounded-full bg-muted">
                    <span className="block h-full rounded-full bg-primary" style={{ width: `${bloom[k]}%` }} />
                  </span>
                  <span className="w-10 text-right tabular-nums text-foreground">{bloom[k]}%</span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="text-sm text-muted-foreground">Not set.</p>
          )}
          <div className="border-t border-border pt-3">
            <p className="mb-1.5 text-xs uppercase tracking-wide text-muted-foreground">Question types</p>
            <ul className="space-y-1 text-sm">
              {question_types.map((qt) => (
                <li key={qt.question_type} className="flex justify-between gap-2">
                  <span className="text-foreground">{qt.display_label}</span>
                  <span className="tabular-nums text-muted-foreground">
                    {qt.item_count} × {qt.points_per_item} pt
                  </span>
                </li>
              ))}
            </ul>
          </div>
        </Card>
      </div>

      <Card className="space-y-3">
        <CardTitle>Table of Specifications</CardTitle>
        <div className="overflow-x-auto">
          <table className="w-full min-w-[640px] text-sm">
            <thead className="text-left text-xs uppercase tracking-wide text-muted-foreground">
              <tr className="border-b border-border">
                <th className="py-2 pr-3 font-semibold">Outcome</th>
                {BLOOM_LEVELS.map((b) => (
                  <th key={b} className="px-2 py-2 text-center font-semibold">{b}</th>
                ))}
                <th className="px-2 py-2 text-center font-semibold">Items</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border">
              {ordered.map((o, i) => {
                const row = matrix.get(o.id) ?? {};
                const total = Object.values(row).reduce((n, c) => n + c.items, 0);
                return (
                  <tr key={o.id}>
                    <td className="max-w-xs py-2 pr-3 text-foreground">
                      <span className="text-muted-foreground">{o.code || i + 1}.</span> {o.description}
                    </td>
                    {BLOOM_LEVELS.map((b) => (
                      <td key={b} className="px-2 py-2 text-center tabular-nums text-foreground">
                        {row[b]?.items ? (
                          <span title={`${row[b].points} pts`}>{row[b].items}</span>
                        ) : (
                          <span className="text-muted-foreground">·</span>
                        )}
                      </td>
                    ))}
                    <td className="px-2 py-2 text-center font-medium tabular-nums text-foreground">{total}</td>
                  </tr>
                );
              })}
              <tr className="font-medium">
                <td className="py-2 pr-3 text-foreground">Total</td>
                {colTotals.map((n, i) => (
                  <td key={BLOOM_LEVELS[i]} className="px-2 py-2 text-center tabular-nums text-foreground">{n}</td>
                ))}
                <td className="px-2 py-2 text-center tabular-nums text-foreground">{tos_slots.length}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </Card>

      <section className="space-y-3">
        <h2 className="font-display text-lg font-semibold text-foreground">Questions ({questions.length})</h2>
        <ol className="space-y-3">
          {questions.map((q) => {
            const slot = slotById.get(q.slot_id);
            return (
              <li key={q.question_number}>
                <Card className="space-y-3 p-5">
                  <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-xs text-muted-foreground">
                    <span className="font-semibold text-foreground">Q{q.question_number}</span>
                    {slot && (
                      <>
                        <span>{slot.display_label}</span>
                        <span>·</span>
                        <span>{slot.bloom_level}</span>
                        <span>·</span>
                        <span>{slot.points} pt{slot.points === 1 ? "" : "s"}</span>
                        <span className="hidden truncate sm:inline">· {slot.outcome_text}</span>
                      </>
                    )}
                  </div>
                  <p className="whitespace-pre-wrap text-sm text-foreground">{q.stem}</p>
                  {q.choices && q.choices.length > 0 && (
                    <ul className="space-y-1">
                      {q.choices.map((c, i) => {
                        const correct = q.correct_answer === LETTERS[i];
                        return (
                          <li
                            key={i}
                            className={cn(
                              "flex gap-2 rounded-md px-2.5 py-1.5 text-sm",
                              correct ? "bg-success/10 font-medium text-foreground" : "text-foreground/90"
                            )}
                          >
                            <span className="w-4 shrink-0">{LETTERS[i]}.</span>
                            <span className="flex-1">{c}</span>
                            {correct && <span className="shrink-0 text-xs font-semibold text-success">Correct</span>}
                          </li>
                        );
                      })}
                    </ul>
                  )}
                  {(q.answer_key || q.sample_answer) && (
                    <div className="space-y-1 rounded-md border border-border bg-surface p-3 text-sm">
                      {q.answer_key && (
                        <p>
                          <span className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Answer key / rubric: </span>
                          <span className="whitespace-pre-wrap text-foreground">{q.answer_key}</span>
                        </p>
                      )}
                      {q.sample_answer && (
                        <p>
                          <span className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">Sample answer: </span>
                          <span className="whitespace-pre-wrap text-foreground">{q.sample_answer}</span>
                        </p>
                      )}
                    </div>
                  )}
                </Card>
              </li>
            );
          })}
        </ol>
      </section>
    </div>
  );
}
