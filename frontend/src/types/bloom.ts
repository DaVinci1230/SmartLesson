// Mirrors api/schemas.py's BloomWeights — keep in sync with the backend.
// All six levels are required ints in [0, 100] that must sum to exactly 100.

export interface BloomWeights {
  remember: number;
  understand: number;
  apply: number;
  analyze: number;
  evaluate: number;
  create: number;
}
