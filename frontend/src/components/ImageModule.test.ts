import { describe, it, expect, vi, beforeEach } from 'vitest'
import { mount } from '@vue/test-utils'
import { nextTick } from 'vue'
import ImageModule from './ImageModule.vue'

beforeEach(() => {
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
      binary_image: vi.fn(),
      save_image: vi.fn().mockResolvedValue({ success: true }),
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
