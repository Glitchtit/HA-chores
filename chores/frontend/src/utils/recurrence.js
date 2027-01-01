export const RECURRENCE_OPTIONS = [
  { value: '', label: 'One-time' },
  { value: 'daily', label: 'Daily' },
  { value: 'weekly:mon', label: 'Weekly (Mon)' },
  { value: 'weekly:mon,wed,fri', label: '3x/week (M/W/F)' },
  { value: 'weekly:tue,thu,sat', label: '3x/week (T/T/S)' },
  { value: 'weekly:sat', label: 'Weekly (Sat)' },
  { value: 'weekly:sun', label: 'Weekly (Sun)' },
  { value: 'biweekly:even', label: 'Every other Friday (B)' },
  { value: 'biweekly:odd', label: 'Every other Friday (A)' },
  { value: 'monthly:1', label: 'Monthly (1st)' },
  { value: 'every:61', label: 'Every 2 months' },
];

export function recurrenceOptions(current) {
  if (!current || RECURRENCE_OPTIONS.some(o => o.value === current)) return RECURRENCE_OPTIONS;
  return [...RECURRENCE_OPTIONS, { value: current, label: `Custom: ${current}` }];
}