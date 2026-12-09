const STORAGE_KEY = 'ari.autoGenerateReplies'

export function getAutoGenerateRepliesPreference(): boolean {
  try {
    return window.localStorage.getItem(STORAGE_KEY) === 'true'
  } catch {
    return false
  }
}

export function setAutoGenerateRepliesPreference(enabled: boolean): void {
  try {
    window.localStorage.setItem(STORAGE_KEY, enabled ? 'true' : 'false')
  } catch {
    // Ignore storage errors (e.g. private browsing / disabled storage).
  }
}

