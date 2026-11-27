import { BaseSideService } from '@zeppos/zml/base-side'

const KEYS = {
  SERVER_URL: 'luciusServerUrl',
  API_TOKEN: 'luciusApiToken',
  LAST_TEST_LOG: 'luciusLastTestLog',
  LAST_ACTIVITY_LOG: 'luciusLastActivityLog',
  TRIGGER_TEST: 'luciusTriggerTest',
}

function cleanString(raw) {
  if (raw === null || raw === undefined) return ''
  let str = `${raw}`.trim()
  if (str.length >= 2 && str.startsWith('"') && str.endsWith('"')) {
    try {
      const parsed = JSON.parse(str)
      if (typeof parsed === 'string') {
        str = parsed.trim()
      }
    } catch (e) {
      // Keep original string
    }
  }
  return str
}

function normalizeBaseUrl(rawUrl) {
  let str = cleanString(rawUrl)
  if (!str) return ''
  // Default to http:// for LAN IP / hostname if scheme was omitted
  if (!/^https?:\/\//i.test(str)) {
    str = `http://${str}`
  }
  return str.replace(/\/+$/, '')
}

function parseBody(body) {
  if (body === null || body === undefined) return null
  if (typeof body === 'object') return body
  if (typeof body === 'string') {
    try {
      return JSON.parse(body)
    } catch (e) {
      return body
    }
  }
  return body
}

function formatClock() {
  const d = new Date()
  const p = (n) => (n < 10 ? `0${n}` : `${n}`)
  return `${d.getFullYear()}-${p(d.getMonth() + 1)}-${p(d.getDate())} ${p(d.getHours())}:${p(d.getMinutes())}:${p(d.getSeconds())}`
}

AppSideService(
  BaseSideService({
    onInit() {
      this.log('Lucius AppSideService initialized')
    },

    onRun() {
      this.log('Lucius AppSideService onRun')
    },

    onDestroy() {
      this.log('Lucius AppSideService destroyed')
    },

    readConfig() {
      const serverUrl = normalizeBaseUrl(this.settings.getItem(KEYS.SERVER_URL))
      const apiToken = cleanString(this.settings.getItem(KEYS.API_TOKEN))
      return {
        serverUrl,
        apiToken,
        configured: Boolean(serverUrl && apiToken),
      }
    },

    buildHeaders(cfg) {
      return {
        Authorization: `Bearer ${cfg.apiToken}`,
        'X-Lucius-Token': cfg.apiToken,
        Accept: 'application/json',
      }
    },

    async handleGetCommands(res) {
      const cfg = this.readConfig()
      if (!cfg.configured) {
        res(null, {
          ok: false,
          configured: false,
          error: 'Configure URL & PIN in Zepp',
        })
        return
      }

      const endpoint = `${cfg.serverUrl}/api/commands`
      try {
        const response = await this.fetch({
          url: endpoint,
          method: 'GET',
          headers: this.buildHeaders(cfg),
          timeout: 10000,
        })

        const status = Number(response && response.status) || 0
        const data = parseBody(response && response.body)

        if (status === 200 && data && typeof data === 'object') {
          const commands = Array.isArray(data.commands) ? data.commands : []
          const serverName = data.server_name || 'Lucius'
          this.settings.setItem(
            KEYS.LAST_ACTIVITY_LOG,
            `[${formatClock()}] ✓ Loaded ${commands.length} command(s) from ${serverName}`,
          )
          res(null, {
            ok: true,
            configured: true,
            status,
            serverName,
            commands,
          })
          return
        }

        const detail =
          (data && typeof data === 'object' && data.detail) ||
          (status === 401 ? 'Unauthorized (check PIN)' : `HTTP ${status || 'ERR'}`)
        this.settings.setItem(
          KEYS.LAST_ACTIVITY_LOG,
          `[${formatClock()}] ✕ GET ${endpoint} -> ${detail}`,
        )
        res(null, {
          ok: false,
          configured: true,
          status,
          error: detail,
        })
      } catch (err) {
        const msg = (err && err.message) || 'Network error'
        this.settings.setItem(
          KEYS.LAST_ACTIVITY_LOG,
          `[${formatClock()}] ✕ GET ${endpoint} -> ${msg}`,
        )
        res(null, {
          ok: false,
          configured: true,
          status: 0,
          error: msg,
        })
      }
    },

    async handleRunCommand(params, res) {
      const cfg = this.readConfig()
      const name = cleanString(params && params.name)
      if (!cfg.configured || !name) {
        res(null, {
          ok: false,
          exitCode: -1,
          error: !cfg.configured ? 'Configure URL & PIN in Zepp' : 'Missing command name',
        })
        return
      }

      const endpoint = `${cfg.serverUrl}/api/run/${encodeURIComponent(name)}`
      try {
        const response = await this.fetch({
          url: endpoint,
          method: 'POST',
          headers: this.buildHeaders(cfg),
          timeout: 62000,
        })

        const status = Number(response && response.status) || 0
        const data = parseBody(response && response.body)

        if (data && typeof data === 'object' && typeof data.ok === 'boolean') {
          const ok = data.ok
          const exitCode = data.exit_code !== undefined ? data.exit_code : ok ? 0 : 1
          const output = data.output || data.detail || ''
          this.settings.setItem(
            KEYS.LAST_ACTIVITY_LOG,
            `[${formatClock()}] ${ok ? '✓' : '✕'} Run "${name}" (exit ${exitCode})`,
          )
          res(null, {
            ok,
            status,
            command: name,
            exitCode,
            output,
          })
          return
        }

        const detail =
          (data && typeof data === 'object' && data.detail) ||
          (status === 401 ? 'Unauthorized (check PIN)' : `HTTP ${status || 'ERR'}`)
        this.settings.setItem(
          KEYS.LAST_ACTIVITY_LOG,
          `[${formatClock()}] ✕ Run "${name}" -> ${detail}`,
        )
        res(null, {
          ok: false,
          status,
          command: name,
          exitCode: -1,
          error: detail,
        })
      } catch (err) {
        const msg = (err && err.message) || 'Network error'
        this.settings.setItem(
          KEYS.LAST_ACTIVITY_LOG,
          `[${formatClock()}] ✕ Run "${name}" -> ${msg}`,
        )
        res(null, {
          ok: false,
          status: 0,
          command: name,
          exitCode: -1,
          error: msg,
        })
      }
    },

    async handleTestConnection() {
      const cfg = this.readConfig()
      if (!cfg.configured) {
        this.settings.setItem(
          KEYS.LAST_TEST_LOG,
          `[${formatClock()}] ✕ Missing Server URL or PIN / Token`,
        )
        return
      }

      const endpoint = `${cfg.serverUrl}/api/commands`
      this.settings.setItem(KEYS.LAST_TEST_LOG, `[${formatClock()}] Testing ${endpoint}...`)

      try {
        const response = await this.fetch({
          url: endpoint,
          method: 'GET',
          headers: this.buildHeaders(cfg),
          timeout: 10000,
        })

        const status = Number(response && response.status) || 0
        const data = parseBody(response && response.body)

        if (status === 200 && data && typeof data === 'object') {
          const count = Array.isArray(data.commands) ? data.commands.length : 0
          const serverName = data.server_name || 'Lucius'
          this.settings.setItem(
            KEYS.LAST_TEST_LOG,
            `[${formatClock()}] ✓ Connected to ${serverName} (${count} commands)`,
          )
        } else if (status === 401) {
          this.settings.setItem(
            KEYS.LAST_TEST_LOG,
            `[${formatClock()}] ✕ Unauthorized (HTTP 401 — check PIN / Token)`,
          )
        } else if (status === 429) {
          this.settings.setItem(
            KEYS.LAST_TEST_LOG,
            `[${formatClock()}] ✕ Locked out (HTTP 429 — wait 60s)`,
          )
        } else {
          const detail = (data && typeof data === 'object' && data.detail) || `HTTP ${status || 'ERR'}`
          this.settings.setItem(
            KEYS.LAST_TEST_LOG,
            `[${formatClock()}] ✕ Failed: ${detail}`,
          )
        }
      } catch (err) {
        const msg = (err && err.message) || 'Network error'
        this.settings.setItem(
          KEYS.LAST_TEST_LOG,
          `[${formatClock()}] ✕ Network error: ${msg}`,
        )
      }
    },

    onRequest(req, res) {
      if (!req || !req.method) {
        res({ message: 'Invalid request' })
        return
      }
      switch (req.method) {
        case 'GET_COMMANDS':
          this.handleGetCommands(res)
          break
        case 'RUN_COMMAND':
          this.handleRunCommand(req.params, res)
          break
        default:
          res({ message: `Unknown method: ${req.method}` })
          break
      }
    },

    onSettingsChange({ key }) {
      if (key === KEYS.TRIGGER_TEST) {
        this.handleTestConnection()
      }
    },
  }),
)
