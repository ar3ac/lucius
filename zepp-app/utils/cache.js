import { localStorage } from '@zos/storage'

const CACHE_KEY = 'lucius_commands_cache_v1'

export function loadCachedCommands() {
  try {
    const raw = localStorage.getItem(CACHE_KEY)
    if (!raw) return { serverName: 'Lucius', commands: [] }
    const parsed = typeof raw === 'string' ? JSON.parse(raw) : raw
    return {
      serverName: (parsed && parsed.serverName) || 'Lucius',
      commands: Array.isArray(parsed && parsed.commands) ? parsed.commands : [],
    }
  } catch (e) {
    return { serverName: 'Lucius', commands: [] }
  }
}

export function saveCachedCommands(serverName, commands) {
  try {
    localStorage.setItem(
      CACHE_KEY,
      JSON.stringify({
        serverName: serverName || 'Lucius',
        commands: Array.isArray(commands) ? commands : [],
      }),
    )
  } catch (e) {
    // Ignore storage errors
  }
}
