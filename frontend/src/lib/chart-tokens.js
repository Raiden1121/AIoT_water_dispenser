/**
 * CSS custom-property color references aligned with frontend/DESIGN.md (@theme in src/index.css).
 * Passed to Recharts props so JSX contains zero hardcoded hex colors (Outtrue no-raw-values).
 */
export const CHART_COLORS = {
  carbon: 'var(--color-carbon)',
  paperWhite: 'var(--color-paper-white)',
  skyWash: 'var(--color-sky-wash)',
  softMist: 'var(--color-soft-mist)',
  electricBlue: 'var(--color-electric-blue)',
  mintPop: 'var(--color-mint-pop)',
  sunburst: 'var(--color-sunburst)',
  voltageViolet: 'var(--color-voltage-violet)',
  ember: 'var(--color-ember)',
  lavender: 'var(--color-lavender)',
}

export const TIME_SLOT_COLORS = {
  morning: CHART_COLORS.sunburst,
  afternoon: CHART_COLORS.mintPop,
  evening: CHART_COLORS.electricBlue,
  night: CHART_COLORS.voltageViolet,
}

export const TIME_SLOT_BADGE_TONES = {
  morning: 'sunburst',
  afternoon: 'mint',
  evening: 'blue',
  night: 'violet',
}
