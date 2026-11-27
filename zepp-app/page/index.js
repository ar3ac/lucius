import * as hmUI from '@zos/ui'
import { getText } from '@zos/i18n'
import { push } from '@zos/router'
import { createModal, MODAL_CONFIRM } from '@zos/interaction'
import { BasePage } from '@zeppos/zml/base-page'
import { loadCachedCommands, saveCachedCommands } from '../utils/cache'
import { getLayout } from '../utils/layout'

const COLORS = {
  BG: 0x0b0f17,
  HEADER_ACCENT: 0xf59e0b,
  CARD_NORMAL: 0x182133,
  CARD_CONFIRM: 0x2b1d14,
  BTN_REFRESH: 0x1f293d,
  BTN_REFRESH_PRESS: 0x2d3c59,
  TEXT_PRIMARY: 0xffffff,
  TEXT_CONFIRM: 0xfcd34d,
  TEXT_SECONDARY: 0x94a3b8,
  TEXT_OK: 0x34d399,
  TEXT_ERR: 0xf87171,
}

Page(
  BasePage({
    state: {
      serverName: 'Lucius',
      commands: [],
      isLoading: false,
      layout: null,
      widgets: {},
    },

    onInit() {
      this.state.layout = getLayout()
      const cached = loadCachedCommands()
      this.state.serverName = cached.serverName
      this.state.commands = cached.commands
    },

    build() {
      const L = this.state.layout
      const ui = L.index

      // Full-screen AMOLED background
      hmUI.createWidget(hmUI.widget.FILL_RECT, {
        x: 0,
        y: 0,
        w: L.width,
        h: L.height,
        color: COLORS.BG,
      })

      // Server name title
      this.state.widgets.titleText = hmUI.createWidget(hmUI.widget.TEXT, {
        x: ui.titleX,
        y: ui.titleY,
        w: ui.titleW,
        h: ui.titleH,
        text: `⚡ ${this.state.serverName}`,
        text_size: 28,
        color: COLORS.HEADER_ACCENT,
        align_h: ui.titleCentered ? hmUI.align.CENTER_H : hmUI.align.LEFT,
        align_v: hmUI.align.CENTER_V,
        text_style: hmUI.text_style.ELLIPSIS,
      })

      // Refresh button
      this.state.widgets.refreshBtn = hmUI.createWidget(hmUI.widget.BUTTON, {
        x: ui.refreshX,
        y: ui.refreshY,
        w: ui.refreshW,
        h: ui.refreshH,
        radius: Math.floor(ui.refreshH / 2),
        normal_color: COLORS.BTN_REFRESH,
        press_color: COLORS.BTN_REFRESH_PRESS,
        color: COLORS.TEXT_PRIMARY,
        text_size: 24,
        text: '↻',
        click_func: () => {
          this.fetchCommands()
        },
      })

      // Status / subtitle line
      this.state.widgets.statusText = hmUI.createWidget(hmUI.widget.TEXT, {
        x: ui.statusX,
        y: ui.statusY,
        w: ui.statusW,
        h: ui.statusH,
        text: getText('loading'),
        text_size: 19,
        color: COLORS.TEXT_SECONDARY,
        align_h: hmUI.align.LEFT,
        align_v: hmUI.align.CENTER_V,
        text_style: hmUI.text_style.ELLIPSIS,
      })

      // Empty state message (hidden when commands exist)
      this.state.widgets.emptyText = hmUI.createWidget(hmUI.widget.TEXT, {
        x: ui.emptyX,
        y: ui.emptyY,
        w: ui.emptyW,
        h: ui.emptyH,
        text: '',
        text_size: 22,
        color: COLORS.TEXT_SECONDARY,
        align_h: hmUI.align.CENTER_H,
        align_v: hmUI.align.CENTER_V,
        text_style: hmUI.text_style.WRAP,
      })

      if (this.state.commands.length > 0) {
        this.renderList(this.state.commands)
      }

      this.fetchCommands()
    },

    buildListPayload(commands) {
      const dataArray = []
      const dataTypeConfig = []

      for (let i = 0; i < commands.length; i++) {
        const item = commands[i]
        const isConfirm = Boolean(item.confirm)
        dataArray.push({
          icon: isConfirm ? '⚠' : '⚡',
          label: item.name,
          chevron: '›',
        })
        dataTypeConfig.push({
          start: i,
          end: i,
          type_id: isConfirm ? 2 : 1,
        })
      }

      return { dataArray, dataTypeConfig }
    },

    renderList(commands) {
      if (!commands || commands.length === 0) {
        if (this.state.widgets.scrollList) {
          hmUI.deleteWidget(this.state.widgets.scrollList)
          this.state.widgets.scrollList = null
        }
        return
      }

      this.state.widgets.emptyText.setProperty(hmUI.prop.TEXT, '')
      const { dataArray, dataTypeConfig } = this.buildListPayload(commands)

      if (this.state.widgets.scrollList) {
        this.state.widgets.scrollList.setProperty(hmUI.prop.UPDATE_DATA, {
          data_array: dataArray,
          data_count: dataArray.length,
          data_type_config: dataTypeConfig,
          data_type_config_count: dataTypeConfig.length,
          on_page: 1,
        })
        return
      }

      const ui = this.state.layout.index
      const labelW = Math.max(120, ui.listW - 98)
      const chevronX = ui.listW - 38

      this.state.widgets.scrollList = hmUI.createWidget(hmUI.widget.SCROLL_LIST, {
        x: ui.listX,
        y: ui.listY,
        w: ui.listW,
        h: ui.listH,
        item_space: 12,
        item_config: [
          {
            type_id: 1,
            item_height: 76,
            item_bg_color: COLORS.CARD_NORMAL,
            item_bg_radius: 20,
            text_view: [
              {
                x: 16,
                y: 0,
                w: 34,
                h: 76,
                key: 'icon',
                color: COLORS.HEADER_ACCENT,
                text_size: 24,
                align_h: hmUI.align.CENTER_H,
                align_v: hmUI.align.CENTER_V,
              },
              {
                x: 56,
                y: 0,
                w: labelW,
                h: 76,
                key: 'label',
                color: COLORS.TEXT_PRIMARY,
                text_size: 25,
                align_h: hmUI.align.LEFT,
                align_v: hmUI.align.CENTER_V,
                text_style: hmUI.text_style.ELLIPSIS,
              },
              {
                x: chevronX,
                y: 0,
                w: 28,
                h: 76,
                key: 'chevron',
                color: COLORS.TEXT_SECONDARY,
                text_size: 28,
                align_h: hmUI.align.CENTER_H,
                align_v: hmUI.align.CENTER_V,
              },
            ],
            text_view_count: 3,
          },
          {
            type_id: 2,
            item_height: 76,
            item_bg_color: COLORS.CARD_CONFIRM,
            item_bg_radius: 20,
            text_view: [
              {
                x: 16,
                y: 0,
                w: 34,
                h: 76,
                key: 'icon',
                color: COLORS.TEXT_CONFIRM,
                text_size: 24,
                align_h: hmUI.align.CENTER_H,
                align_v: hmUI.align.CENTER_V,
              },
              {
                x: 56,
                y: 0,
                w: labelW,
                h: 76,
                key: 'label',
                color: COLORS.TEXT_CONFIRM,
                text_size: 25,
                align_h: hmUI.align.LEFT,
                align_v: hmUI.align.CENTER_V,
                text_style: hmUI.text_style.ELLIPSIS,
              },
              {
                x: chevronX,
                y: 0,
                w: 28,
                h: 76,
                key: 'chevron',
                color: COLORS.TEXT_CONFIRM,
                text_size: 28,
                align_h: hmUI.align.CENTER_H,
                align_v: hmUI.align.CENTER_V,
              },
            ],
            text_view_count: 3,
          },
        ],
        item_config_count: 2,
        data_array: dataArray,
        data_count: dataArray.length,
        data_type_config: dataTypeConfig,
        data_type_config_count: dataTypeConfig.length,
        item_click_func: (_list, index) => {
          const selected = this.state.commands[index]
          if (selected) {
            this.handleCommandTap(selected)
          }
        },
      })
    },

    handleCommandTap(cmd) {
      if (cmd.confirm) {
        createModal({
          content: `${getText('confirmPrefix')}\n${cmd.name}?`,
          autoHide: true,
          onClick: (keyObj) => {
            if (keyObj && keyObj.type === MODAL_CONFIRM) {
              this.openResultPage(cmd.name)
            }
          },
        })
        return
      }
      this.openResultPage(cmd.name)
    },

    openResultPage(commandName) {
      push({
        url: 'page/result',
        params: JSON.stringify({ name: commandName }),
      })
    },

    setStatus(text, color) {
      this.state.widgets.statusText.setProperty(hmUI.prop.MORE, {
        text,
        color: color || COLORS.TEXT_SECONDARY,
      })
    },

    fetchCommands() {
      if (this.state.isLoading) return
      this.state.isLoading = true
      this.setStatus(getText('loading'), COLORS.HEADER_ACCENT)

      this.request({ method: 'GET_COMMANDS', params: {} }, { timeout: 14000 })
        .then((res) => {
          if (!res) {
            this.setStatus(getText('fetchError'), COLORS.TEXT_ERR)
            return
          }

          if (!res.configured) {
            this.setStatus(getText('configureInZepp'), COLORS.HEADER_ACCENT)
            if (this.state.commands.length === 0) {
              this.state.widgets.emptyText.setProperty(
                hmUI.prop.TEXT,
                getText('configureHint'),
              )
            }
            return
          }

          if (!res.ok) {
            const msg = res.error || getText('fetchError')
            this.setStatus(`✕ ${msg}`, COLORS.TEXT_ERR)
            if (this.state.commands.length === 0) {
              this.state.widgets.emptyText.setProperty(hmUI.prop.TEXT, msg)
            }
            return
          }

          const serverName = res.serverName || 'Lucius'
          const commands = Array.isArray(res.commands) ? res.commands : []

          this.state.serverName = serverName
          this.state.commands = commands
          saveCachedCommands(serverName, commands)

          this.state.widgets.titleText.setProperty(hmUI.prop.TEXT, `⚡ ${serverName}`)

          if (commands.length === 0) {
            this.renderList([])
            this.setStatus(getText('noCommands'), COLORS.TEXT_SECONDARY)
            this.state.widgets.emptyText.setProperty(hmUI.prop.TEXT, getText('noCommands'))
          } else {
            this.renderList(commands)
            this.setStatus(`${commands.length} ${getText('commandsCount')}`, COLORS.TEXT_OK)
          }
        })
        .catch((err) => {
          const reason =
            (err && (err.message || err.reason)) ||
            (typeof err === 'string' ? err : getText('phoneOffline'))
          const suffix = this.state.commands.length > 0 ? ` (${getText('cached')})` : ''
          this.setStatus(`✕ ${reason}${suffix}`.slice(0, 34), COLORS.TEXT_ERR)
          if (this.state.commands.length === 0) {
            this.state.widgets.emptyText.setProperty(hmUI.prop.TEXT, `${reason}`)
          }
        })
        .finally(() => {
          this.state.isLoading = false
        })
    },
  }),
)
