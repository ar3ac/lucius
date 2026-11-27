import * as hmUI from '@zos/ui'
import { getText } from '@zos/i18n'
import { back } from '@zos/router'
import { Vibrator } from '@zos/sensor'
import { BasePage } from '@zeppos/zml/base-page'
import { getLayout } from '../utils/layout'

const COLORS = {
  BG: 0x0b0f17,
  CARD: 0x141b29,
  ACCENT: 0xf59e0b,
  BTN_RUN: 0x00a884,
  BTN_RUN_PRESS: 0x008064,
  BTN_BACK: 0x263147,
  BTN_BACK_PRESS: 0x1b2333,
  TEXT_PRIMARY: 0xffffff,
  TEXT_SECONDARY: 0x94a3b8,
  TEXT_OK: 0x34d399,
  TEXT_ERR: 0xf87171,
}

Page(
  BasePage({
    state: {
      commandName: '',
      isRunning: false,
      layout: null,
      vibrator: null,
      widgets: {},
    },

    onInit(params) {
      this.state.layout = getLayout()
      try {
        const parsed = typeof params === 'string' ? JSON.parse(params) : params
        this.state.commandName = (parsed && parsed.name) || ''
      } catch (e) {
        this.state.commandName = typeof params === 'string' ? params : ''
      }
      this.state.vibrator = new Vibrator()
    },

    build() {
      const L = this.state.layout
      const ui = L.result

      // Full-screen background
      hmUI.createWidget(hmUI.widget.FILL_RECT, {
        x: 0,
        y: 0,
        w: L.width,
        h: L.height,
        color: COLORS.BG,
      })

      // Command title
      hmUI.createWidget(hmUI.widget.TEXT, {
        x: ui.titleX,
        y: ui.titleY,
        w: ui.titleW,
        h: ui.titleH,
        text: `⚡ ${this.state.commandName}`,
        text_size: 26,
        color: COLORS.ACCENT,
        align_h: hmUI.align.CENTER_H,
        align_v: hmUI.align.CENTER_V,
        text_style: hmUI.text_style.ELLIPSIS,
      })

      // Status line
      this.state.widgets.statusText = hmUI.createWidget(hmUI.widget.TEXT, {
        x: ui.statusX,
        y: ui.statusY,
        w: ui.statusW,
        h: ui.statusH,
        text: getText('running'),
        text_size: 22,
        color: COLORS.ACCENT,
        align_h: hmUI.align.CENTER_H,
        align_v: hmUI.align.CENTER_V,
      })

      // Output card
      hmUI.createWidget(hmUI.widget.FILL_RECT, {
        x: ui.cardX,
        y: ui.cardY,
        w: ui.cardW,
        h: ui.cardH,
        radius: 20,
        color: COLORS.CARD,
      })

      this.state.widgets.outputText = hmUI.createWidget(hmUI.widget.TEXT, {
        x: ui.cardX + 12,
        y: ui.cardY + 12,
        w: ui.cardW - 24,
        h: ui.cardH - 24,
        text: getText('waitingOutput'),
        text_size: 19,
        color: COLORS.TEXT_PRIMARY,
        align_h: hmUI.align.LEFT,
        align_v: hmUI.align.TOP,
        text_style: hmUI.text_style.WRAP,
      })

      // Bottom buttons: Back + Run Again
      const btnRadius = Math.floor(ui.btnH / 2)
      hmUI.createWidget(hmUI.widget.BUTTON, {
        x: ui.leftBtnX,
        y: ui.btnY,
        w: ui.btnW,
        h: ui.btnH,
        radius: btnRadius,
        normal_color: COLORS.BTN_BACK,
        press_color: COLORS.BTN_BACK_PRESS,
        color: COLORS.TEXT_PRIMARY,
        text_size: 21,
        text: getText('back'),
        click_func: () => {
          back()
        },
      })

      this.state.widgets.rerunBtn = hmUI.createWidget(hmUI.widget.BUTTON, {
        x: ui.rightBtnX,
        y: ui.btnY,
        w: ui.btnW,
        h: ui.btnH,
        radius: btnRadius,
        normal_color: COLORS.BTN_RUN,
        press_color: COLORS.BTN_RUN_PRESS,
        color: COLORS.TEXT_PRIMARY,
        text_size: 21,
        text: getText('runAgain'),
        click_func: () => {
          this.executeCommand()
        },
      })

      this.executeCommand()
    },

    pulseVibrate() {
      try {
        if (this.state.vibrator) {
          this.state.vibrator.stop()
          this.state.vibrator.start()
        }
      } catch (e) {
        // Ignore vibrator errors on unsupported devices
      }
    },

    executeCommand() {
      if (this.state.isRunning || !this.state.commandName) return
      this.state.isRunning = true

      this.state.widgets.statusText.setProperty(hmUI.prop.MORE, {
        text: getText('running'),
        color: COLORS.ACCENT,
      })
      this.state.widgets.outputText.setProperty(hmUI.prop.TEXT, getText('waitingOutput'))

      this.request(
        {
          method: 'RUN_COMMAND',
          params: { name: this.state.commandName },
        },
        { timeout: 65000 },
      )
        .then((res) => {
          this.pulseVibrate()
          const ok = Boolean(res && res.ok)
          const exitCode = res && res.exitCode !== undefined ? res.exitCode : -1
          const rawOutput =
            (res && (res.output || res.error)) ||
            (ok ? getText('noOutput') : getText('runFailed'))

          const statusLabel = ok
            ? `✓ ${getText('done')} (exit ${exitCode})`
            : `✕ ${getText('failed')} (${exitCode >= 0 ? `exit ${exitCode}` : res && res.status ? `HTTP ${res.status}` : 'ERR'})`

          this.state.widgets.statusText.setProperty(hmUI.prop.MORE, {
            text: statusLabel,
            color: ok ? COLORS.TEXT_OK : COLORS.TEXT_ERR,
          })

          const trimmed = `${rawOutput}`.trim()
          const displayOut = trimmed.length > 360 ? `…${trimmed.slice(-360)}` : trimmed
          this.state.widgets.outputText.setProperty(
            hmUI.prop.TEXT,
            displayOut || getText('noOutput'),
          )
        })
        .catch((err) => {
          this.pulseVibrate()
          const reason =
            (err && (err.message || err.reason)) ||
            (typeof err === 'string' ? err : getText('phoneOffline'))
          this.state.widgets.statusText.setProperty(hmUI.prop.MORE, {
            text: `✕ ${getText('failed')}`,
            color: COLORS.TEXT_ERR,
          })
          this.state.widgets.outputText.setProperty(hmUI.prop.TEXT, `${reason}`)
        })
        .finally(() => {
          this.state.isRunning = false
        })
    },

    onDestroy() {
      try {
        if (this.state.vibrator) {
          this.state.vibrator.stop()
        }
      } catch (e) {
        // Ignore cleanup errors
      }
    },
  }),
)
