import { describe, it, expect } from 'vitest'
import {
  grayValue, applyThresholdToPixelData, computeGrayHistogram,
  computeOtsuThreshold, computeTriangleThreshold,
  computeAdaptiveMeans, applyAdaptiveThresholdToPixelData,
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

describe('applyAdaptiveThresholdToPixelData - MEAN_C', () => {
  // 3×3 灰度（RGB 同值）：
  // [10, 20, 30]
  // [40, 50, 60]
  // [70, 80, 90]
  const pixels: [number, number, number][] = [
    [10, 10, 10], [20, 20, 20], [30, 30, 30],
    [40, 40, 40], [50, 50, 50], [60, 60, 60],
    [70, 70, 70], [80, 80, 80], [90, 90, 90],
  ]

  // 以下全矩阵期望为 Python 端 cv2.adaptiveThreshold(MEAN_C, BORDER_REPLICATE) 实测黄金值：
  // C=0 → [[0,0,0],[0,0,255],[255,255,255]]；C=1 → [[0,0,0],[0,255,255],[255,255,255]]
  // 注意右下 (2,2) 灰度 90 恒为 255：任何邻域均值都 < 90，严格大于恒真
  it('block=3、C=0：中心 50 的邻域均值为 50，50 > 50 为假 → 0', () => {
    const data = makePixelData(...pixels)
    applyAdaptiveThresholdToPixelData(data, 'mean_c', 'binary', 255, 3, 0, 3, 3)
    expect(grayOf(data)).toEqual([
      0, 0, 0,
      0, 0, 255,
      255, 255, 255,
    ])
  })

  it('block=3、C=1：中心 50 与邻域均值 50 比较 50 > 49 为真 → 255', () => {
    const data = makePixelData(...pixels)
    applyAdaptiveThresholdToPixelData(data, 'mean_c', 'binary', 255, 3, 1, 3, 3)
    expect(grayOf(data)).toEqual([
      0, 0, 0,
      0, 255, 255,
      255, 255, 255,
    ])
  })

  it('computeAdaptiveMeans MEAN_C：3×3 block=3 手算全矩阵（replicate 边界，均值图按 cv2 语义 CV_8U 取整）', () => {
    const gray = new Uint8Array(pixels.map(([r]) => r))
    const means = computeAdaptiveMeans(gray, 3, 3, 'mean_c', 3)
    // 手算与 Python cv2 boxFilter(CV_8U, BORDER_REPLICATE) 实测一致：
    // [210/9, 270/9, 330/9] → [23, 30, 37]
    // [390/9, 450/9, 510/9] → [43, 50, 57]
    // [570/9, 630/9, 690/9] → [63, 70, 77]
    // 如左上角 (0,0)：窗口 [10,10,20; 10,10,20; 40,40,50] 求和 210 → 23.33 → 23
    expect(Array.from(means)).toEqual([23, 30, 37, 43, 50, 57, 63, 70, 77])
  })

  it('binary_inv 取反语义', () => {
    const data = makePixelData(...pixels)
    applyAdaptiveThresholdToPixelData(data, 'mean_c', 'binary_inv', 255, 3, 1, 3, 3)
    // 中心 50 > 49 为真 → binary_inv 输出 0；其余输出 255
    expect(grayOf(data)[4]).toBe(0)
    expect(grayOf(data)[0]).toBe(255)
  })

  it('偶 blockSize 抛错（对齐 cv2 语义）', () => {
    const data = makePixelData([10, 10, 10])
    expect(() => applyAdaptiveThresholdToPixelData(data, 'mean_c', 'binary', 255, 4, 0, 3, 3))
      .toThrow('blockSize 必须为 ≥3 的奇数')
    expect(() => computeAdaptiveMeans(new Uint8Array([10, 20, 30, 40, 50, 60, 70, 80, 90]), 3, 3, 'mean_c', 2))
      .toThrow('blockSize 必须为 ≥3 的奇数')
  })
})

describe('applyAdaptiveThresholdToPixelData - GAUSSIAN_C', () => {
  const pixels: [number, number, number][] = [
    [10, 10, 10], [20, 20, 20], [30, 30, 30],
    [40, 40, 40], [50, 50, 50], [60, 60, 60],
    [70, 70, 70], [80, 80, 80], [90, 90, 90],
  ]

  it('block=3、C=0：全矩阵与 Python cv2 黄金一致（中心加权均值恰为 50，50>50 假 → 0）', () => {
    const data = makePixelData(...pixels)
    applyAdaptiveThresholdToPixelData(data, 'gaussian_c', 'binary', 255, 3, 0, 3, 3)
    // cv2.adaptiveThreshold(GAUSSIAN_C, C=0) 实测黄金值 [[0,0,0],[0,0,255],[255,255,255]]：
    // 该对称渐变下高斯均值图与盒式均值图中心同为 50；边界窗口含更大值 → 均值 > 灰度 → 0，
    // 右下 (2,2) 灰度 90 > 均值 80 → 255（各点均值与灰度差 ≥2，cv2 半入/TS 半偶的 ±1 不翻转输出）
    expect(grayOf(data)).toEqual([
      0, 0, 0,
      0, 0, 255,
      255, 255, 255,
    ])
  })

  it('block=3、C=1：中心加权均值≈50 > 49 为真 → 255', () => {
    const data = makePixelData(...pixels)
    applyAdaptiveThresholdToPixelData(data, 'gaussian_c', 'binary', 255, 3, 1, 3, 3)
    expect(grayOf(data)[4]).toBe(255)
  })

  it('GAUSSIAN_C 中心权重高于边缘：非对称图案高斯均值低于盒式均值', () => {
    // 3×3：亮点在左列
    // [100, 10, 10]
    // [100, 10, 10]
    // [100, 10, 10]
    const pixels: [number, number, number][] = [
      [100, 100, 100], [10, 10, 10], [10, 10, 10],
      [100, 100, 100], [10, 10, 10], [10, 10, 10],
      [100, 100, 100], [10, 10, 10], [10, 10, 10],
    ]
    // 中心像素 (1,1)：盒式均值 = (100*3 + 10*6) / 9 = 360/9 = 40
    // 高斯核 [0.25, 0.5, 0.25] 对左右列同权 0.25、中心列 0.5：亮点列在边缘被降权（非升权），
    // 加权均值 = 0.25*100 + 0.5*10 + 0.25*10 = 32.5 < 40（cv2 实测 33 vs box 40，TS 半偶取整 32，方向一致）
    const box = 40
    const gray = new Uint8Array(pixels.map(([r]) => r))
    const gauss = computeAdaptiveMeans(gray, 3, 3, 'gaussian_c', 3)
    expect(gauss[4]).toBeLessThan(box)
    expect(gauss[4]).toBeLessThan(100)
  })
})
