// Per-device state for live attempts. The device token proves this browser
// holds write access to an attempt; it survives a reload but is removed on
// submit and on sign-out.

const key = (id: string) => `ev:device:${id}`;

export function rememberDevice(attemptId: string, token: string): void {
  try {
    localStorage.setItem(key(attemptId), token);
  } catch {
    /* private mode: the token still lives in memory for this tab */
  }
}

export function deviceToken(attemptId: string): string | null {
  try {
    return localStorage.getItem(key(attemptId));
  } catch {
    return null;
  }
}

export function forgetDevice(attemptId: string): void {
  try {
    localStorage.removeItem(key(attemptId));
  } catch {
    /* ignore */
  }
}
