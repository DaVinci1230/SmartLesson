"use client";

import { ChangeEvent, DragEvent, useEffect, useRef, useState } from "react";
import { useParams, useRouter } from "next/navigation";
import { CheckCircle2, UploadCloud } from "lucide-react";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { ErrorBanner } from "@/components/ui/error-banner";
import { getCourseDetails, getSyllabusOutcomes, putCourseDetails, uploadSyllabus } from "@/lib/api/syllabus";
import { ApiError } from "@/lib/api-client";
import { cn } from "@/lib/utils";
import type { ExamTerm } from "@/types/syllabus";

// UX-only pre-check so a too-large file gets instant feedback instead of a round trip.
// The backend's MAX_SYLLABUS_UPLOAD_MB (core/config.py) is still the authoritative limit
// and is enforced server-side regardless -- surfaced here as a 413 ApiError if it drifts
// from this value.
const MAX_SYLLABUS_UPLOAD_MB = 10;

interface FormFields {
  course_code: string;
  course_title: string;
  semester: string;
  academic_year: string;
  instructor: string;
  total_hours: string;
}

const EMPTY_FORM: FormFields = {
  course_code: "",
  course_title: "",
  semester: "",
  academic_year: "",
  instructor: "",
  total_hours: "",
};

export default function CourseSyllabusStepPage() {
  const router = useRouter();
  const { assessmentId } = useParams<{ assessmentId: string }>();
  const fileInputRef = useRef<HTMLInputElement>(null);

  const [examTerm, setExamTerm] = useState<ExamTerm>("Midterm");
  const [form, setForm] = useState<FormFields>(EMPTY_FORM);
  const [loadingInitial, setLoadingInitial] = useState(true);

  const [dragActive, setDragActive] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadError, setUploadError] = useState<string | null>(null);
  const [extractedCount, setExtractedCount] = useState<number | null>(null);
  const [uploadedFileName, setUploadedFileName] = useState<string | null>(null);

  const [submitting, setSubmitting] = useState(false);
  const [submitError, setSubmitError] = useState<string | null>(null);

  // Prefill from course details already saved for this assessment (e.g. navigating back
  // to a completed step) and from a syllabus already uploaded, so the confirmation
  // banner reappears instead of looking like nothing happened.
  useEffect(() => {
    let cancelled = false;
    (async () => {
      try {
        const details = await getCourseDetails(assessmentId);
        if (!cancelled && details) {
          setForm({
            course_code: details.course_code ?? "",
            course_title: details.course_title ?? "",
            semester: details.semester ?? "",
            academic_year: details.academic_year ?? "",
            instructor: details.instructor ?? "",
            total_hours: details.total_hours ? String(details.total_hours) : "",
          });
          if (details.exam_term) setExamTerm(details.exam_term);
        }
      } catch {
        // Non-critical: worst case the form starts blank.
      }
      try {
        const existing = await getSyllabusOutcomes(assessmentId);
        if (!cancelled && existing.learning_outcomes.length > 0) {
          setExtractedCount(existing.learning_outcomes.length);
          if (existing.exam_term) setExamTerm(existing.exam_term);
        }
      } catch {
        // Non-critical: worst case the upload confirmation just doesn't pre-show.
      }
      if (!cancelled) setLoadingInitial(false);
    })();
    return () => {
      cancelled = true;
    };
  }, [assessmentId]);

  function updateField(field: keyof FormFields, value: string) {
    setForm((prev) => ({ ...prev, [field]: value }));
  }

  function validateFile(file: File): string | null {
    if (!file.name.toLowerCase().endsWith(".pdf") && file.type !== "application/pdf") {
      return "Only PDF files are supported.";
    }
    if (file.size > MAX_SYLLABUS_UPLOAD_MB * 1024 * 1024) {
      return `File exceeds the ${MAX_SYLLABUS_UPLOAD_MB}MB limit.`;
    }
    return null;
  }

  async function handleFile(file: File) {
    setUploadError(null);
    const validationError = validateFile(file);
    if (validationError) {
      setUploadError(validationError);
      return;
    }

    setUploading(true);
    try {
      const result = await uploadSyllabus(assessmentId, file, examTerm);
      setUploadedFileName(file.name);
      setExtractedCount(result.learning_outcomes.length);
      setForm({
        course_code: result.course_code,
        course_title: result.course_title,
        semester: result.semester,
        academic_year: result.academic_year,
        instructor: result.instructor,
        total_hours: result.total_hours ? String(result.total_hours) : "",
      });
    } catch (err) {
      // Covers both the 415/413 pre-flight checks the backend repeats itself, and
      // 422 PDFParsingError messages (e.g. "Gemini did not return valid structured
      // data...") -- ApiError.message already carries the backend's `detail` text.
      setUploadError(err instanceof ApiError ? err.message : "Upload failed. Please try again.");
    } finally {
      setUploading(false);
    }
  }

  function onFileInputChange(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    if (file) void handleFile(file);
    e.target.value = ""; // allow re-selecting the same file after an error
  }

  function onDrop(e: DragEvent<HTMLDivElement>) {
    e.preventDefault();
    setDragActive(false);
    const file = e.dataTransfer.files?.[0];
    if (file) void handleFile(file);
  }

  async function handleNext() {
    setSubmitError(null);
    setSubmitting(true);
    try {
      await putCourseDetails(assessmentId, {
        course_code: form.course_code.trim(),
        course_title: form.course_title.trim(),
        semester: form.semester.trim(),
        academic_year: form.academic_year.trim(),
        instructor: form.instructor.trim(),
        total_hours: Number(form.total_hours) || 0,
        exam_term: examTerm,
      });
      router.push(`/wizard/${assessmentId}/outcomes`);
    } catch (err) {
      setSubmitError(err instanceof ApiError ? err.message : "Something went wrong. Please try again.");
    } finally {
      setSubmitting(false);
    }
  }

  return (
    <div className="animate-fade-in-up space-y-8">
      <div className="space-y-1.5">
        <h1 className="font-display text-2xl font-semibold tracking-tight text-foreground">
          Course &amp; syllabus
        </h1>
        <p className="max-w-xl text-sm text-muted-foreground">
          Upload your syllabus PDF to auto-fill course details and pull in learning outcomes, or
          skip ahead — you can enter everything manually in the next step instead.
        </p>
      </div>

      {submitError && (
        <ErrorBanner message={submitError} onRetry={() => void handleNext()} retrying={submitting} />
      )}

      {loadingInitial ? (
        <p className="text-sm text-muted-foreground">Loading…</p>
      ) : (
        <div className="space-y-8">
          <div className="space-y-2">
            <label className="text-xs font-medium text-muted-foreground">Exam term</label>
            <div
              role="radiogroup"
              aria-label="Exam term"
              className="inline-flex rounded-lg border border-border bg-surface p-1"
            >
              {(["Midterm", "Final"] as const).map((term) => (
                <button
                  key={term}
                  type="button"
                  role="radio"
                  aria-checked={examTerm === term}
                  onClick={() => setExamTerm(term)}
                  className={cn(
                    "rounded-md px-4 py-1.5 text-sm font-medium transition-colors",
                    examTerm === term
                      ? "bg-primary text-primary-foreground"
                      : "text-muted-foreground hover:text-foreground"
                  )}
                >
                  {term}
                </button>
              ))}
            </div>
            <p className="text-xs text-muted-foreground">
              Scopes which learning outcomes get extracted, if your syllabus splits them by exam
              term.
            </p>
          </div>

          <div className="space-y-3">
            <label className="text-xs font-medium text-muted-foreground">Syllabus PDF (optional)</label>

            {uploadError && <ErrorBanner message={uploadError} />}

            <div
              onDragOver={(e) => {
                e.preventDefault();
                setDragActive(true);
              }}
              onDragLeave={() => setDragActive(false)}
              onDrop={onDrop}
              onClick={() => fileInputRef.current?.click()}
              role="button"
              tabIndex={0}
              onKeyDown={(e) => {
                if (e.key === "Enter" || e.key === " ") fileInputRef.current?.click();
              }}
              className={cn(
                "flex cursor-pointer flex-col items-center gap-2 rounded-lg border border-dashed py-10 text-center transition-colors",
                dragActive ? "border-primary bg-primary/5" : "border-border hover:border-border-strong"
              )}
            >
              <input
                ref={fileInputRef}
                type="file"
                accept=".pdf,application/pdf"
                onChange={onFileInputChange}
                className="hidden"
              />
              {uploading ? (
                <>
                  <UploadCloud className="h-8 w-8 animate-pulse text-primary-strong" aria-hidden="true" />
                  <p className="text-sm text-muted-foreground">Extracting details…</p>
                </>
              ) : (
                <>
                  <UploadCloud className="h-8 w-8 text-muted-foreground" aria-hidden="true" />
                  <p className="text-sm text-foreground">
                    Drag and drop your syllabus PDF, or <span className="text-primary-strong">click to browse</span>
                  </p>
                  <p className="text-xs text-muted-foreground">PDF only, up to {MAX_SYLLABUS_UPLOAD_MB}MB</p>
                </>
              )}
            </div>

            {extractedCount !== null && !uploading && (
              <div className="flex items-start gap-3 rounded-lg border border-success/30 bg-success/10 p-3.5 text-sm">
                <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-success" aria-hidden="true" />
                <p className="text-foreground/90">
                  Syllabus details extracted successfully! Found{" "}
                  <span className="font-medium">{extractedCount}</span> learning outcome
                  {extractedCount === 1 ? "" : "s"} for {examTerm}
                  {uploadedFileName ? ` from ${uploadedFileName}` : ""}. Head to the Outcomes step
                  to import them.
                </p>
              </div>
            )}
          </div>

          <div className="space-y-3">
            <label className="text-xs font-medium text-muted-foreground">Course details</label>
            <div className="grid gap-3 rounded-lg border border-border bg-surface p-4 sm:grid-cols-2">
              <Field
                label="Course code"
                value={form.course_code}
                onChange={(v) => updateField("course_code", v)}
              />
              <Field
                label="Course title"
                value={form.course_title}
                onChange={(v) => updateField("course_title", v)}
              />
              <Field
                label="Semester"
                value={form.semester}
                onChange={(v) => updateField("semester", v)}
                placeholder="e.g. 1st"
              />
              <Field
                label="Academic year"
                value={form.academic_year}
                onChange={(v) => updateField("academic_year", v)}
                placeholder="e.g. 2025-2026"
              />
              <Field
                label="Instructor"
                value={form.instructor}
                onChange={(v) => updateField("instructor", v)}
              />
              <Field
                label="Total hours"
                value={form.total_hours}
                onChange={(v) => updateField("total_hours", v)}
                type="number"
              />
            </div>
          </div>

          <div className="flex justify-end border-t border-border pt-6">
            <Button type="button" variant="primary" onClick={() => void handleNext()} loading={submitting}>
              {submitting ? "Saving…" : "Next: Outcomes"}
            </Button>
          </div>
        </div>
      )}
    </div>
  );
}

function Field({
  label,
  value,
  onChange,
  placeholder,
  type = "text",
}: {
  label: string;
  value: string;
  onChange: (value: string) => void;
  placeholder?: string;
  type?: string;
}) {
  const id = `course-${label.toLowerCase().replace(/\s+/g, "-")}`;
  return (
    <div className="space-y-1.5">
      <label className="text-xs font-medium text-muted-foreground" htmlFor={id}>
        {label}
      </label>
      <Input
        id={id}
        value={value}
        onChange={(e) => onChange(e.target.value)}
        placeholder={placeholder}
        type={type}
      />
    </div>
  );
}
