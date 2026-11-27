/**
 * Single helper every assessment-scoped lib/api/*.ts call site builds its path
 * through, so there's exactly one place that knows the /api/assessments/{id}/...
 * shape. assessmentId is always passed in by the caller, which always gets it
 * from the URL (the [assessmentId] route segment) -- never from localStorage.
 */
export function assessmentPath(assessmentId: string | number, suffix: string): string {
  return `/api/assessments/${assessmentId}${suffix}`;
}
