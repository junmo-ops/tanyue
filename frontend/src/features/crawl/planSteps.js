// Legacy single-board plans use fid. An omitted selection follows all configured boards.
export function editableStep(step) {
  if (step.kind !== 'sync' || !step.fid) return { ...step }
  const { fid, ...rest } = step
  return { ...rest, fids: [String(fid)] }
}

export function invalidBoards(ids, forums) {
  return ids != null && (!ids.length || ids.some(id => !forums.some(f => f.value === id)))
}
