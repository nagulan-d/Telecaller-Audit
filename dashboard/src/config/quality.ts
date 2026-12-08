export interface CriterionDef { id: string; label: string; weight: number }
// Defaults only. Weights are editable in Settings (stored in this browser) and must sum to 100.
export const DEFAULT_CRITERIA: CriterionDef[] = [
  { id: 'opening', label: 'Opening & Compliance', weight: 20 },
  { id: 'product', label: 'Product Accuracy', weight: 25 },
  { id: 'objection', label: 'Objection Handling', weight: 20 },
  { id: 'tone', label: 'Communication & Tone', weight: 20 },
  { id: 'closing', label: 'Closing', weight: 15 },
]
