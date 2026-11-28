"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import { GraduationCap, Pencil, Plus, Power } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { ErrorBanner } from "@/components/ui/error-banner";
import { Input } from "@/components/ui/input";
import { Modal } from "@/components/ui/modal";
import { createProgram, listPrograms, setProgramActive, updateProgram } from "@/lib/api/admin";
import { ApiError } from "@/lib/api-client";
import type { Program } from "@/types/admin";

const errMsg = (err: unknown, fallback: string) => (err instanceof ApiError ? err.message : fallback);

function ProgramFormDialog({
  open,
  editing,
  onClose,
  onSaved,
}: {
  open: boolean;
  editing: Program | null;
  onClose: () => void;
  onSaved: () => void;
}) {
  const [code, setCode] = useState("");
  const [name, setName] = useState("");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!open) return;
    setCode(editing?.code ?? "");
    setName(editing?.name ?? "");
    setError(null);
  }, [open, editing]);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    if (!code.trim() || !name.trim()) return setError("Code and name are both required.");
    setSaving(true);
    try {
      const body = { code: code.trim().toUpperCase(), name: name.trim() };
      if (editing) await updateProgram(editing.id, body);
      else await createProgram(body);
      onSaved();
    } catch (err) {
      setError(errMsg(err, "Couldn't save this program."));
    } finally {
      setSaving(false);
    }
  }

  return (
    <Modal open={open} title={editing ? `Edit ${editing.code}` : "New program"} onClose={onClose}>
      <form onSubmit={handleSubmit} className="space-y-4" noValidate>
        <div className="space-y-1.5">
          <label htmlFor="p-code" className="text-sm font-medium text-foreground">
            Code
          </label>
          <Input
            id="p-code"
            autoFocus
            placeholder="e.g. BSIT"
            value={code}
            maxLength={20}
            onChange={(e) => setCode(e.target.value.toUpperCase())}
            autoComplete="off"
          />
          <p className="text-xs text-muted-foreground">Letters, numbers and dashes. Stored in uppercase; must be unique.</p>
        </div>
        <div className="space-y-1.5">
          <label htmlFor="p-name" className="text-sm font-medium text-foreground">
            Name
          </label>
          <Input
            id="p-name"
            placeholder="e.g. Bachelor of Science in Information Technology"
            value={name}
            onChange={(e) => setName(e.target.value)}
            autoComplete="off"
          />
        </div>
        {error && <p className="text-sm text-danger">{error}</p>}
        <div className="flex justify-end gap-3 pt-2">
          <Button type="button" variant="secondary" onClick={onClose} disabled={saving}>
            Cancel
          </Button>
          <Button type="submit" loading={saving}>
            {editing ? "Save changes" : "Create program"}
          </Button>
        </div>
      </form>
    </Modal>
  );
}

export default function AdminProgramsPage() {
  const [programs, setPrograms] = useState<Program[] | null>(null);
  const [loadError, setLoadError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [formOpen, setFormOpen] = useState(false);
  const [editing, setEditing] = useState<Program | null>(null);
  const [toggling, setToggling] = useState<Program | null>(null);
  const [working, setWorking] = useState(false);

  const load = useCallback(() => {
    setLoadError(null);
    listPrograms()
      .then(setPrograms)
      .catch((err) => setLoadError(errMsg(err, "Couldn't load programs.")));
  }, []);

  useEffect(load, [load]);

  async function confirmToggle() {
    if (!toggling) return;
    setActionError(null);
    setWorking(true);
    try {
      await setProgramActive(toggling.id, !toggling.is_active);
      load();
    } catch (err) {
      setActionError(errMsg(err, "That action failed."));
    } finally {
      setWorking(false);
      setToggling(null);
    }
  }

  return (
    <div className="animate-fade-in-up space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div className="space-y-1">
          <h1 className="font-display text-2xl font-semibold tracking-tight text-foreground">Programs</h1>
          <p className="text-sm text-muted-foreground">
            Faculty and program heads each belong to one program. A program can have one active program head.
          </p>
        </div>
        <Button
          type="button"
          onClick={() => {
            setEditing(null);
            setFormOpen(true);
          }}
        >
          <Plus className="h-4 w-4" aria-hidden="true" />
          New program
        </Button>
      </div>

      {loadError && <ErrorBanner message={loadError} onRetry={load} />}
      {actionError && <ErrorBanner message={actionError} />}

      {programs === null && !loadError ? (
        <p className="text-sm text-muted-foreground">Loading programs…</p>
      ) : programs && programs.length === 0 ? (
        <Card className="flex flex-col items-center gap-2 py-10 text-center">
          <GraduationCap className="h-8 w-8 text-muted-foreground" aria-hidden="true" />
          <p className="text-sm text-muted-foreground">No programs yet. Create one (e.g. BSIT) before adding faculty.</p>
        </Card>
      ) : programs ? (
        <div className="overflow-x-auto rounded-xl border border-border">
          <table className="w-full min-w-[640px] text-sm">
            <thead className="bg-surface text-left text-xs uppercase tracking-wide text-muted-foreground">
              <tr>
                <th className="px-4 py-3 font-semibold">Program</th>
                <th className="px-4 py-3 font-semibold">Program head</th>
                <th className="px-4 py-3 font-semibold">Active users</th>
                <th className="px-4 py-3 font-semibold">Status</th>
                <th className="px-4 py-3 text-right font-semibold">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border bg-elevated">
              {programs.map((p) => (
                <tr key={p.id} className={p.is_active ? "" : "opacity-60"}>
                  <td className="px-4 py-3">
                    <p className="font-medium text-foreground">{p.code}</p>
                    <p className="text-xs text-muted-foreground">{p.name}</p>
                  </td>
                  <td className="px-4 py-3 text-foreground">
                    {p.program_head ?? <span className="text-muted-foreground">None assigned</span>}
                  </td>
                  <td className="px-4 py-3 text-foreground">{p.active_user_count}</td>
                  <td className="px-4 py-3">
                    {p.is_active ? <Badge tone="success">Active</Badge> : <Badge>Inactive</Badge>}
                  </td>
                  <td className="px-4 py-3">
                    <div className="flex justify-end gap-1">
                      <button
                        type="button"
                        aria-label="Edit"
                        title="Edit"
                        onClick={() => {
                          setEditing(p);
                          setFormOpen(true);
                        }}
                        className="flex h-8 w-8 items-center justify-center rounded-lg text-muted-foreground transition-colors hover:bg-surface-hover hover:text-foreground"
                      >
                        <Pencil className="h-4 w-4" />
                      </button>
                      <button
                        type="button"
                        aria-label={p.is_active ? "Deactivate" : "Reactivate"}
                        title={p.is_active ? "Deactivate" : "Reactivate"}
                        onClick={() => setToggling(p)}
                        className="flex h-8 w-8 items-center justify-center rounded-lg text-muted-foreground transition-colors hover:bg-surface-hover hover:text-danger"
                      >
                        <Power className="h-4 w-4" />
                      </button>
                    </div>
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : null}

      <ProgramFormDialog
        open={formOpen}
        editing={editing}
        onClose={() => setFormOpen(false)}
        onSaved={() => {
          setFormOpen(false);
          load();
        }}
      />

      <ConfirmDialog
        open={toggling !== null}
        title={toggling?.is_active ? `Deactivate ${toggling?.code}?` : `Reactivate ${toggling?.code}?`}
        message={
          toggling?.is_active
            ? "Only possible when no active users belong to it. Inactive programs can't be assigned to users."
            : "Users can be assigned to this program again."
        }
        confirmLabel={toggling?.is_active ? "Deactivate" : "Reactivate"}
        confirming={working}
        onConfirm={() => void confirmToggle()}
        onCancel={() => setToggling(null)}
      />
    </div>
  );
}
