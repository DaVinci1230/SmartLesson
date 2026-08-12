import { WIZARD_STEPS } from "@/lib/wizard/steps";

/**
 * Tracks how far into the wizard the user has gotten, so the stepper can
 * let them jump back to any completed step while keeping ahead-of-progress
 * steps (whose pages may not even exist yet) non-clickable. Index-based:
 * "unlocked index N" means steps [0..N] are reachable.
 */
const PROGRESS_KEY = "smartlesson_wizard_progress";

export function getWizardUnlockedIndex(): number {
  if (typeof window === "undefined") return 0;
  const raw = window.localStorage.getItem(PROGRESS_KEY);
  const parsed = raw ? parseInt(raw, 10) : 0;
  if (!Number.isFinite(parsed) || parsed < 0) return 0;
  return Math.min(parsed, WIZARD_STEPS.length - 1);
}

/** Unlocks up through `index`, never moving progress backwards. */
export function unlockWizardStep(index: number): void {
  if (typeof window === "undefined") return;
  const current = getWizardUnlockedIndex();
  if (index > current) {
    window.localStorage.setItem(PROGRESS_KEY, String(index));
  }
}
