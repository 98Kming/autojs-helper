// 阈值化/自适应阈值化实时预览的像素处理纯函数
// 与后端 cv2.threshold / cv2.adaptiveThreshold 语义一致（灰度转换 BT.601，比较严格大于）
// Otsu/Triangle 自动阈值分别复现 OpenCV thresh.cpp 的 getThreshVal_Otsu_8u / getThreshVal_Triangle_8u

export function grayValue(r: number, g: number, b: number): number {
  return Math.round(0.299 * r + 0.587 * g + 0.114 * b)
}

export type ThresholdType = 'binary' | 'binary_inv' | 'trunc' | 'tozero' | 'tozero_inv' | 'otsu' | 'triangle'

// 就地修改 ImageData.data：RGBA → 灰度结果（RGB 同值，alpha 255）
export function applyThresholdToPixelData(
  data: Uint8ClampedArray,
  type: ThresholdType,
  thresh: number,
  maxval: number,
): void {
  // Otsu/Triangle 自动阈值：先从原数据统计直方图
  let autoT: number | null = null
  if (type === 'otsu' || type === 'triangle') {
    const hist = computeGrayHistogram(data)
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
      default: v = 0 // ThresholdType 字面量联合下不可达，防御保留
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

// Triangle 三角法（照 OpenCV thresh.cpp getThreshVal_Triangle_8u 逐行复现，已与 cv2 4.x 黄金对比验证）
// 与"垂直距离最大"的经典启发式不同，OpenCV 用的是省略常数项的简化距离 a*i + b*h[i]（a=峰值，b=leftBound-maxInd），
// 且阈值 = 最大距离 bin 减 1；退化情形返回可能超出 [0,255]（如全平直方图返回 256、全黑返回 1），与 cv2 保持一致
export function computeTriangleThreshold(hist: number[]): number {
  const N = 256
  // 左端点：第一个非零 bin，再向左扩一个空 bin
  let leftBound = 0
  for (let i = 0; i < N; i++) {
    if (hist[i] > 0) { leftBound = i; break }
  }
  if (leftBound > 0) leftBound--
  // 右端点：从右往左（不含 index 0）第一个非零 bin，再向右扩一个空 bin
  let rightBound = 0
  for (let i = N - 1; i > 0; i--) {
    if (hist[i] > 0) { rightBound = i; break }
  }
  if (rightBound < N - 1) rightBound++
  // 峰值（遍历中第一个出现的最大 bin）
  let maxInd = 0
  let max = 0
  for (let i = 0; i < N; i++) {
    if (hist[i] > max) { max = hist[i]; maxInd = i }
  }
  // 峰离左端更近 → 翻转直方图（镜像）；翻转后原 rightBound 成为新 leftBound
  let h = hist
  let flipped = false
  if (maxInd - leftBound < rightBound - maxInd) {
    flipped = true
    h = hist.slice().reverse()
    leftBound = N - 1 - rightBound
    maxInd = N - 1 - maxInd
  }
  // 在 (leftBound, maxInd] 内找最大未归一化距离；dist 初始 0，严格大于（≤0 不入选）
  let thresh = leftBound
  let dist = 0
  const a = max
  const b = leftBound - maxInd
  for (let i = leftBound + 1; i <= maxInd; i++) {
    const tempdist = a * i + b * h[i]
    if (tempdist > dist) {
      dist = tempdist
      thresh = i
    }
  }
  thresh--
  // 翻转后需把阈值映射回原空间
  if (flipped) thresh = N - 1 - thresh
  return thresh
}
