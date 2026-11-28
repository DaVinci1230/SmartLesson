import { CheckCircle2, Circle } from "lucide-react";
import type { ChecklistItem } from "@/types/submission";

export function ReadinessChecklist({ items }: { items: ChecklistItem[] }) {
  return (
    <ul className="space-y-2" aria-label="Submission checklist">
      {items.map((item) => (
        <li key={item.key} className="flex items-start gap-2 text-sm">
          {item.ok ? (
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-success" aria-label="Done" />
          ) : (
            <Circle className="mt-0.5 h-4 w-4 shrink-0 text-muted-foreground" aria-label="Not done" />
          )}
          <span>
            <span className={item.ok ? "text-foreground" : "text-foreground/90"}>{item.label}</span>
            {!item.ok && item.detail && <span className="block text-xs text-muted-foreground">{item.detail}</span>}
          </span>
        </li>
      ))}
    </ul>
  );
}
