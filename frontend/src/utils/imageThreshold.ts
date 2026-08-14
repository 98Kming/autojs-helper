// 阈值化/自适应阈值化实时预览的像素处理纯函数
// 与后端 cv2.threshold / cv2.adaptiveThreshold 语义一致（灰度转换 BT.601，比较严格大于）

export function grayValue(r: number, g: number, b: number): number {
  return Math.round(0.299 * r + 0.587 * g + 0.114 * b)
}

// 就地修改 ImageData.data：RGBA → 灰度结果（RGB 同值，alpha 255）
export function applyThresholdToPixelData(
  data: Uint8ClampedArray,
  type: string,
  thresh: number,
  maxval: number,
): void {
  // Otsu/Triangle 自动阈值：先从原数据统计直方图
  let autoT: number | null = null
  if (type === 'otsu' || type === 'triangle') {
    const hist = new Array(256).fill(0)
    for (let i = 0; i < data.length; i += 4) {
      hist[grayValue(data[i], data[i + 1], data[i + 2])]++
    }
    autoT = type === 'otsu' ? computeOtsuThreshold(hist) : computeTriangleThreshold(hist)
  }
  const t = autoT ?? thresh
  for (let i = 0; i < data.length; i += 4) {
    const src = grayValue(data[i], data[i + 1], data[i + 2])
    let v: number
    switch (type) {
      case 'binary': v = src > t ? maxval : 0; break
      case 'binary_inv': v = src > t ? 0 : maxval; break
      case 'trunc': v = Math.min(src, t); break
      case 'tozero': v = src > t ? src : 0; break
      case 'tozero_inv': v = src > t ? 0 : src; break
      case 'otsu':
      case 'triangle': v = src > t ? maxval : 0; break
      default: v = 0
    }
    data[i] = v
    data[i + 1] = v
    data[i + 2] = v
    data[i + 3] = 255
  }
}

export function computeGrayHistogram(data: Uint8ClampedArray): number[] {
  const hist = new Array(256).fill(0)
  for (let i = 0; i < data.length; i += 4) {
    hist[grayValue(data[i], data[i + 1], data[i + 2])]++
  }
  return hist
}

// Otsu 最大类间方差法；平局取最小阈值（与 OpenCV 遍历方向一致）
export function computeOtsuThreshold(hist: number[]): number {
  const total = hist.reduce((a, b) => a + b, 0)
  const totalSum = hist.reduce((s, n, i) => s + n * i, 0)
  let sumB = 0
  let wB = 0
  let best = 0
  let bestVar = -1
  for (let t = 0; t < 256; t++) {
    wB += hist[t]
    if (wB === 0) continue
    const wF = total - wB
    if (wF === 0) break
    sumB += t * hist[t]
    const mB = sumB / wB
    const mF = (totalSum - sumB) / wF
    const between = wB * wF * (mB - mF) * (mB - mF)
    if (between > bestVar) {
      bestVar = between
      best = t
    }
  }
  return best
}

// Triangle 三角法（照 OpenCV thresh.cpp 语义）
export function computeTriangleThreshold(hist: number[]): number {
  let maxpos = 0
  for (let i = 1; i < 256; i++) {
    if (hist[i] > hist[maxpos]) maxpos = i
  }
  let minpos = 0
  if (maxpos > 127) {
    for (let i = 0; i < 256; i++) { if (hist[i] > 0) { minpos = i; break } }
  } else {
    for (let i = 255; i >= 0; i--) { if (hist[i] > 0) { minpos = i; break } }
  }
  if (minpos === maxpos) return maxpos
  // 峰偏左时 minpos 从右端找，minpos > maxpos；统一为升序区间遍历
  // （交换两端点连线不变，垂直距离取绝对值相等）
  const lo = Math.min(minpos, maxpos)
  const hi = Math.max(minpos, maxpos)
  const x1 = lo, y1 = hist[lo]
  const x2 = hi, y2 = hist[hi]
  // 遍历其间 bin，找与 (x1,y1)-(x2,y2) 连线垂直距离最大的点
  let best = lo
  let bestDist = -1
  const dx = x2 - x1
  const dy = y2 - y1
  const len = Math.sqrt(dx * dx + dy * dy)
  for (let x = lo; x <= hi; x++) {
    const y = hist[x]
    const dist = Math.abs((dy * x - dx * y + x2 * y1 - y2 * x1) / len)
    if (dist > bestDist) {
      bestDist = dist
      best = x
    }
  }
  return best
}
