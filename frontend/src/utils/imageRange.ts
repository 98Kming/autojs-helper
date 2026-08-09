// 二值化实时预览的像素处理纯函数
// 与后端 cv2.inRange 语义等价：逐通道 [lower, upper] 闭区间比较，范围内 255，范围外 0

export interface RGB {
  r: number
  g: number
  b: number
}

export function parseHex(hex: string): RGB | null {
  let s = hex.trim()
  if (s.startsWith('#')) s = s.slice(1)
  if (s.length !== 6) return null
  const r = parseInt(s.slice(0, 2), 16)
  const g = parseInt(s.slice(2, 4), 16)
  const b = parseInt(s.slice(4, 6), 16)
  if (Number.isNaN(r) || Number.isNaN(g) || Number.isNaN(b)) return null
  return { r, g, b }
}

// 就地修改 ImageData.data（RGBA 顺序）：范围内像素变白（255），范围外变黑（0），alpha 恒 255
export function applyInRangeToPixelData(
  data: Uint8ClampedArray,
  lower: RGB,
  upper: RGB,
): void {
  for (let i = 0; i < data.length; i += 4) {
    const r = data[i]
    const g = data[i + 1]
    const b = data[i + 2]
    const hit = r >= lower.r && r <= upper.r
      && g >= lower.g && g <= upper.g
      && b >= lower.b && b <= upper.b
    const v = hit ? 255 : 0
    data[i] = v
    data[i + 1] = v
    data[i + 2] = v
    data[i + 3] = 255
  }
}

// 以 color 为中心、每通道 ±interval 的范围（clamp 到 0-255）
// 与后端 interval_image 的 clamp 逻辑逐通道一致，保证预览与执行结果相同
export function intervalToRange(color: RGB, interval: number): { lower: RGB; upper: RGB } {
  const clamp = (v: number) => Math.max(0, Math.min(255, v))
  return {
    lower: {
      r: clamp(color.r - interval),
      g: clamp(color.g - interval),
      b: clamp(color.b - interval),
    },
    upper: {
      r: clamp(color.r + interval),
      g: clamp(color.g + interval),
      b: clamp(color.b + interval),
    },
  }
}
