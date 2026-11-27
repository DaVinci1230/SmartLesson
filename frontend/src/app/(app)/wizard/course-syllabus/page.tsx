import { redirect } from "next/navigation";

/** This wizard is now per-assessment, under /wizard/[assessmentId]/... — there's no
 * assessment to resume here, so send the user to the dashboard to pick or start one. */
export default function LegacyCourseSyllabusRedirect() {
  redirect("/dashboard");
}
