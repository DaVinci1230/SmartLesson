import Link from "next/link";
import { Card } from "@/components/ui/card";
import { cn } from "@/lib/utils";

/** A labelled count tile for role dashboards. Optionally a link or a button. */
export function StatTile({
  label,
  value,
  href,
  onClick,
  active,
  tone = "default",
}: {
  label: string;
  value: number | null | undefined;
  href?: string;
  onClick?: () => void;
  active?: boolean;
  tone?: "default" | "primary" | "danger" | "success";
}) {
  const body = (
    <Card className={cn("space-y-1 p-4 transition-colors", active && "border-primary", (href || onClick) && "hover:border-border-strong")}>
      <p className="text-xs font-medium uppercase tracking-wide text-muted-foreground">{label}</p>
      <p
        className={cn(
          "font-display text-2xl font-semibold tabular-nums",
          tone === "primary" && "text-primary",
          tone === "danger" && "text-danger",
          tone === "success" && "text-success",
          tone === "default" && "text-foreground"
        )}
      >
        {value ?? "—"}
      </p>
    </Card>
  );
  if (href) return <Link href={href} className="block rounded-xl">{body}</Link>;
  if (onClick)
    return (
      <button type="button" onClick={onClick} className="block w-full rounded-xl text-left">
        {body}
      </button>
    );
  return body;
}
