import { describe, it, expect } from 'vitest'
import {
  grayValue, applyThresholdToPixelData, computeGrayHistogram,
  computeOtsuThreshold, computeTriangleThreshold,
} from './imageThreshold'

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

function grayOf(data: Uint8ClampedArray): number[] {
  const out: number[] = []
  for (let i = 0; i < data.length; i += 4) out.push(data[i])
  return out
}

describe('grayValue', () => {
  it('BT.601 灰度：0.299r + 0.587g + 0.114b，round 取整', () => {
    expect(grayValue(255, 0, 0)).toBe(Math.round(0.299 * 255))   // 76
    expect(grayValue(0, 255, 0)).toBe(Math.round(0.587 * 255))   // 150
    expect(grayValue(0, 0, 255)).toBe(Math.round(0.114 * 255))   // 29
    expect(grayValue(255, 255, 255)).toBe(255)
    expect(grayValue(0, 0, 0)).toBe(0)
  })
})

describe('applyThresholdToPixelData - binary/binary_inv', () => {
  // 纯灰像素 (x,x,x) 的 BT.601 灰度 = x，灰度值：10, 20, 30
  it('binary: src > thresh ? maxval : 0（严格大于，=thresh 归 0）', () => {
    const data = makePixelData([10, 10, 10], [20, 20, 20], [30, 30, 30])
    applyThresholdToPixelData(data, 'binary', 20, 255)
    expect(grayOf(data)).toEqual([0, 0, 255])
  })

  it('binary_inv: src > thresh ? 0 : maxval', () => {
    const data = makePixelData([10, 10, 10], [20, 20, 20], [30, 30, 30])
    applyThresholdToPixelData(data, 'binary_inv', 20, 255)
    expect(grayOf(data)).toEqual([255, 255, 0])
  })
})

describe('applyThresholdToPixelData - trunc/tozero/tozero_inv', () => {
  // 灰度值：10, 128, 200
  it('trunc: min(src, thresh)，maxval 忽略', () => {
    const data = makePixelData([10, 10, 10], [128, 128, 128], [200, 200, 200])
    applyThresholdToPixelData(data, 'trunc', 100, 999)
    expect(grayOf(data)).toEqual([10, 100, 100])
  })

  it('tozero: src > thresh ? src : 0', () => {
    const data = makePixelData([10, 10, 10], [128, 128, 128], [200, 200, 200])
    applyThresholdToPixelData(data, 'tozero', 100, 999)
    expect(grayOf(data)).toEqual([0, 128, 200])
  })

  it('tozero_inv: src > thresh ? 0 : src', () => {
    const data = makePixelData([10, 10, 10], [128, 128, 128], [200, 200, 200])
    applyThresholdToPixelData(data, 'tozero_inv', 100, 999)
    expect(grayOf(data)).toEqual([10, 0, 0])
  })
})

describe('computeGrayHistogram / Otsu / Triangle', () => {
  it('直方图统计 256 级灰度', () => {
    const data = makePixelData([10, 10, 10], [10, 10, 10], [200, 200, 200])
    const hist = computeGrayHistogram(data)
    expect(hist[10]).toBe(2)
    expect(hist[200]).toBe(1)
    expect(hist.reduce((a, b) => a + b, 0)).toBe(3)
  })

  it('Otsu：双峰直方图阈值落在两簇之间', () => {
    const hist = new Array(256).fill(0)
    for (let i = 0; i <= 99; i++) hist[i] = 1    // 低簇
    for (let i = 200; i <= 255; i++) hist[i] = 1  // 高簇
    const t = computeOtsuThreshold(hist)
    expect(t).toBeGreaterThanOrEqual(99)
    expect(t).toBeLessThanOrEqual(200)
  })

  it('Otsu：平局取最小阈值', () => {
    // 全部像素同灰度 → 任何阈值类间方差为 0，取遍历第一个（最小 t）
    const hist = new Array(256).fill(0)
    hist[128] = 10
    expect(computeOtsuThreshold(hist)).toBe(0)
  })

  // 以下 Triangle 期望值均为 Python 端 cv2.threshold(THRESH_TRIANGLE) 实测黄金值，
  // 与 OpenCV thresh.cpp getThreshVal_Triangle_8u 逐行复现的实现比对一致
  it('Triangle：单峰直方图（峰 150，高斯 σ=30，左侧有空 bin），与 cv2 黄金值 92 一致', () => {
    const hist = new Array(256).fill(0)
    for (let i = 0; i < 256; i++) {
      hist[i] = Math.floor(200 * Math.exp(-((i - 150) ** 2) / (2 * 30 ** 2)))
    }
    hist[150] = 200
    expect(computeTriangleThreshold(hist)).toBe(92)
  })

  it('Triangle：峰偏左触发镜像翻转（峰 50，高斯 σ=25），与 cv2 黄金值 98 一致', () => {
    const hist = new Array(256).fill(0)
    for (let i = 0; i < 256; i++) {
      hist[i] = Math.floor(180 * Math.exp(-((i - 50) ** 2) / (2 * 25 ** 2)))
    }
    hist[50] = 180
    expect(computeTriangleThreshold(hist)).toBe(98)
  })

  it('Triangle：左端有空 bin 的单峰直方图，端点外扩/叉积语义生效（cv2 黄金值 9）', () => {
    // 构造：左端 0-9 为空，10..150 递增到峰 141，151..200 长尾递减
    // 左缘各点与基线连线共线、简化距离处处相等 → 阈值贴左端点（= 首个非零 bin - 2），cv2 实测 9
    const hist = new Array(256).fill(0)
    for (let i = 10; i <= 150; i++) hist[i] = i - 9    // 10..150 递增到 141
    for (let i = 151; i <= 200; i++) hist[i] = 201 - i // 151..200 递减到 1
    expect(computeTriangleThreshold(hist)).toBe(9)
  })

  it('Triangle：全黑图像退化情形与 cv2 一致返回 1（非 0）', () => {
    const hist = new Array(256).fill(0)
    hist[0] = 10
    expect(computeTriangleThreshold(hist)).toBe(1)
  })

  it('otsu 类型应用自动阈值 + binary 语义', () => {
    const data = makePixelData([10, 10, 10], [10, 10, 10], [200, 200, 200])
    applyThresholdToPixelData(data, 'otsu', 0, 255)
    const out = grayOf(data)
    expect(out[0]).toBe(0)
    expect(out[2]).toBe(255)
  })

  it('triangle 类型应用自动阈值 + binary 语义', () => {
    const data = makePixelData([10, 10, 10], [10, 10, 10], [200, 200, 200])
    applyThresholdToPixelData(data, 'triangle', 0, 255)
    const out = grayOf(data)
    // 阈值应介于 10 与 200 之间（两簇分离）
    expect(out[0]).toBe(0)
    expect(out[2]).toBe(255)
  })
})
