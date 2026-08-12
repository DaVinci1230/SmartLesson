import Link from "next/link";
import { ArrowRight, ClipboardList, BookOpen, Presentation } from "lucide-react";
import { buttonClassName } from "@/components/ui/button";
import { Card, CardDescription, CardTitle } from "@/components/ui/card";
import { cn } from "@/lib/utils";

export default function DashboardPage() {
  return (
    <div className="animate-fade-in-up space-y-8">
      <div className="space-y-2">
        <h1 className="font-display text-2xl font-semibold tracking-tight text-foreground">
          You&apos;re in.
        </h1>
        <p className="max-w-md text-sm text-muted-foreground">
          Pick a module to get started.
        </p>
      </div>

      <div className="grid grid-cols-1 gap-6 sm:grid-cols-2 lg:grid-cols-3">
        <Card className="flex flex-col gap-4">
          <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-primary-muted text-primary">
            <ClipboardList className="h-5 w-5" aria-hidden="true" />
          </div>
          <div className="space-y-1.5">
            <CardTitle>Assessment Generator</CardTitle>
            <CardDescription>
              Turn a syllabus into outcomes, a Table of Specification, and a finished question
              set.
            </CardDescription>
          </div>
          <Link href="/wizard/course-syllabus" className={cn("mt-auto self-start", buttonClassName("primary"))}>
            Start the workflow
            <ArrowRight className="h-4 w-4" aria-hidden="true" />
          </Link>
        </Card>

        <Card aria-disabled="true" className="flex flex-col gap-4 opacity-60">
          <div className="flex items-start justify-between">
            <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-muted text-muted-foreground">
              <BookOpen className="h-5 w-5" aria-hidden="true" />
            </div>
            <span className="rounded-full border border-border bg-surface-hover px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-muted-foreground">
              Coming Soon
            </span>
          </div>
          <div className="space-y-1.5">
            <CardTitle>Lesson Planner</CardTitle>
            <CardDescription>Generate structured lesson plans from your outcomes.</CardDescription>
          </div>
        </Card>

        <Card aria-disabled="true" className="flex flex-col gap-4 opacity-60">
          <div className="flex items-start justify-between">
            <div className="flex h-10 w-10 items-center justify-center rounded-lg bg-muted text-muted-foreground">
              <Presentation className="h-5 w-5" aria-hidden="true" />
            </div>
            <span className="rounded-full border border-border bg-surface-hover px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wide text-muted-foreground">
              Coming Soon
            </span>
          </div>
          <div className="space-y-1.5">
            <CardTitle>Presentation Maker</CardTitle>
            <CardDescription>Turn a lesson plan into a ready-to-teach slide deck.</CardDescription>
          </div>
        </Card>
      </div>
    </div>
  );
}
