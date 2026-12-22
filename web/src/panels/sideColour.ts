/** The text colour of a side. */
export function sideColour(side: string): string {
  return side === 'allies' ? 'text-allies' : side === 'axis' ? 'text-axis' : 'text-slate-300'
}
