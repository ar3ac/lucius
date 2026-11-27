import { BaseApp } from '@zeppos/zml/base-app'

App(
  BaseApp({
    globalData: {},
    onCreate(options) {
      this.log('Lucius Watch app created:', options)
    },
    onDestroy(options) {
      this.log('Lucius Watch app destroyed:', options)
    },
  }),
)
