/** Age in whole years on `today` (local calendar date). Mirrors the server rule; the server decides. */
export function ageOn(dob: string, today = new Date()): number | null {
  const m = /^(\d{4})-(\d{2})-(\d{2})$/.exec(dob);
  if (!m) return null;
  const [y, mo, d] = [Number(m[1]), Number(m[2]), Number(m[3])];
  let age = today.getFullYear() - y;
  if (today.getMonth() + 1 < mo || (today.getMonth() + 1 === mo && today.getDate() < d)) age -= 1;
  return age;
}

export function isAdult(dob: string, today = new Date()): boolean {
  const a = ageOn(dob, today);
  return a !== null && a >= 18;
}
