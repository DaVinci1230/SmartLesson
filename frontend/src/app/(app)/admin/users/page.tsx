"use client";

import { FormEvent, useCallback, useEffect, useState } from "react";
import { KeyRound, Pencil, Plus, Power, Search, Users } from "lucide-react";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { ErrorBanner } from "@/components/ui/error-banner";
import { Input } from "@/components/ui/input";
import { Modal } from "@/components/ui/modal";
import { Select } from "@/components/ui/select";
import { TempPasswordDialog } from "@/components/admin/temp-password-dialog";
import {
  createUser,
  listPrograms,
  listUsers,
  resetUserPassword,
  setUserActive,
  updateUser,
} from "@/lib/api/admin";
import { ApiError } from "@/lib/api-client";
import { formatDateTime } from "@/lib/format";
import { PROGRAM_ROLES, ROLES, ROLE_LABEL } from "@/lib/roles";
import { useCurrentUser } from "@/lib/session";
import type { AdminUser, Program, UserFilters } from "@/types/admin";
import type { Role } from "@/types/auth";

const errMsg = (err: unknown, fallback: string) => (err instanceof ApiError ? err.message : fallback);

// ------------------------------------------------------------------ form dialog

function UserFormDialog({
  open,
  editing,
  programs,
  onClose,
  onSaved,
}: {
  open: boolean;
  editing: AdminUser | null;
  programs: Program[];
  onClose: () => void;
  onSaved: (result: { user: AdminUser; temporaryPassword?: string }) => void;
}) {
  const [username, setUsername] = useState("");
  const [fullName, setFullName] = useState("");
  const [role, setRole] = useState<Role>("faculty");
  const [programId, setProgramId] = useState<string>("");
  const [error, setError] = useState<string | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!open) return;
    setUsername(editing?.username ?? "");
    setFullName(editing?.full_name ?? "");
    setRole(editing?.role ?? "faculty");
    setProgramId(editing?.program ? String(editing.program.id) : "");
    setError(null);
  }, [open, editing]);

  const needsProgram = PROGRAM_ROLES.includes(role);
  // Inactive programs can't take new members, but keep the user's current one selectable.
  const programOptions = programs.filter((p) => p.is_active || p.id === editing?.program?.id);

  async function handleSubmit(e: FormEvent) {
    e.preventDefault();
    setError(null);
    if (needsProgram && !programId) return setError("Choose a program for faculty and program heads.");
    const body = {
      full_name: fullName.trim(),
      role,
      program_id: needsProgram ? Number(programId) : null,
    };
    setSaving(true);
    try {
      if (editing) {
        onSaved({ user: await updateUser(editing.id, body) });
      } else {
        const res = await createUser({ ...body, username: username.trim() });
        onSaved({ user: res.user, temporaryPassword: res.temporary_password });
      }
    } catch (err) {
      setError(errMsg(err, "Couldn't save this user."));
    } finally {
      setSaving(false);
    }
  }

  return (
    <Modal open={open} title={editing ? `Edit ${editing.username}` : "New user"} onClose={onClose}>
      <form onSubmit={handleSubmit} className="space-y-4" noValidate>
        {!editing && (
          <div className="space-y-1.5">
            <label htmlFor="u-username" className="text-sm font-medium text-foreground">
              Username
            </label>
            <Input
              id="u-username"
              autoFocus
              value={username}
              onChange={(e) => setUsername(e.target.value)}
              placeholder="e.g. jdelacruz"
              autoComplete="off"
            />
            <p className="text-xs text-muted-foreground">
              Letters, numbers, dot, dash, underscore. Not case-sensitive. Can&apos;t be changed later.
            </p>
          </div>
        )}
        <div className="space-y-1.5">
          <label htmlFor="u-name" className="text-sm font-medium text-foreground">
            Full name
          </label>
          <Input id="u-name" value={fullName} onChange={(e) => setFullName(e.target.value)} autoComplete="off" />
        </div>
        <div className="space-y-1.5">
          <label htmlFor="u-role" className="text-sm font-medium text-foreground">
            Role
          </label>
          <Select id="u-role" value={role} onChange={(e) => setRole(e.target.value as Role)}>
            {ROLES.map((r) => (
              <option key={r} value={r}>
                {ROLE_LABEL[r]}
              </option>
            ))}
          </Select>
        </div>
        {needsProgram && (
          <div className="space-y-1.5">
            <label htmlFor="u-program" className="text-sm font-medium text-foreground">
              Program
            </label>
            <Select id="u-program" value={programId} onChange={(e) => setProgramId(e.target.value)}>
              <option value="">Select a program…</option>
              {programOptions.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.code} — {p.name}
                  {p.is_active ? "" : " (inactive)"}
                </option>
              ))}
            </Select>
            {role === "program_head" && (
              <p className="text-xs text-muted-foreground">Each program can have only one active program head.</p>
            )}
          </div>
        )}
        {error && <p className="text-sm text-danger">{error}</p>}
        <div className="flex justify-end gap-3 pt-2">
          <Button type="button" variant="secondary" onClick={onClose} disabled={saving}>
            Cancel
          </Button>
          <Button type="submit" variant="primary" loading={saving}>
            {editing ? "Save changes" : "Create user"}
          </Button>
        </div>
      </form>
    </Modal>
  );
}

// ------------------------------------------------------------------ page

type PendingAction = { kind: "toggle" | "reset"; user: AdminUser } | null;

export default function AdminUsersPage() {
  const me = useCurrentUser();
  const [users, setUsers] = useState<AdminUser[] | null>(null);
  const [programs, setPrograms] = useState<Program[]>([]);
  const [filters, setFilters] = useState<UserFilters>({ role: "", program_id: "", is_active: "", q: "" });
  const [loadError, setLoadError] = useState<string | null>(null);
  const [actionError, setActionError] = useState<string | null>(null);
  const [formOpen, setFormOpen] = useState(false);
  const [editing, setEditing] = useState<AdminUser | null>(null);
  const [pending, setPending] = useState<PendingAction>(null);
  const [working, setWorking] = useState(false);
  const [temp, setTemp] = useState<{ username: string; password: string; reason: "created" | "reset" } | null>(null);

  const load = useCallback(() => {
    setLoadError(null);
    listUsers(filters)
      .then(setUsers)
      .catch((err) => setLoadError(errMsg(err, "Couldn't load users.")));
  }, [filters]);

  useEffect(() => {
    const t = setTimeout(load, 200); // light debounce for the search box
    return () => clearTimeout(t);
  }, [load]);

  useEffect(() => {
    listPrograms()
      .then(setPrograms)
      .catch(() => setPrograms([]));
  }, []);

  async function runPending() {
    if (!pending) return;
    setActionError(null);
    setWorking(true);
    try {
      if (pending.kind === "toggle") {
        await setUserActive(pending.user.id, !pending.user.is_active);
      } else {
        const res = await resetUserPassword(pending.user.id);
        setTemp({ username: res.user.username, password: res.temporary_password, reason: "reset" });
      }
      setPending(null);
      load();
    } catch (err) {
      setActionError(errMsg(err, "That action failed."));
      setPending(null);
    } finally {
      setWorking(false);
    }
  }

  return (
    <div className="animate-fade-in-up space-y-6">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <div className="space-y-1">
          <h1 className="font-display text-2xl font-semibold tracking-tight text-foreground">Users</h1>
          <p className="text-sm text-muted-foreground">
            Create accounts, assign roles and programs, and reset passwords.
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
          New user
        </Button>
      </div>

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-4">
        <div className="relative sm:col-span-1">
          <Search className="pointer-events-none absolute left-3 top-1/2 h-4 w-4 -translate-y-1/2 text-muted-foreground" />
          <Input
            aria-label="Search users"
            placeholder="Search name or username"
            className="pl-9"
            value={filters.q}
            onChange={(e) => setFilters((f) => ({ ...f, q: e.target.value }))}
          />
        </div>
        <Select
          aria-label="Filter by role"
          value={filters.role}
          onChange={(e) => setFilters((f) => ({ ...f, role: e.target.value as Role | "" }))}
        >
          <option value="">All roles</option>
          {ROLES.map((r) => (
            <option key={r} value={r}>
              {ROLE_LABEL[r]}
            </option>
          ))}
        </Select>
        <Select
          aria-label="Filter by program"
          value={filters.program_id}
          onChange={(e) => setFilters((f) => ({ ...f, program_id: e.target.value ? Number(e.target.value) : "" }))}
        >
          <option value="">All programs</option>
          {programs.map((p) => (
            <option key={p.id} value={p.id}>
              {p.code}
            </option>
          ))}
        </Select>
        <Select
          aria-label="Filter by status"
          value={filters.is_active}
          onChange={(e) => setFilters((f) => ({ ...f, is_active: e.target.value as UserFilters["is_active"] }))}
        >
          <option value="">Active and inactive</option>
          <option value="true">Active only</option>
          <option value="false">Inactive only</option>
        </Select>
      </div>

      {loadError && <ErrorBanner message={loadError} onRetry={load} />}
      {actionError && <ErrorBanner message={actionError} />}

      {users === null && !loadError ? (
        <p className="text-sm text-muted-foreground">Loading users…</p>
      ) : users && users.length === 0 ? (
        <Card className="flex flex-col items-center gap-2 py-10 text-center">
          <Users className="h-8 w-8 text-muted-foreground" aria-hidden="true" />
          <p className="text-sm text-muted-foreground">No users match these filters.</p>
        </Card>
      ) : users ? (
        <div className="overflow-x-auto rounded-xl border border-border">
          <table className="w-full min-w-[720px] text-sm">
            <thead className="bg-surface text-left text-xs uppercase tracking-wide text-muted-foreground">
              <tr>
                <th className="px-4 py-3 font-semibold">User</th>
                <th className="px-4 py-3 font-semibold">Role</th>
                <th className="px-4 py-3 font-semibold">Program</th>
                <th className="px-4 py-3 font-semibold">Status</th>
                <th className="px-4 py-3 font-semibold">Last login</th>
                <th className="px-4 py-3 text-right font-semibold">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-border bg-elevated">
              {users.map((u) => {
                const locked = Boolean(u.locked_until); // backend only sends it while the lock is in force
                const isSelf = u.id === me.id;
                return (
                  <tr key={u.id} className={u.is_active ? "" : "opacity-60"}>
                    <td className="px-4 py-3">
                      <p className="font-medium text-foreground">
                        {u.full_name}
                        {isSelf && <span className="ml-1.5 text-xs text-muted-foreground">(you)</span>}
                      </p>
                      <p className="text-xs text-muted-foreground">{u.username}</p>
                    </td>
                    <td className="px-4 py-3 text-foreground">{ROLE_LABEL[u.role]}</td>
                    <td className="px-4 py-3 text-foreground">{u.program?.code ?? "—"}</td>
                    <td className="px-4 py-3">
                      <div className="flex flex-wrap gap-1.5">
                        {u.is_active ? <Badge tone="success">Active</Badge> : <Badge>Inactive</Badge>}
                        {locked && <Badge tone="danger">Locked</Badge>}
                        {u.must_change_password && <Badge tone="primary">Temp password</Badge>}
                      </div>
                    </td>
                    <td className="px-4 py-3 text-xs text-muted-foreground">{formatDateTime(u.last_login_at)}</td>
                    <td className="px-4 py-3">
                      <div className="flex justify-end gap-1">
                        <IconButton
                          label="Edit"
                          onClick={() => {
                            setEditing(u);
                            setFormOpen(true);
                          }}
                        >
                          <Pencil className="h-4 w-4" />
                        </IconButton>
                        <IconButton label="Reset password" onClick={() => setPending({ kind: "reset", user: u })}>
                          <KeyRound className="h-4 w-4" />
                        </IconButton>
                        {!isSelf && (
                          <IconButton
                            label={u.is_active ? "Deactivate" : "Reactivate"}
                            danger={u.is_active}
                            onClick={() => setPending({ kind: "toggle", user: u })}
                          >
                            <Power className="h-4 w-4" />
                          </IconButton>
                        )}
                      </div>
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      ) : null}

      <UserFormDialog
        open={formOpen}
        editing={editing}
        programs={programs}
        onClose={() => setFormOpen(false)}
        onSaved={({ user, temporaryPassword }) => {
          setFormOpen(false);
          if (temporaryPassword) setTemp({ username: user.username, password: temporaryPassword, reason: "created" });
          load();
        }}
      />

      <ConfirmDialog
        open={pending !== null}
        title={
          pending?.kind === "reset"
            ? `Reset ${pending.user.username}'s password?`
            : pending?.user.is_active
              ? `Deactivate ${pending?.user.username}?`
              : `Reactivate ${pending?.user.username}?`
        }
        message={
          pending?.kind === "reset"
            ? "A new temporary password will be generated and shown once. Their current password stops working, they're signed out everywhere, any lockout is cleared, and they must choose a new password at next sign-in."
            : pending?.user.is_active
              ? "They'll be signed out immediately and won't be able to sign in. Their data is kept, and you can reactivate them later."
              : "They'll be able to sign in again with their existing password."
        }
        confirmLabel={pending?.kind === "reset" ? "Reset password" : pending?.user.is_active ? "Deactivate" : "Reactivate"}
        confirming={working}
        onConfirm={() => void runPending()}
        onCancel={() => setPending(null)}
      />

      {temp && (
        <TempPasswordDialog
          open
          username={temp.username}
          password={temp.password}
          reason={temp.reason}
          onClose={() => setTemp(null)}
        />
      )}
    </div>
  );
}

function IconButton({
  label,
  onClick,
  danger,
  children,
}: {
  label: string;
  onClick: () => void;
  danger?: boolean;
  children: React.ReactNode;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-label={label}
      title={label}
      className={
        "flex h-8 w-8 items-center justify-center rounded-lg text-muted-foreground transition-colors hover:bg-surface-hover " +
        (danger ? "hover:text-danger" : "hover:text-foreground")
      }
    >
      {children}
    </button>
  );
}
