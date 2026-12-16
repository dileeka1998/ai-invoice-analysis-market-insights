import type { ExtractionSnapshot } from '../api/jobs';

export const recoveryNotes: Record<NonNullable<ExtractionSnapshot['tableRecovery']>, string> = {
  recovered: 'Recovered numbered rows from the printed table. The row arithmetic matches. Check descriptions and values against the original.',
  conflict: 'Table values conflicted or were incomplete. The original ensemble rows were kept for review.',
  unchanged: 'The ensemble rows already had all four core fields. No table retry was needed.',
  unavailable: 'Table recovery could not confirm a single numbered table. Review the original ensemble rows.',
  'total-mismatch': 'Recovered rows balance individually, but their sum differs from the invoice total. Check tax, discounts and missing rows.',
};
