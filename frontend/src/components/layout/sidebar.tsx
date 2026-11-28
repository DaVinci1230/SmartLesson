"use client";

import { useEffect, useState } from "react";
import Link from "next/link";
import { usePathname } from "next/navigation";
import {
  BookOpen,
  ClipboardCheck,
  ClipboardList,
  GraduationCap,
  Hand,
  History,
  LayoutDashboard,
  Presentation,
  Printer,
  ScrollText,
  Users,
} from "lucide-react";
import { cn } from "@/lib/utils";
import { useCurrentUser } from "@/lib/session";
import { getReviewCounts } from "@/lib/api/reviews";
import { getPrintCounts } from "@/lib/api/print-queue";
import { DATA_CHANGED_EVENT } from "@/lib/api-client";
import { ACTIVE_REVIEWER_ROLES } from "@/lib/roles";
import type { Role } from "@/types/auth";

interface NavItem {
  label: string;
  href: string;
  icon: typeof LayoutDashboard;
  /** Route prefix used to decide "active" — defaults to an exact match on `href`. */
  matchPrefix?: string;
  /** Exact-match only (for a section root like /admin that prefixes its children). */
  exact?: boolean;
  disabled?: boolean;
}

const AUTHOR_NAV: NavItem[] = [
  { label: "Dashboard", href: "/dashboard", icon: LayoutDashboard },
  {
    // The wizard is per-assessment (/wizard/[assessmentId]/...), so this points at
    // the dashboard's assessment list/"New assessment" button.
    label: "Assessment Generator",
    href: "/dashboard",
    icon: ClipboardList,
    matchPrefix: "/wizard",
  },
  { label: "Lesson Planner", href: "/lesson-planner", icon: BookOpen, disabled: true },
  { label: "Presentation Maker", href: "/presentation-maker", icon: Presentation, disabled: true },
  { label: "History", href: "/history", icon: History, disabled: true },
];

const REVIEWS: NavItem = { label: "Reviews", href: "/reviews", icon: ClipboardCheck };
const PRINT_QUEUE: NavItem = { label: "Print Queue", href: "/print-queue", icon: Printer };

const ADMIN_NAV: NavItem[] = [
  { label: "Overview", href: "/admin", icon: LayoutDashboard, exact: true },
  { label: "Users", href: "/admin/users", icon: Users },
  { label: "Programs", href: "/admin/programs", icon: GraduationCap },
  { label: "Review Claims", href: "/admin/claims", icon: Hand },
  { label: "Audit Log", href: "/admin/audit-log", icon: ScrollText },
];

/** Only what the role may access — mirrors the route guards in each area's layout. */
function navFor(role: Role): NavItem[] {
  switch (role) {
    case "admin":
      return ADMIN_NAV;
    case "faculty":
      return AUTHOR_NAV;
    case "program_head":
      return [...AUTHOR_NAV.slice(0, 2), REVIEWS, ...AUTHOR_NAV.slice(2)];
    case "custodian":
      return [PRINT_QUEUE];
    default:
      return [REVIEWS];
  }
}

/** Items waiting at the user's stage: review queue, or print queue for custodians. */
function useWaitingCount(kind: "review" | "print" | null): number | null {
  const [count, setCount] = useState<number | null>(null);
  useEffect(() => {
    if (!kind) return;
    const load = () =>
      (kind === "print" ? getPrintCounts() : getReviewCounts())
        .then((c) => setCount(c.waiting))
        .catch(() => undefined);
    load();
    window.addEventListener(DATA_CHANGED_EVENT, load);
    const timer = window.setInterval(load, 60_000);
    return () => {
      window.removeEventListener(DATA_CHANGED_EVENT, load);
      window.clearInterval(timer);
    };
  }, [kind]);
  return count;
}

/** Fixed-width left navigation for every authenticated route. */
export function Sidebar() {
  const pathname = usePathname();
  const user = useCurrentUser();
  const waiting = useWaitingCount(
    ACTIVE_REVIEWER_ROLES.includes(user.role) ? "review" : user.role === "custodian" ? "print" : null
  );

  return (
    <aside className="sticky top-16 h-[calc(100vh-4rem)] w-60 shrink-0 border-r border-border bg-surface">
      <nav aria-label="Main" className="flex h-full flex-col gap-1 p-4">
        {navFor(user.role).map((item) => {
          const target = item.matchPrefix ?? item.href;
          const isActive = item.exact ? pathname === target : pathname?.startsWith(target) ?? false;
          const Icon = item.icon;

          if (item.disabled) {
            return (
              <span
                key={item.href}
                aria-disabled="true"
                className="flex cursor-not-allowed items-center justify-between gap-2 rounded-lg px-3 py-2.5 text-sm font-medium text-muted-foreground opacity-60"
              >
                <span className="flex items-center gap-2.5">
                  <Icon className="h-4 w-4" aria-hidden="true" />
                  {item.label}
                </span>
                <span className="rounded-full border border-border bg-surface-hover px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-muted-foreground">
                  Coming Soon
                </span>
              </span>
            );
          }

          return (
            <Link
              key={`${item.label}-${item.href}`}
              href={item.href}
              className={cn(
                "flex items-center gap-2.5 rounded-lg px-3 py-2.5 text-sm font-medium transition-colors",
                isActive
                  ? "bg-primary text-primary-foreground"
                  : "text-muted-foreground hover:bg-surface-hover hover:text-foreground"
              )}
            >
              <Icon className="h-4 w-4" aria-hidden="true" />
              <span className="flex-1">{item.label}</span>
              {(item.href === "/reviews" || item.href === "/print-queue") && waiting !== null && waiting > 0 && (
                <span
                  className={cn(
                    "rounded-full px-2 py-0.5 text-xs font-semibold tabular-nums",
                    isActive ? "bg-primary-foreground/20 text-primary-foreground" : "bg-primary-muted text-primary"
                  )}
                  aria-label={`${waiting} waiting`}
                >
                  {waiting}
                </span>
              )}
            </Link>
          );
        })}
      </nav>
    </aside>
  );
}
