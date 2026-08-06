import { describe, it, expect } from 'vitest'
import { parseHex, applyInRangeToPixelData, intervalToRange } from './imageRange'

describe('parseHex', () => {
  it('解析 #RRGGBB 为标准 RGB 分量', () => {
    expect(parseHex('#FF0000')).toEqual({ r: 255, g: 0, b: 0 })
    expect(parseHex('#00ff00')).toEqual({ r: 0, g: 255, b: 0 })
    expect(parseHex('#000000')).toEqual({ r: 0, g: 0, b: 0 })
    expect(parseHex('#ffffff')).toEqual({ r: 255, g: 255, b: 255 })
  })

  it('无 # 前缀的 6 位 hex 也接受', () => {
    expect(parseHex('FF0000')).toEqual({ r: 255, g: 0, b: 0 })
  })

  it('非法值返回 null', () => {
    expect(parseHex('abc')).toBeNull()
    expect(parseHex('#12345')).toBeNull()
    expect(parseHex('#gggggg')).toBeNull()
    expect(parseHex('')).toBeNull()
  })
})

describe('applyInRangeToPixelData', () => {
  function makePixelData(...pixels: [number, number, number][]): Uint8ClampedArray {
    const data = new Uint8ClampedArray(pixels.length * 4)
    pixels.forEach(([r, g, b], i) => {
      data[i * 4] = r
      data[i * 4 + 1] = g
      data[i * 4 + 2] = b
      data[i * 4 + 3] = 255
    })
    return data
  }

  it('全范围（#000000~#ffffff）全部变白', () => {
    const data = makePixelData([255, 0, 0], [0, 255, 0], [0, 0, 0], [255, 255, 255])
    applyInRangeToPixelData(data, { r: 0, g: 0, b: 0 }, { r: 255, g: 255, b: 255 })
    expect(Array.from(data))
      .toEqual([255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255, 255])
  })

  it('精确范围（#ff0000~#ff0000）只保留纯红，其余变黑', () => {
    const data = makePixelData([255, 0, 0], [254, 0, 0], [255, 1, 0])
    applyInRangeToPixelData(data, { r: 255, g: 0, b: 0 }, { r: 255, g: 0, b: 0 })
    expect(Array.from(data)).toEqual([255, 255, 255, 255, 0, 0, 0, 255, 0, 0, 0, 255])
  })

  it('范围不含的颜色全部变黑', () => {
    const data = makePixelData([0, 255, 0], [0, 0, 255])
    applyInRangeToPixelData(data, { r: 255, g: 0, b: 0 }, { r: 255, g: 0, b: 0 })
    expect(Array.from(data)).toEqual([0, 0, 0, 255, 0, 0, 0, 255])
  })

  it('alpha 通道保持 255', () => {
    const data = makePixelData([10, 20, 30])
    applyInRangeToPixelData(data, { r: 0, g: 0, b: 0 }, { r: 255, g: 255, b: 255 })
    expect(data[3]).toBe(255)
  })
})

describe('intervalToRange', () => {
  it('#888888 ± 16 → [0x78, 0x98]', () => {
    expect(intervalToRange({ r: 0x88, g: 0x88, b: 0x88 }, 16))
      .toEqual({ lower: { r: 0x78, g: 0x78, b: 0x78 }, upper: { r: 0x98, g: 0x98, b: 0x98 } })
  })

  it('下界 clamp 到 0', () => {
    expect(intervalToRange({ r: 0, g: 0, b: 0 }, 16))
      .toEqual({ lower: { r: 0, g: 0, b: 0 }, upper: { r: 16, g: 16, b: 16 } })
  })

  it('上界 clamp 到 255', () => {
    expect(intervalToRange({ r: 255, g: 255, b: 255 }, 16))
      .toEqual({ lower: { r: 239, g: 239, b: 239 }, upper: { r: 255, g: 255, b: 255 } })
  })
})
