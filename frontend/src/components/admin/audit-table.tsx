import { Badge, type BadgeTone } from "@/components/ui/badge";
import { formatDateTime } from "@/lib/format";
import type { AuditLogEntry } from "@/types/admin";

function toneFor(action: string): BadgeTone {
  if (action === "auth.login_failed" || action === "auth.locked" || action.endsWith("deactivated") || action.endsWith("denied"))
    return "danger";
  if (action.startsWith("auth.")) return "neutral";
  if (action.endsWith("created") || action.endsWith("reactivated")) return "success";
  return "primary";
}

function formatValue(v: unknown): string {
  if (v === null || v === undefined) return "—";
  if (Array.isArray(v) && v.length === 2) return `${formatValue(v[0])} → ${formatValue(v[1])}`;
  if (typeof v === "object") {
    return Object.entries(v as Record<string, unknown>)
      .map(([k, val]) => `${k}: ${formatValue(val)}`)
      .join(", ");
  }
  return String(v);
}

function Details({ details }: { details: Record<string, unknown> }) {
  const entries = Object.entries(details);
  if (entries.length === 0) return <span className="text-muted-foreground">—</span>;
  return (
    <dl className="space-y-0.5">
      {entries.map(([k, v]) => (
        <div key={k} className="flex gap-1.5">
          <dt className="shrink-0 text-muted-foreground">{k}:</dt>
          <dd className="break-words text-foreground">{formatValue(v)}</dd>
        </div>
      ))}
    </dl>
  );
}

export function AuditTable({ items }: { items: AuditLogEntry[] }) {
  return (
    <div className="overflow-x-auto rounded-xl border border-border">
      <table className="w-full min-w-[760px] text-sm">
        <thead className="bg-surface text-left text-xs uppercase tracking-wide text-muted-foreground">
          <tr>
            <th className="px-4 py-3 font-semibold">When</th>
            <th className="px-4 py-3 font-semibold">Action</th>
            <th className="px-4 py-3 font-semibold">Actor</th>
            <th className="px-4 py-3 font-semibold">Target</th>
            <th className="px-4 py-3 font-semibold">Details</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-border bg-elevated align-top">
          {items.map((a) => (
            <tr key={a.id}>
              <td className="whitespace-nowrap px-4 py-3 text-xs text-muted-foreground">{formatDateTime(a.created_at)}</td>
              <td className="px-4 py-3">
                <Badge tone={toneFor(a.action)}>{a.action}</Badge>
              </td>
              <td className="px-4 py-3 text-foreground">
                {a.actor_username ?? <span className="text-muted-foreground">{a.actor_id ? `#${a.actor_id}` : "system / CLI"}</span>}
                {a.ip_address && <p className="text-xs text-muted-foreground">{a.ip_address}</p>}
              </td>
              <td className="whitespace-nowrap px-4 py-3 text-xs text-muted-foreground">
                {a.entity ? `${a.entity} #${a.entity_id}` : "—"}
              </td>
              <td className="px-4 py-3 text-xs">
                <Details details={a.details} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
