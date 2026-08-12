import { WizardStepper } from "@/components/wizard/stepper";

/** Adds the wizard step indicator on top of the shared (app) shell (auth guard, topbar, sidebar). */
export default function WizardLayout({ children }: { children: React.ReactNode }) {
  return (
    <>
      <WizardStepper />
      {children}
    </>
  );
}
