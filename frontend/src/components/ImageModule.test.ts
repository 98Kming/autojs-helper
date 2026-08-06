import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { nextTick } from 'vue'
import ImageModule from './ImageModule.vue'
import { useDevices } from '@/composables/useDevices'

beforeEach(() => {
  // useDevices 为模块级单例，重置共享设备列表避免跨测试累积
  useDevices().devices.value = []
  ;(window as any).pywebview = {
    api: {
      list_images: vi.fn().mockResolvedValue([
        { id: '1', name: 'a.png', time: '今天', width: 100, height: 100, dataUrl: '' },
        { id: '2', name: 'b.png', time: '今天', width: 100, height: 100, dataUrl: '' },
        { id: '3', name: 'c.png', time: '昨天', width: 200, height: 200, dataUrl: '' },
      ]),
      get_image_data: vi.fn().mockResolvedValue({ success: false }),
      delete_images: vi.fn().mockResolvedValue({ deleted: [], failed: [] }),
      import_images: vi.fn().mockResolvedValue({ cancelled: true }),
      crop_image: vi.fn(),
      grayscale_image: vi.fn(),
      threshold_image: vi.fn(),
      adaptive_threshold: vi.fn(),
      in_range_image: vi.fn(),
      interval_image: vi.fn(),
      save_image: vi.fn().mockResolvedValue({ success: true }),
      screenshot_multi: vi.fn().mockResolvedValue([]),
      find_image_on_device: vi.fn(),
    },
  }
})

describe('ImageModule - 表格自适应高度', () => {
  it('el-table 渲染正常', async () => {
    const wrapper = mount(ImageModule, { attachTo: document.body })
    await new Promise(r => setTimeout(r, 50))
    await nextTick()

    const table = wrapper.findComponent({ ref: 'tableRef' })
    expect(table.exists()).toBe(true)
  })

  it('flex 布局结构完整（.image-list > .list-items-wrapper > el-table）', async () => {
    const wrapper = mount(ImageModule, { attachTo: document.body })
    await new Promise(r => setTimeout(r, 50))
    await nextTick()

    const imageList = wrapper.find('.image-list')
    const listWrapper = wrapper.find('.list-items-wrapper')
    const table = wrapper.findComponent({ ref: 'tableRef' })

    expect(imageList.exists()).toBe(true)
    expect(listWrapper.exists()).toBe(true)
    expect(table.exists()).toBe(true)
  })

  it('批量操作栏选中后出现', async () => {
    const wrapper = mount(ImageModule, { attachTo: document.body })
    await new Promise(r => setTimeout(r, 50))
    await nextTick()

    // 批量栏初始不可见
    expect(wrapper.find('.batch-bar').exists()).toBe(false)

    // 触发表格选中事件
    const table = wrapper.findComponent({ ref: 'tableRef' })
    await table.vm.$emit('selection-change', [
      { id: '1', name: 'a.png' },
    ])
    await nextTick()

    // 批量栏出现
    expect(wrapper.find('.batch-bar').exists()).toBe(true)
    expect(wrapper.text()).toContain('已选 1 张')
  })

  it('取色功能按钮存在', async () => {
    const wrapper = mount(ImageModule, { attachTo: document.body })
    await new Promise(r => setTimeout(r, 50))
    await nextTick()

    const buttons = wrapper.findAll('.fn-btn')
    const colorPickerBtn = buttons.find(b => b.text().includes('取色'))
    expect(colorPickerBtn).toBeDefined()
  })

  it('OCR 功能按钮存在', async () => {
    const wrapper = mount(ImageModule, { attachTo: document.body })
    await new Promise(r => setTimeout(r, 50))
    await nextTick()

    const buttons = wrapper.findAll('.fn-btn')
    const ocrBtn = buttons.find(b => b.text().includes('OCR'))
    expect(ocrBtn).toBeDefined()
  })

  it('取色模式提示文案', async () => {
    const wrapper = mount(ImageModule, { attachTo: document.body })
    await new Promise(r => setTimeout(r, 50))
    await nextTick()

    // 点击取色按钮
    const buttons = wrapper.findAll('.fn-btn')
    const colorPickerBtn = buttons.find(b => b.text().includes('取色'))!
    await colorPickerBtn.trigger('click')
    await nextTick()

    // 进入取色模式，显示取色提示（组件挂载后已自动选中第一张图片，显示点击提示）
    expect(wrapper.text()).toContain('点击图片完成取色')
  })
})

/** 注入一台已勾选设备到 useDevices 共享状态，供识图/OCR 执行使用 */
function pushSelectedDevice() {
  const { devices } = useDevices()
  devices.value.push({
    id: 'dev_1', name: 'dev1', ip: '127.0.0.1', port: 5037, status: 'online',
    latency: null, resolution: null, autojsVersion: null, onlineDuration: null,
    reconnectRetry: 0, reconnectMax: 10, autoReconnect: true, selected: true,
  })
}

describe('ImageModule - OCR 功能', () => {
  /** mock ocr_on_device，返回带文本的识别结果（含识别截图字段） */
  function mockOcrApi() {
    const ocrMock = vi.fn().mockResolvedValue({
      device_id: 'dev_1', success: true,
      texts: [{ text: 'Hello OCR', confidence: 0.95, bounds: null }],
      image_base64: 'fake_b64', image_width: 100, image_height: 100,
    })
    ;(window as any).pywebview.api.ocr_on_device = ocrMock
    return ocrMock
  }

  it('点击 OCR 按钮显示「限定识别区域」参数', async () => {
    const wrapper = mount(ImageModule, { attachTo: document.body })
    await new Promise(r => setTimeout(r, 50))
    await nextTick()

    // 初始为截图模式，无 OCR 参数
    expect(wrapper.text()).not.toContain('限定识别区域')

    const ocrBtn = wrapper.findAll('.fn-btn').find(b => b.text().includes('OCR'))!
    await ocrBtn.trigger('click')
    await nextTick()

    // 参数面板出现限定识别区域选项
    expect(wrapper.text()).toContain('限定识别区域')
    // 未勾选时不显示区域坐标参数
    expect(wrapper.text()).not.toContain('宽度')
    expect(wrapper.text()).not.toContain('高度')
  })

  it('OCR 执行：向 ocr_on_device 透传勾选设备，默认 region 为 null', async () => {
    pushSelectedDevice()
    const ocrMock = mockOcrApi()

    const wrapper = mount(ImageModule, { attachTo: document.body })
    await new Promise(r => setTimeout(r, 50))
    await nextTick()

    await wrapper.findAll('.fn-btn').find(b => b.text().includes('OCR'))!.trigger('click')
    await nextTick()
    await wrapper.find('.exec-btn').trigger('click')
    await flushPromises()

    // 全屏识别：region 为 null，设备 id 透传，且传入当前图片 base64
    expect(ocrMock).toHaveBeenCalledWith('dev_1', null, expect.any(String))
  })

  it('OCR 执行后渲染结果列表（OCR 模式内可见）', async () => {
    pushSelectedDevice()
    mockOcrApi()

    const wrapper = mount(ImageModule, { attachTo: document.body })
    await new Promise(r => setTimeout(r, 50))
    await nextTick()

    await wrapper.findAll('.fn-btn').find(b => b.text().includes('OCR'))!.trigger('click')
    await nextTick()
    await wrapper.find('.exec-btn').trigger('click')
    await flushPromises()

    // 停留在 OCR 模式，结果列表（含识别文本）可见
    expect(wrapper.text()).toContain('OCR 结果')
    expect(wrapper.text()).toContain('Hello OCR')
    expect(wrapper.find('.recognize-results').exists()).toBe(true)
  })

  it('OCR 执行：勾选限定区域后向 ocr_on_device 透传 region', async () => {
    pushSelectedDevice()
    const ocrMock = mockOcrApi()

    const wrapper = mount(ImageModule, { attachTo: document.body })
    await new Promise(r => setTimeout(r, 50))
    await nextTick()

    await wrapper.findAll('.fn-btn').find(b => b.text().includes('OCR'))!.trigger('click')
    await nextTick()
    // 勾选限定识别区域（按文本定位，避免命中「放大镜」checkbox）
    const regionCheckbox = wrapper.findAll('.el-checkbox').find(c => c.text().includes('限定识别区域'))!
    await regionCheckbox.find('input').setValue(true)
    await wrapper.find('.exec-btn').trigger('click')
    await flushPromises()

    // 默认参数 x/y/width/height = 0/0/100/100 换算为 region 对象，且传入当前图片 base64
    expect(ocrMock).toHaveBeenCalledWith('dev_1', { x: 0, y: 0, w: 100, h: 100 }, expect.any(String))
  })

  it('OCR 圈选：canvas 拖拽后自动勾选限定识别区域', async () => {
    const wrapper = mount(ImageModule, { attachTo: document.body })
    await new Promise(r => setTimeout(r, 50))
    await nextTick()

    await wrapper.findAll('.fn-btn').find(b => b.text().includes('OCR'))!.trigger('click')
    await nextTick()

    // 选中图片后渲染圈选 overlay（jsdom 中 getBoundingClientRect 为全 0、zoom=1，clientX/Y 即图片坐标）
    const overlay = wrapper.find('.crop-overlay')
    expect(overlay.exists()).toBe(true)

    // 定位「限定识别区域」checkbox（避免命中「放大镜」checkbox）
    const regionCheckbox = () => wrapper.findAll('.el-checkbox').find(c => c.text().includes('限定识别区域'))!

    // 初始未勾选
    expect(regionCheckbox().classes()).not.toContain('is-checked')

    // 拖拽圈选 (10,10) → (60,60)
    await overlay.trigger('mousedown', { clientX: 10, clientY: 10, button: 0 })
    await overlay.trigger('mousemove', { clientX: 60, clientY: 60, button: 0 })
    await overlay.trigger('mouseup')
    await nextTick()

    // 圈选完成自动勾选限定识别区域，并显示区域坐标参数
    expect(regionCheckbox().classes()).toContain('is-checked')
    expect(wrapper.text()).toContain('宽度')
    expect(wrapper.text()).toContain('高度')
  })

})

describe('ImageModule - 识图缩放', () => {
  function mockFindImageApi() {
    const findMock = vi.fn().mockResolvedValue({
      device_id: 'dev_1', success: true,
      matches: [{ x: 10, y: 20, similarity: 0.95 }], matchCount: 1,
    })
    ;(window as any).pywebview.api.find_image_on_device = findMock
    return findMock
  }

  it('点击识图按钮显示缩放入参', async () => {
    const wrapper = mount(ImageModule, { attachTo: document.body })
    await new Promise(r => setTimeout(r, 50))
    await nextTick()

    const recognizeBtn = wrapper.findAll('.fn-btn').find(b => b.text().includes('识图'))!
    await recognizeBtn.trigger('click')
    await nextTick()

    expect(wrapper.text()).toContain('缩放入参')
    expect(wrapper.text()).toContain('缩放比例')
  })

  it('识图执行：默认透传 scale=1、scaleTarget=template', async () => {
    pushSelectedDevice()
    const findMock = mockFindImageApi()

    const wrapper = mount(ImageModule, { attachTo: document.body })
    await new Promise(r => setTimeout(r, 50))
    await nextTick()

    await wrapper.findAll('.fn-btn').find(b => b.text().includes('识图'))!.trigger('click')
    await nextTick()
    await wrapper.find('.exec-btn').trigger('click')
    await flushPromises()

    expect(findMock).toHaveBeenCalledWith('dev_1', '1', 0.9, null, 1, 'template')
  })

  it('识图执行：选择屏幕截图后透传 scaleTarget=screen', async () => {
    pushSelectedDevice()
    const findMock = mockFindImageApi()

    const wrapper = mount(ImageModule, { attachTo: document.body })
    await new Promise(r => setTimeout(r, 50))
    await nextTick()

    await wrapper.findAll('.fn-btn').find(b => b.text().includes('识图'))!.trigger('click')
    await nextTick()

    // 缩放比例 100% 时缩放入参被禁用（100% 不缩放，缩放对象无意义），先按 ArrowLeft 调低比例（step=1）
    const scaleSlider = wrapper.findAll('.el-slider')[1]
    await scaleSlider.find('.el-slider__button').trigger('focus')
    await scaleSlider.find('.el-slider__button').trigger('keydown', { key: 'ArrowLeft' })
    await nextTick()

    const screenRadio = wrapper.findAll('.el-radio').find(r => r.text().includes('屏幕截图'))!
    await screenRadio.trigger('click')
    await wrapper.find('.exec-btn').trigger('click')
    await flushPromises()

    expect(findMock).toHaveBeenCalledWith('dev_1', '1', 0.9, null, 0.99, 'screen')
  })
})

describe('ImageModule - 二值化与自适应阈值化', () => {
  it('二值化按钮存在，点击后显示颜色参数与吸取按钮', async () => {
    const wrapper = mount(ImageModule, { attachTo: document.body })
    await new Promise(r => setTimeout(r, 50))
    await nextTick()

    const binaryBtn = wrapper.findAll('.fn-btn').find(b => b.text().includes('二值化'))!
    expect(binaryBtn).toBeDefined()
    await binaryBtn.trigger('click')
    await nextTick()

    expect(wrapper.text()).toContain('颜色下界')
    expect(wrapper.text()).toContain('颜色上界')
    expect(wrapper.text()).toContain('吸取下界')
    expect(wrapper.text()).toContain('吸取上界')
    expect(wrapper.text()).toContain('颜色范围内变白')
  })

  it('自适应阈值化按钮存在，点击后显示原二值化参数', async () => {
    const wrapper = mount(ImageModule, { attachTo: document.body })
    await new Promise(r => setTimeout(r, 50))
    await nextTick()

    const adaptiveBtn = wrapper.findAll('.fn-btn').find(b => b.text().includes('自适应阈值化'))!
    expect(adaptiveBtn).toBeDefined()
    await adaptiveBtn.trigger('click')
    await nextTick()

    expect(wrapper.text()).toContain('自适应方法')
    expect(wrapper.text()).toContain('块大小')
    expect(wrapper.text()).toContain('C 常数')
  })

  it('二值化执行：向 in_range_image 透传下界/上界颜色', async () => {
    const inRangeMock = vi.fn().mockResolvedValue({ success: true })
    ;(window as any).pywebview.api.in_range_image = inRangeMock

    const wrapper = mount(ImageModule, { attachTo: document.body })
    await new Promise(r => setTimeout(r, 50))
    await nextTick()

    await wrapper.findAll('.fn-btn').find(b => b.text().includes('二值化'))!.trigger('click')
    await nextTick()
    await wrapper.find('.exec-btn').trigger('click')
    await flushPromises()

    // 挂载后自动选中第一张图 a.png，建议文件名 a_binary.png 随透传
    expect(inRangeMock).toHaveBeenCalledWith('1', '#000000', '#ffffff', 'a_binary.png')
  })

  it('自适应阈值化执行：向 adaptive_threshold 透传原参数', async () => {
    const adaptiveMock = vi.fn().mockResolvedValue({ success: true })
    ;(window as any).pywebview.api.adaptive_threshold = adaptiveMock

    const wrapper = mount(ImageModule, { attachTo: document.body })
    await new Promise(r => setTimeout(r, 50))
    await nextTick()

    await wrapper.findAll('.fn-btn').find(b => b.text().includes('自适应阈值化'))!.trigger('click')
    await nextTick()
    await wrapper.find('.exec-btn').trigger('click')
    await flushPromises()

    // 挂载后自动选中第一张图 a.png，建议文件名 a_adaptive.png 随透传
    expect(adaptiveMock).toHaveBeenCalledWith('1', 'mean_c', 'binary', 255, 11, 2, 'a_adaptive.png')
  })

  it('点击吸取下界后出现提示', async () => {
    const wrapper = mount(ImageModule, { attachTo: document.body })
    await new Promise(r => setTimeout(r, 50))
    await nextTick()

    await wrapper.findAll('.fn-btn').find(b => b.text().includes('二值化'))!.trigger('click')
    await nextTick()
    await wrapper.findAll('button').find(b => b.text().includes('吸取下界'))!.trigger('click')
    await nextTick()

    expect(wrapper.text()).toContain('点击图片吸取下界颜色')
  })
})

describe('ImageModule - 二值化实时预览', () => {
  it('进入二值化模式显示预览 canvas', async () => {
    const wrapper = mount(ImageModule, { attachTo: document.body })
    await new Promise(r => setTimeout(r, 50))
    await nextTick()

    expect(wrapper.find('.binary-preview').exists()).toBe(false)

    await wrapper.findAll('.fn-btn').find(b => b.text().includes('二值化'))!.trigger('click')
    await nextTick()
    await nextTick() // watch(activeFn) → nextTick(applyBinaryPreview)

    expect(wrapper.find('.binary-preview').exists()).toBe(true)
  })

  it('离开二值化模式隐藏预览 canvas', async () => {
    const wrapper = mount(ImageModule, { attachTo: document.body })
    await new Promise(r => setTimeout(r, 50))
    await nextTick()

    await wrapper.findAll('.fn-btn').find(b => b.text().includes('二值化'))!.trigger('click')
    await nextTick()
    await nextTick()
    expect(wrapper.find('.binary-preview').exists()).toBe(true)

    await wrapper.findAll('.fn-btn').find(b => b.text().includes('阈值化'))!.trigger('click')
    await nextTick()

    expect(wrapper.find('.binary-preview').exists()).toBe(false)
  })
})

describe('ImageModule - 色差二值化', () => {
  it('按钮存在，点击后显示颜色/容差参数与吸取按钮', async () => {
    const wrapper = mount(ImageModule, { attachTo: document.body })
    await new Promise(r => setTimeout(r, 50))
    await nextTick()

    const intervalBtn = wrapper.findAll('.fn-btn').find(b => b.text().includes('色差二值化'))!
    expect(intervalBtn).toBeDefined()
    await intervalBtn.trigger('click')
    await nextTick()

    expect(wrapper.text()).toContain('中心颜色')
    expect(wrapper.text()).toContain('容差')
    expect(wrapper.text()).toContain('吸取中心色')
    expect(wrapper.text()).toContain('以中心颜色')
  })

  it('色差二值化模式显示实时预览 canvas，离开隐藏', async () => {
    const wrapper = mount(ImageModule, { attachTo: document.body })
    await new Promise(r => setTimeout(r, 50))
    await nextTick()

    await wrapper.findAll('.fn-btn').find(b => b.text().includes('色差二值化'))!.trigger('click')
    await nextTick()
    await nextTick()
    expect(wrapper.find('.binary-preview').exists()).toBe(true)

    await wrapper.findAll('.fn-btn').find(b => b.text().includes('阈值化'))!.trigger('click')
    await nextTick()
    expect(wrapper.find('.binary-preview').exists()).toBe(false)
  })

  it('执行：向 interval_image 透传中心色与容差', async () => {
    const intervalMock = vi.fn().mockResolvedValue({ success: true })
    ;(window as any).pywebview.api.interval_image = intervalMock

    const wrapper = mount(ImageModule, { attachTo: document.body })
    await new Promise(r => setTimeout(r, 50))
    await nextTick()

    await wrapper.findAll('.fn-btn').find(b => b.text().includes('色差二值化'))!.trigger('click')
    await nextTick()
    await wrapper.find('.exec-btn').trigger('click')
    await flushPromises()

    expect(intervalMock).toHaveBeenCalledWith('1', '#888888', 16, 'a_interval.png')
  })
})
