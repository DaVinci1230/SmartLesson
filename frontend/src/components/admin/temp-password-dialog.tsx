"use client";

import { useState } from "react";
import { Check, Copy, KeyRound } from "lucide-react";
import { Modal } from "@/components/ui/modal";
import { Button } from "@/components/ui/button";

/**
 * Shows a server-generated temporary password exactly once. It isn't stored
 * anywhere in plaintext, so closing this means it's gone (reset again if lost).
 * Not dismissable by backdrop/Escape so it can't be lost by a stray click.
 */
export function TempPasswordDialog({
  open,
  username,
  password,
  reason,
  onClose,
}: {
  open: boolean;
  username: string;
  password: string;
  reason: "created" | "reset";
  onClose: () => void;
}) {
  const [copied, setCopied] = useState(false);

  async function copy() {
    try {
      await navigator.clipboard.writeText(password);
      setCopied(true);
      setTimeout(() => setCopied(false), 2000);
    } catch {
      // Clipboard can be blocked (insecure origin / permissions); the value is still selectable.
    }
  }

  return (
    <Modal
      open={open}
      title={reason === "created" ? "Account created" : "Password reset"}
      onClose={onClose}
      dismissable={false}
    >
      <div className="space-y-4">
        <p className="text-sm text-muted-foreground">
          Give <span className="font-medium text-foreground">{username}</span> this temporary password.
          They&apos;ll be asked to choose their own the first time they sign in.
        </p>
        <div className="flex items-center gap-2 rounded-lg border border-border bg-surface p-3">
          <KeyRound className="h-4 w-4 shrink-0 text-primary-strong" aria-hidden="true" />
          <code className="flex-1 select-all break-all font-mono text-base tracking-wide text-foreground">
            {password}
          </code>
          <Button type="button" variant="secondary" className="h-8 px-2.5 text-xs" onClick={() => void copy()}>
            {copied ? <Check className="h-3.5 w-3.5" /> : <Copy className="h-3.5 w-3.5" />}
            {copied ? "Copied" : "Copy"}
          </Button>
        </div>
        <p className="rounded-lg border border-danger/30 bg-danger/10 p-3 text-xs text-foreground/90">
          This is shown only once and can&apos;t be retrieved later. If it&apos;s lost, reset the password again.
        </p>
        <div className="flex justify-end">
          <Button type="button" variant="primary" onClick={onClose}>
            I&apos;ve saved it
          </Button>
        </div>
      </div>
    </Modal>
  );
}
