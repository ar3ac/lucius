import { getDeviceInfo, SCREEN_SHAPE_ROUND } from '@zos/device'

/**
 * Computes responsive coordinates for both Square (e.g. Amazfit Bip 6 390x450)
 * and Round (e.g. Amazfit Balance / T-Rex 3 / Active 2 480x480) Zepp OS 4.x watches.
 */
export function getLayout() {
  const { width = 390, height = 450, screenShape } = getDeviceInfo()
  const isRound = screenShape === SCREEN_SHAPE_ROUND

  if (isRound) {
    const listPadX = Math.round(width * 0.09)
    const listW = width - listPadX * 2
    const headerPadX = Math.round(width * 0.16)
    const headerW = width - headerPadX * 2
    const btnPadX = Math.round(width * 0.14)
    const btnRowW = width - btnPadX * 2
    const btnGap = 14
    const halfBtnW = Math.floor((btnRowW - btnGap) / 2)

    return {
      width,
      height,
      isRound: true,
      index: {
        titleX: headerPadX,
        titleY: 24,
        titleW: headerW,
        titleH: 40,
        titleCentered: true,
        statusX: listPadX + 6,
        statusY: 70,
        statusW: listW - 76,
        statusH: 34,
        refreshX: width - listPadX - 62,
        refreshY: 66,
        refreshW: 62,
        refreshH: 40,
        listX: listPadX,
        listY: 114,
        listW,
        listH: height - 178,
        emptyX: listPadX + 12,
        emptyY: 165,
        emptyW: listW - 24,
        emptyH: 150,
      },
      result: {
        titleX: headerPadX,
        titleY: 26,
        titleW: headerW,
        titleH: 38,
        statusX: listPadX,
        statusY: 68,
        statusW: listW,
        statusH: 32,
        cardX: listPadX,
        cardY: 108,
        cardW: listW,
        cardH: height - 216,
        btnY: height - 94,
        btnH: 54,
        leftBtnX: btnPadX,
        rightBtnX: btnPadX + halfBtnW + btnGap,
        btnW: halfBtnW,
      },
    }
  }

  // Square screen layout (e.g. Amazfit Bip 6 390x450)
  const padX = 20
  const contentW = width - padX * 2
  const btnGap = 18
  const halfBtnW = Math.floor((contentW - btnGap) / 2)

  return {
    width,
    height,
    isRound: false,
    index: {
      titleX: padX,
      titleY: 16,
      titleW: contentW - 76,
      titleH: 44,
      titleCentered: false,
      statusX: padX,
      statusY: 66,
      statusW: contentW,
      statusH: 28,
      refreshX: width - padX - 66,
      refreshY: 16,
      refreshW: 66,
      refreshH: 44,
      listX: padX,
      listY: 102,
      listW: contentW,
      listH: height - 114,
      emptyX: padX + 8,
      emptyY: 160,
      emptyW: contentW - 16,
      emptyH: 160,
    },
    result: {
      titleX: padX,
      titleY: 16,
      titleW: contentW,
      titleH: 40,
      statusX: padX,
      statusY: 62,
      statusW: contentW,
      statusH: 34,
      cardX: 18,
      cardY: 104,
      cardW: width - 36,
      cardH: height - 196,
      btnY: height - 78,
      btnH: 58,
      leftBtnX: 18,
      rightBtnX: 18 + halfBtnW + btnGap,
      btnW: halfBtnW,
    },
  }
}
