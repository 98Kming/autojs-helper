// 阈值化/自适应阈值化实时预览的像素处理纯函数
// 与 cv2.adaptiveThreshold 对拍：MEAN_C 二值输出逐像素一致；
// GAUSSIAN_C 二值输出一致率 ≥99.8%（渐变图 block≥11 边界像素 ±1 属 cv2 定点取整差异）
// 固定阈值/Otsu/Triangle 与后端 cv2.threshold 语义一致（灰度转换 BT.601，比较严格大于）
// Otsu/Triangle 自动阈值分别复现 OpenCV thresh.cpp 的 getThreshVal_Otsu_8u / getThreshVal_Triangle_8u

export function grayValue(r: number, g: number, b: number): number {
  return Math.round(0.299 * r + 0.587 * g + 0.114 * b)
}

export type ThresholdType = 'binary' | 'binary_inv' | 'trunc' | 'tozero' | 'tozero_inv' | 'otsu' | 'triangle'

export type AdaptiveMethod = 'mean_c' | 'gaussian_c'
export type AdaptiveThresholdType = 'binary' | 'binary_inv'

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

// 自适应阈值：邻域统计（均值/高斯加权均值）与比较分离。
// 积分图（MEAN_C）/可分离卷积（GAUSSIAN_C）均只依赖 method+block，
// 由调用方缓存（见 ImageModule 的 adaptiveStatsCache）。

// 自适应阈值邻域尺寸约束：cv2 对偶 blockSize 直接抛错；偶数 block 在本实现中会
// 产生浮点窗口索引（half=(block-1)/2）导致 TypedArray 取到 undefined → NaN 全黑，
// 或让 gaussianKernel1D 掉进恒等核输出"无模糊"的错误结果。两个入口统一拦截。
function assertOddBlockSize(block: number): void {
  if (block < 3 || block % 2 !== 1) {
    throw new Error(`blockSize 必须为 ≥3 的奇数: ${block}`)
  }
}

// 生成归一化一维高斯核，与 OpenCV adaptiveThreshold 实际核取值一致：
// ksize 3/5/7/9 用固定核表（3,5,7 为二项式核，9 为 [4,13,30,51,60,...]/256），
// ksize≥11 用默认 sigma 公式（sigma = n*0.15 + 0.35）。
// （cv2 8U 走定点路径，与浮点核存在 ±1 取整差异，见文件头对拍声明）
// 调用方（computeAdaptiveMeans）已校验 block 为 ≥3 的奇数，此处无兜底分支。
function gaussianKernel1D(block: number): number[] {
  if (block === 3) return [0.25, 0.5, 0.25]
  if (block === 5) return [0.0625, 0.25, 0.375, 0.25, 0.0625]
  if (block === 7) return [0.03125, 0.109375, 0.21875, 0.28125, 0.21875, 0.109375, 0.03125]
  if (block === 9) return [4, 13, 30, 51, 60, 51, 30, 13, 4].map(v => v / 256)
  const sigma = ((block - 1) * 0.5 - 1) * 0.3 + 0.8
  const center = (block - 1) / 2
  const kernel: number[] = []
  let sum = 0
  for (let i = 0; i < block; i++) {
    const d = i - center
    const w = Math.exp(-(d * d) / (2 * sigma * sigma))
    kernel.push(w)
    sum += w
  }
  for (let i = 0; i < block; i++) kernel[i] /= sum
  return kernel
}

// cv2 8U 高斯取整为半入/逐项截断/定点每趟舍入（无统一规则，小图上有非确定性 bug），
// 无法逐位复刻；TS 用精确浮点 + 最近取整，均值图与 cv2 存在 ±1 差异，
// 对二值输出影响可忽略（实测 848 组对拍仅 2 组渐变图 block≥11 边界差 1 像素）
function roundHalfEven(x: number): number {
  const f = Math.floor(x)
  const d = x - f
  return d < 0.5 || (d === 0.5 && f % 2 === 0) ? f : f + 1
}

// 计算邻域统计图（宽度 w、高度 h 的灰度），返回 Float32Array（行优先）
export function computeAdaptiveMeans(
  gray: Uint8Array,
  w: number,
  h: number,
  method: AdaptiveMethod,
  block: number,
): Float32Array {
  assertOddBlockSize(block)
  const means = new Float32Array(w * h)
  if (method === 'mean_c') {
    // 边界 BORDER_REPLICATE：先向四周复制 half 圈像素，再取完整 block×block 窗口。
    // （直接 clamp 窗口到图像内部会缩小窗口/改变均值语义，与 cv2 不一致）
    const half = (block - 1) / 2
    const pw = w + 2 * half
    const ph = h + 2 * half
    const padded = new Uint8Array(pw * ph)
    for (let y = 0; y < ph; y++) {
      const sy = Math.max(0, Math.min(h - 1, y - half)) * w
      for (let x = 0; x < pw; x++) {
        padded[y * pw + x] = gray[sy + Math.max(0, Math.min(w - 1, x - half))]
      }
    }
    // 积分图（尺寸 (pw+1)×(ph+1)）
    const integral = new Float64Array((pw + 1) * (ph + 1))
    for (let y = 0; y < ph; y++) {
      let rowSum = 0
      for (let x = 0; x < pw; x++) {
        rowSum += padded[y * pw + x]
        integral[(y + 1) * (pw + 1) + x + 1] = integral[y * (pw + 1) + x + 1] + rowSum
      }
    }
    const area = block * block
    for (let y = 0; y < h; y++) {
      const y2 = y + block
      for (let x = 0; x < w; x++) {
        const x2 = x + block
        const sum = integral[y2 * (pw + 1) + x2] - integral[y * (pw + 1) + x2]
          - integral[y2 * (pw + 1) + x] + integral[y * (pw + 1) + x]
        // cv2 adaptiveThreshold 的 mean 图为 CV_8U（boxFilter 输出饱和取整）
        means[y * w + x] = Math.round(sum / area)
      }
    }
  } else {
    // gaussian_c：可分离卷积（水平 + 垂直），边界 replicate（clamp）
    const kernel = gaussianKernel1D(block)
    const half = (block - 1) / 2
    const tmp = new Float64Array(w * h)
    // 水平
    for (let y = 0; y < h; y++) {
      for (let x = 0; x < w; x++) {
        let acc = 0
        for (let k = 0; k < block; k++) {
          const sx = Math.max(0, Math.min(w - 1, x - half + k))
          acc += gray[y * w + sx] * kernel[k]
        }
        tmp[y * w + x] = acc
      }
    }
    // 垂直
    for (let y = 0; y < h; y++) {
      for (let x = 0; x < w; x++) {
        let acc = 0
        for (let k = 0; k < block; k++) {
          const sy = Math.max(0, Math.min(h - 1, y - half + k))
          acc += tmp[sy * w + x] * kernel[k]
        }
        // 同 MEAN_C：cv2 的 mean 图为 CV_8U；此处为最近取整近似（cv2 取整差异见 roundHalfEven 注释）
        means[y * w + x] = roundHalfEven(acc)
      }
    }
  }
  return means
}

export function toGray(data: Uint8ClampedArray): Uint8Array {
  const gray = new Uint8Array(data.length / 4)
  for (let i = 0, j = 0; i < data.length; i += 4, j++) {
    gray[j] = grayValue(data[i], data[i + 1], data[i + 2])
  }
  return gray
}

// 就地修改 ImageData.data：自适应阈值比较（严格大于）。
// means 为邻域统计图缓存（未传时内部现算）；w/h 为图片尺寸
export function applyAdaptiveThresholdToPixelData(
  data: Uint8ClampedArray,
  method: AdaptiveMethod,
  type: AdaptiveThresholdType,
  maxval: number,
  block: number,
  c: number,
  w: number,
  h: number,
  means?: Float32Array,
): void {
  // means 缓存路径的 block 已由 computeAdaptiveMeans 校验过；本函数独立调用时仍需自校验
  assertOddBlockSize(block)
  const stats = means ?? computeAdaptiveMeans(toGray(data), w, h, method, block)
  for (let y = 0; y < h; y++) {
    for (let x = 0; x < w; x++) {
      const i = (y * w + x) * 4
      const src = grayValue(data[i], data[i + 1], data[i + 2])
      const hit = src > stats[y * w + x] - c
      const v = type === 'binary' ? (hit ? maxval : 0) : (hit ? 0 : maxval)
      data[i] = v
      data[i + 1] = v
      data[i + 2] = v
      data[i + 3] = 255
    }
  }
}
