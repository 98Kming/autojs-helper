import { vi } from 'vitest'
import { config } from '@vue/test-utils'
import ElementPlus from 'element-plus'

// 全局注册 Element Plus 组件
config.global.plugins = [ElementPlus]

// jsdom 缺少 ResizeObserver（组件内预览功能使用）
if (typeof ResizeObserver === 'undefined') {
  class MockResizeObserver {
    observe = vi.fn()
    unobserve = vi.fn()
    disconnect = vi.fn()
    constructor() {}
  }
  ;(globalThis as any).ResizeObserver = MockResizeObserver
}
