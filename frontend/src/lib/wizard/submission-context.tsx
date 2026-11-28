"use client";

import { createContext, useCallback, useContext, useEffect, useState } from "react";
import { getSubmission } from "@/lib/api/submission";
import { isLocked } from "@/lib/review";
import type { SubmissionDetail } from "@/types/submission";

interface WizardSubmissionValue {
  detail: SubmissionDetail | null;
  /** True while in review / approved / printed — every step renders read-only. */
  locked: boolean;
  refresh: () => Promise<void>;
  setDetail: (d: SubmissionDetail) => void;
}

const Ctx = createContext<WizardSubmissionValue | null>(null);

export function WizardSubmissionProvider({ assessmentId, children }: { assessmentId: string; children: React.ReactNode }) {
  const [detail, setDetail] = useState<SubmissionDetail | null>(null);

  const refresh = useCallback(async () => {
    try {
      setDetail(await getSubmission(assessmentId));
    } catch {
      // A failed status fetch must not block the wizard; the backend still
      // enforces the edit lock (409) on every write.
    }
  }, [assessmentId]);

  useEffect(() => {
    void refresh();
  }, [refresh]);

  const locked = isLocked(detail?.submission?.status);
  return <Ctx.Provider value={{ detail, locked, refresh, setDetail }}>{children}</Ctx.Provider>;
}

export function useWizardSubmission(): WizardSubmissionValue {
  const v = useContext(Ctx);
  if (!v) throw new Error("useWizardSubmission must be used inside <WizardSubmissionProvider>");
  return v;
}
