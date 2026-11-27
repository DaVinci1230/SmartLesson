export interface WizardStepConfig {
  id: string;
  label: string;
  href: string;
}

/**
 * The six steps of the syllabus-to-exam workflow, in order, scoped to one
 * assessment. There's no "locked" concept anymore -- each step's own page
 * already shows a clear hint when an earlier step isn't done yet (e.g. the
 * TOS step prompts for question types first), so every step stays clickable.
 */
export function wizardSteps(assessmentId: string): WizardStepConfig[] {
  const base = `/wizard/${assessmentId}`;
  return [
    { id: "course-syllabus", label: "Course/Syllabus", href: `${base}/course-syllabus` },
    { id: "outcomes", label: "Outcomes", href: `${base}/outcomes` },
    { id: "bloom-weights", label: "Bloom Weights", href: `${base}/bloom-weights` },
    { id: "question-types", label: "Question Types", href: `${base}/question-types` },
    { id: "tos", label: "TOS", href: `${base}/tos` },
    { id: "questions", label: "Questions", href: `${base}/questions` },
  ];
}
