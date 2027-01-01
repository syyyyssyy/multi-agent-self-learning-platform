// Match the current speech interval first, then the most recent timed evidence.
export function sourceAtTime(items, time) {
  if (!Number.isFinite(time)) return null;
  let speech = null;
  let preceding = null;
  let first = null;
  for (const item of items) {
    const { startSeconds: start, endSeconds: end, method } = item.location;
    if (!Number.isFinite(start)) continue;
    if (!first || start < first.location.startSeconds) first = item;
    if (start > time) continue;
    if (!preceding || start > preceding.location.startSeconds ||
        (start === preceding.location.startSeconds && method === "visual")) {
      preceding = item;
    }
    if (method === "asr" && time < end &&
        (!speech || start > speech.location.startSeconds)) {
      speech = item;
    }
  }
  return speech || preceding || first;
}
