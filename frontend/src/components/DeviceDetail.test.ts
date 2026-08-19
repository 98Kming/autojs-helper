import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { mount, flushPromises } from '@vue/test-utils'
import { ElMessage, ElMessageBox } from 'element-plus'
import DeviceDetail from './DeviceDetail.vue'
import type { DeviceInfo } from '@/types/device'

// 用 Partial<DeviceInfo> 而非 Record<string, unknown>：
// 后者会把 status 拓宽成 string，无法赋给 DeviceInfo.status（DeviceStatus）
function makeDevice(overrides: Partial<DeviceInfo> = {}): DeviceInfo {
  return {
    id: 'dev1', name: 'dev1', ip: '1.1.1.1', port: 9319, status: 'online',
    latency: null, resolution: null, autojsVersion: null, onlineDuration: null,
    reconnectRetry: 0, reconnectMax: 10, autoReconnect: true, selected: false,
    ...overrides,
  }
}

describe('DeviceDetail - 传输文件', () => {
  beforeEach(() => {
    ;(window as any).pywebview = {
      api: {
        upload_files: vi.fn().mockResolvedValue({
          success: true, cancelled: false, reason: null,
          results: [{ name: 'a.js', size: 10, path: '/sdcard/Download/a.js', error: null }],
        }),
        get_remembered_path: vi.fn().mockResolvedValue({ key: '', value: null }),
        set_remembered_path: vi.fn().mockResolvedValue({ success: true }),
      },
    }
  })

  afterEach(() => {
    vi.restoreAllMocks()
  })

  function findUploadBtn(wrapper: ReturnType<typeof mount>) {
    return wrapper.findAll('button').find(b => b.text().includes('传输文件'))
  }

  it('在线设备显示「传输文件」按钮', () => {
    const wrapper = mount(DeviceDetail, { props: { device: makeDevice() } })
    expect(findUploadBtn(wrapper)).toBeDefined()
  })

  it('离线设备不显示「传输文件」按钮', () => {
    const wrapper = mount(DeviceDetail, { props: { device: makeDevice({ status: 'offline' }) } })
    expect(findUploadBtn(wrapper)).toBeUndefined()
  })

  it('点击后输入目录并调用 upload_files，参数透传', async () => {
    const promptSpy = vi.spyOn(ElMessageBox, 'prompt')
      .mockResolvedValue({ value: '/sdcard/Download' } as any)
    const uploadMock = (window as any).pywebview.api.upload_files

    const wrapper = mount(DeviceDetail, { props: { device: makeDevice() } })
    await findUploadBtn(wrapper)!.trigger('click')
    await flushPromises()

    expect(promptSpy).toHaveBeenCalled()
    expect(uploadMock).toHaveBeenCalledWith('dev1', '/sdcard/Download')
  })

  it('全部成功时 ElMessage.success 提示数量', async () => {
    vi.spyOn(ElMessageBox, 'prompt').mockResolvedValue({ value: '/sdcard/Download' } as any)
    const successSpy = vi.spyOn(ElMessage, 'success')

    const wrapper = mount(DeviceDetail, { props: { device: makeDevice() } })
    await findUploadBtn(wrapper)!.trigger('click')
    await flushPromises()

    expect(successSpy).toHaveBeenCalledWith(expect.stringContaining('已传输 1 个文件'))
  })

  it('部分失败时 ElMessage.warning 提示成功/失败数量并逐条报错', async () => {
    vi.spyOn(ElMessageBox, 'prompt').mockResolvedValue({ value: '/sdcard/Download' } as any)
    ;(window as any).pywebview.api.upload_files = vi.fn().mockResolvedValue({
      success: false, cancelled: false, reason: null,
      results: [
        { name: 'a.js', size: 10, path: '/sdcard/Download/a.js', error: null },
        { name: 'b.js', size: 20, path: null, error: '创建目录失败' },
      ],
    })
    const warningSpy = vi.spyOn(ElMessage, 'warning')
    const errorSpy = vi.spyOn(ElMessage, 'error')

    const wrapper = mount(DeviceDetail, { props: { device: makeDevice() } })
    await findUploadBtn(wrapper)!.trigger('click')
    await flushPromises()

    expect(warningSpy).toHaveBeenCalledWith(expect.stringContaining('成功 1 个，失败 1 个'))
    expect(errorSpy).toHaveBeenCalledWith('b.js: 创建目录失败')
  })

  it('取消文件选择（cancelled）时静默返回', async () => {
    vi.spyOn(ElMessageBox, 'prompt').mockResolvedValue({ value: '/sdcard/Download' } as any)
    ;(window as any).pywebview.api.upload_files = vi.fn().mockResolvedValue({
      success: false, cancelled: true, reason: null, results: [],
    })
    const successSpy = vi.spyOn(ElMessage, 'success')
    const warningSpy = vi.spyOn(ElMessage, 'warning')

    const wrapper = mount(DeviceDetail, { props: { device: makeDevice() } })
    await findUploadBtn(wrapper)!.trigger('click')
    await flushPromises()

    expect(successSpy).not.toHaveBeenCalled()
    expect(warningSpy).not.toHaveBeenCalled()
  })

  it('用户取消目录输入弹窗时静默返回', async () => {
    const uploadMock = (window as any).pywebview.api.upload_files
    vi.spyOn(ElMessageBox, 'prompt').mockRejectedValue('cancel')

    const wrapper = mount(DeviceDetail, { props: { device: makeDevice() } })
    await findUploadBtn(wrapper)!.trigger('click')
    await flushPromises()

    expect(uploadMock).not.toHaveBeenCalled()
  })

  it('目录不以 / 开头时提示警告且不调用 upload_files', async () => {
    vi.spyOn(ElMessageBox, 'prompt').mockResolvedValue({ value: 'sdcard' } as any)
    const uploadMock = (window as any).pywebview.api.upload_files
    const warningSpy = vi.spyOn(ElMessage, 'warning')

    const wrapper = mount(DeviceDetail, { props: { device: makeDevice() } })
    await findUploadBtn(wrapper)!.trigger('click')
    await flushPromises()

    expect(warningSpy).toHaveBeenCalledWith(expect.stringContaining('绝对路径'))
    expect(uploadMock).not.toHaveBeenCalled()
  })

  it('upload_files 抛异常时 ElMessage.error 提示传输失败', async () => {
    vi.spyOn(ElMessageBox, 'prompt').mockResolvedValue({ value: '/sdcard/Download' } as any)
    ;(window as any).pywebview.api.upload_files = vi.fn().mockRejectedValue(new Error('设备不在线或不存在'))
    const errorSpy = vi.spyOn(ElMessage, 'error')

    const wrapper = mount(DeviceDetail, { props: { device: makeDevice() } })
    await findUploadBtn(wrapper)!.trigger('click')
    await flushPromises()

    expect(errorSpy).toHaveBeenCalledWith(expect.stringContaining('传输失败'))
  })

  it('返回 reason 时 ElMessage.error 提示原因且不统计结果', async () => {
    vi.spyOn(ElMessageBox, 'prompt').mockResolvedValue({ value: '/sdcard/Download' } as any)
    ;(window as any).pywebview.api.upload_files = vi.fn().mockResolvedValue({
      success: false, cancelled: false, reason: '目标目录不能为空', results: [],
    })
    const errorSpy = vi.spyOn(ElMessage, 'error')
    const successSpy = vi.spyOn(ElMessage, 'success')

    const wrapper = mount(DeviceDetail, { props: { device: makeDevice() } })
    await findUploadBtn(wrapper)!.trigger('click')
    await flushPromises()

    expect(errorSpy).toHaveBeenCalledWith('目标目录不能为空')
    expect(successSpy).not.toHaveBeenCalled()
  })

  it('prompt 默认值使用 get_remembered_path 返回的目录', async () => {
    ;(window as any).pywebview.api.get_remembered_path = vi.fn()
      .mockResolvedValue({ key: 'upload-target-dir', value: '/sdcard/AutoJS6' })
    const promptSpy = vi.spyOn(ElMessageBox, 'prompt')
      .mockResolvedValue({ value: '/sdcard/AutoJS6' } as any)

    const wrapper = mount(DeviceDetail, { props: { device: makeDevice() } })
    await findUploadBtn(wrapper)!.trigger('click')
    await flushPromises()

    expect(promptSpy).toHaveBeenCalledWith(
      expect.any(String), expect.any(String),
      expect.objectContaining({ inputValue: '/sdcard/AutoJS6' })
    )
  })

  it('get_remembered_path 无值时 prompt 默认 /sdcard/Download', async () => {
    const promptSpy = vi.spyOn(ElMessageBox, 'prompt')
      .mockResolvedValue({ value: '/sdcard/Download' } as any)

    const wrapper = mount(DeviceDetail, { props: { device: makeDevice() } })
    await findUploadBtn(wrapper)!.trigger('click')
    await flushPromises()

    expect(promptSpy).toHaveBeenCalledWith(
      expect.any(String), expect.any(String),
      expect.objectContaining({ inputValue: '/sdcard/Download' })
    )
  })

  it('确认目录后调用 set_remembered_path', async () => {
    vi.spyOn(ElMessageBox, 'prompt').mockResolvedValue({ value: '/sdcard/test' } as any)
    const setMock = (window as any).pywebview.api.set_remembered_path

    const wrapper = mount(DeviceDetail, { props: { device: makeDevice() } })
    await findUploadBtn(wrapper)!.trigger('click')
    await flushPromises()

    expect(setMock).toHaveBeenCalledWith('upload-target-dir', '/sdcard/test')
  })

  it('非法目录不调用 set_remembered_path', async () => {
    vi.spyOn(ElMessageBox, 'prompt').mockResolvedValue({ value: 'sdcard' } as any)
    const setMock = (window as any).pywebview.api.set_remembered_path

    const wrapper = mount(DeviceDetail, { props: { device: makeDevice() } })
    await findUploadBtn(wrapper)!.trigger('click')
    await flushPromises()

    expect(setMock).not.toHaveBeenCalled()
  })

  it('get_remembered_path 失败时 prompt 用默认目录', async () => {
    ;(window as any).pywebview.api.get_remembered_path = vi.fn().mockRejectedValue(new Error('db error'))
    const promptSpy = vi.spyOn(ElMessageBox, 'prompt')
      .mockResolvedValue({ value: '/sdcard/Download' } as any)

    const wrapper = mount(DeviceDetail, { props: { device: makeDevice() } })
    await findUploadBtn(wrapper)!.trigger('click')
    await flushPromises()

    expect(promptSpy).toHaveBeenCalledWith(
      expect.any(String), expect.any(String),
      expect.objectContaining({ inputValue: '/sdcard/Download' })
    )
  })

  it('set_remembered_path 失败不阻塞上传', async () => {
    vi.spyOn(ElMessageBox, 'prompt').mockResolvedValue({ value: '/sdcard/test' } as any)
    ;(window as any).pywebview.api.set_remembered_path = vi.fn().mockRejectedValue(new Error('db error'))
    const uploadMock = (window as any).pywebview.api.upload_files

    const wrapper = mount(DeviceDetail, { props: { device: makeDevice() } })
    await findUploadBtn(wrapper)!.trigger('click')
    await flushPromises()

    expect(uploadMock).toHaveBeenCalledWith('dev1', '/sdcard/test')
  })
})
