export interface WizardStepConfig {
  id: string;
  label: string;
  href: string;
}

/**
 * The six steps of the syllabus-to-exam workflow, in order.
 */
export const WIZARD_STEPS: WizardStepConfig[] = [
  { id: "course-syllabus", label: "Course/Syllabus", href: "/wizard/course-syllabus" },
  { id: "outcomes", label: "Outcomes", href: "/wizard/outcomes" },
  { id: "bloom-weights", label: "Bloom Weights", href: "/wizard/bloom-weights" },
  { id: "question-types", label: "Question Types", href: "/wizard/question-types" },
  { id: "tos", label: "TOS", href: "/wizard/tos" },
  { id: "questions", label: "Questions", href: "/wizard/questions" },
];
