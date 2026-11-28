import type { Role } from "@/types/auth";

export const ROLES: Role[] = [
  "admin",
  "faculty",
  "program_head",
  "qa_officer",
  "academic_office",
  "custodian",
];

export const ROLE_LABEL: Record<Role, string> = {
  admin: "Administrator",
  faculty: "Faculty",
  program_head: "Program Head",
  qa_officer: "QA Officer",
  academic_office: "Academic Office",
  custodian: "Custodian",
};

/** Roles that belong to exactly one program (backend: ck_users_program_by_role). */
export const PROGRAM_ROLES: Role[] = ["faculty", "program_head"];

/** Roles that may author assessments — program heads have every faculty capability. */
export const AUTHOR_ROLES: Role[] = ["faculty", "program_head"];

/** Roles that will act on submissions in the review workflow (Phase B+). */
export const REVIEWER_ROLES: Role[] = ["program_head", "qa_officer", "academic_office", "custodian"];

/** Roles with a review stage (custodian works the print queue instead). */
export const ACTIVE_REVIEWER_ROLES: Role[] = ["program_head", "qa_officer", "academic_office"];

export const ADMIN_ROLES: Role[] = ["admin"];

/** Where each role lands after login (and where a blocked page bounces it). */
export function homeForRole(role: Role): string {
  if (role === "admin") return "/admin";
  if (AUTHOR_ROLES.includes(role)) return "/dashboard";
  if (role === "custodian") return "/print-queue";
  return "/reviews";
}
