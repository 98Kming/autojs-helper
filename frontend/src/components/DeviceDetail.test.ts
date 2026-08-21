import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest'
import { nextTick } from 'vue'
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

// 按 key 返回记忆值：get_remembered_path 是通用 key-value 存储
function memoryMock(entries: Record<string, string | null>) {
  return vi.fn().mockImplementation((key: string) =>
    Promise.resolve({ key, value: entries[key] ?? null }))
}

describe('DeviceDetail - 传输文件', () => {
  beforeEach(() => {
    ;(window as any).pywebview = {
      api: {
        upload_files: vi.fn().mockResolvedValue({
          success: true, cancelled: false, reason: null,
          results: [{ name: 'a.js', size: 10, path: '/sdcard/Download/a.js', error: null }],
        }),
        get_remembered_path: memoryMock({}),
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

  function clickUpload(wrapper: ReturnType<typeof mount>) {
    return findUploadBtn(wrapper)!.trigger('click')
  }

  it('在线设备显示「传输文件」按钮', () => {
    const wrapper = mount(DeviceDetail, { props: { device: makeDevice() } })
    expect(findUploadBtn(wrapper)).toBeDefined()
  })

  it('离线设备不显示「传输文件」按钮', () => {
    const wrapper = mount(DeviceDetail, { props: { device: makeDevice({ status: 'offline' }) } })
    expect(findUploadBtn(wrapper)).toBeUndefined()
  })

  it('确认弹窗后调用 upload_files，透传目录与默认不覆盖', async () => {
    vi.spyOn(ElMessageBox, 'confirm').mockResolvedValue('confirm' as any)
    const uploadMock = (window as any).pywebview.api.upload_files

    const wrapper = mount(DeviceDetail, { props: { device: makeDevice() } })
    await clickUpload(wrapper)
    await flushPromises()

    expect(uploadMock).toHaveBeenCalledWith('dev1', '/sdcard/Download', false)
  })

  it('全部成功时 ElMessage.success 提示数量', async () => {
    vi.spyOn(ElMessageBox, 'confirm').mockResolvedValue('confirm' as any)
    const successSpy = vi.spyOn(ElMessage, 'success')

    const wrapper = mount(DeviceDetail, { props: { device: makeDevice() } })
    await clickUpload(wrapper)
    await flushPromises()

    expect(successSpy).toHaveBeenCalledWith(expect.stringContaining('已传输 1 个文件'))
  })

  it('部分失败时 ElMessage.warning 提示成功/失败数量并逐条报错', async () => {
    vi.spyOn(ElMessageBox, 'confirm').mockResolvedValue('confirm' as any)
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
    await clickUpload(wrapper)
    await flushPromises()

    expect(warningSpy).toHaveBeenCalledWith(expect.stringContaining('成功 1 个，失败 1 个'))
    expect(errorSpy).toHaveBeenCalledWith('b.js: 创建目录失败')
  })

  it('取消文件选择（cancelled）时静默返回', async () => {
    vi.spyOn(ElMessageBox, 'confirm').mockResolvedValue('confirm' as any)
    ;(window as any).pywebview.api.upload_files = vi.fn().mockResolvedValue({
      success: false, cancelled: true, reason: null, results: [],
    })
    const successSpy = vi.spyOn(ElMessage, 'success')
    const warningSpy = vi.spyOn(ElMessage, 'warning')

    const wrapper = mount(DeviceDetail, { props: { device: makeDevice() } })
    await clickUpload(wrapper)
    await flushPromises()

    expect(successSpy).not.toHaveBeenCalled()
    expect(warningSpy).not.toHaveBeenCalled()
  })

  it('用户取消弹窗时静默返回且不写回记忆', async () => {
    vi.spyOn(ElMessageBox, 'confirm').mockRejectedValue('cancel')
    const uploadMock = (window as any).pywebview.api.upload_files
    const setMock = (window as any).pywebview.api.set_remembered_path

    const wrapper = mount(DeviceDetail, { props: { device: makeDevice() } })
    await clickUpload(wrapper)
    await flushPromises()

    expect(uploadMock).not.toHaveBeenCalled()
    expect(setMock).not.toHaveBeenCalled()
  })

  it('目录不以 / 开头时提示警告且不调用 upload_files', async () => {
    vi.spyOn(ElMessageBox, 'confirm').mockResolvedValue('confirm' as any)
    ;(window as any).pywebview.api.get_remembered_path = memoryMock({ 'upload-target-dir': 'sdcard' })
    const uploadMock = (window as any).pywebview.api.upload_files
    const warningSpy = vi.spyOn(ElMessage, 'warning')

    const wrapper = mount(DeviceDetail, { props: { device: makeDevice() } })
    await clickUpload(wrapper)
    await flushPromises()

    expect(warningSpy).toHaveBeenCalledWith(expect.stringContaining('绝对路径'))
    expect(uploadMock).not.toHaveBeenCalled()
  })

  it('upload_files 抛异常时 ElMessage.error 提示传输失败', async () => {
    vi.spyOn(ElMessageBox, 'confirm').mockResolvedValue('confirm' as any)
    ;(window as any).pywebview.api.upload_files = vi.fn().mockRejectedValue(new Error('设备不在线或不存在'))
    const errorSpy = vi.spyOn(ElMessage, 'error')

    const wrapper = mount(DeviceDetail, { props: { device: makeDevice() } })
    await clickUpload(wrapper)
    await flushPromises()

    expect(errorSpy).toHaveBeenCalledWith(expect.stringContaining('传输失败'))
  })

  it('返回 reason 时 ElMessage.error 提示原因且不统计结果', async () => {
    vi.spyOn(ElMessageBox, 'confirm').mockResolvedValue('confirm' as any)
    ;(window as any).pywebview.api.upload_files = vi.fn().mockResolvedValue({
      success: false, cancelled: false, reason: '目标目录不能为空', results: [],
    })
    const errorSpy = vi.spyOn(ElMessage, 'error')
    const successSpy = vi.spyOn(ElMessage, 'success')

    const wrapper = mount(DeviceDetail, { props: { device: makeDevice() } })
    await clickUpload(wrapper)
    await flushPromises()

    expect(errorSpy).toHaveBeenCalledWith('目标目录不能为空')
    expect(successSpy).not.toHaveBeenCalled()
  })

  it('记忆目录作为默认值透传', async () => {
    vi.spyOn(ElMessageBox, 'confirm').mockResolvedValue('confirm' as any)
    ;(window as any).pywebview.api.get_remembered_path = memoryMock({ 'upload-target-dir': '/sdcard/AutoJS6' })
    const uploadMock = (window as any).pywebview.api.upload_files

    const wrapper = mount(DeviceDetail, { props: { device: makeDevice() } })
    await clickUpload(wrapper)
    await flushPromises()

    expect(uploadMock).toHaveBeenCalledWith('dev1', '/sdcard/AutoJS6', false)
  })

  it('确认后写回目录记忆与覆盖选择', async () => {
    vi.spyOn(ElMessageBox, 'confirm').mockResolvedValue('confirm' as any)
    ;(window as any).pywebview.api.get_remembered_path = memoryMock({ 'upload-target-dir': '/sdcard/test' })
    const setMock = (window as any).pywebview.api.set_remembered_path

    const wrapper = mount(DeviceDetail, { props: { device: makeDevice() } })
    await clickUpload(wrapper)
    await flushPromises()

    expect(setMock).toHaveBeenCalledWith('upload-target-dir', '/sdcard/test')
    expect(setMock).toHaveBeenCalledWith('file-upload-overwrite', '0')
  })

  it('非法目录不调用 set_remembered_path', async () => {
    vi.spyOn(ElMessageBox, 'confirm').mockResolvedValue('confirm' as any)
    ;(window as any).pywebview.api.get_remembered_path = memoryMock({ 'upload-target-dir': 'sdcard' })
    const setMock = (window as any).pywebview.api.set_remembered_path

    const wrapper = mount(DeviceDetail, { props: { device: makeDevice() } })
    await clickUpload(wrapper)
    await flushPromises()

    expect(setMock).not.toHaveBeenCalled()
  })

  it('记忆覆盖=1 时透传 overwrite=true 并写回 1', async () => {
    vi.spyOn(ElMessageBox, 'confirm').mockResolvedValue('confirm' as any)
    ;(window as any).pywebview.api.get_remembered_path = memoryMock({
      'upload-target-dir': '/sdcard/test',
      'file-upload-overwrite': '1',
    })
    const uploadMock = (window as any).pywebview.api.upload_files
    const setMock = (window as any).pywebview.api.set_remembered_path

    const wrapper = mount(DeviceDetail, { props: { device: makeDevice() } })
    await clickUpload(wrapper)
    await flushPromises()

    expect(uploadMock).toHaveBeenCalledWith('dev1', '/sdcard/test', true)
    expect(setMock).toHaveBeenCalledWith('file-upload-overwrite', '1')
  })

  it('get_remembered_path 失败时用默认目录与默认不覆盖', async () => {
    vi.spyOn(ElMessageBox, 'confirm').mockResolvedValue('confirm' as any)
    ;(window as any).pywebview.api.get_remembered_path = vi.fn().mockRejectedValue(new Error('db error'))
    const uploadMock = (window as any).pywebview.api.upload_files

    const wrapper = mount(DeviceDetail, { props: { device: makeDevice() } })
    await clickUpload(wrapper)
    await flushPromises()

    expect(uploadMock).toHaveBeenCalledWith('dev1', '/sdcard/Download', false)
  })

  it('set_remembered_path 失败不阻塞上传', async () => {
    vi.spyOn(ElMessageBox, 'confirm').mockResolvedValue('confirm' as any)
    ;(window as any).pywebview.api.get_remembered_path = memoryMock({ 'upload-target-dir': '/sdcard/test' })
    ;(window as any).pywebview.api.set_remembered_path = vi.fn().mockRejectedValue(new Error('db error'))
    const uploadMock = (window as any).pywebview.api.upload_files

    const wrapper = mount(DeviceDetail, { props: { device: makeDevice() } })
    await clickUpload(wrapper)
    await flushPromises()

    expect(uploadMock).toHaveBeenCalledWith('dev1', '/sdcard/test', false)
  })

  it('真实弹窗交互：勾选「覆盖同名文件」后确认，透传 overwrite=true', async () => {
    // 不 mock ElMessageBox.confirm——让 MessageBox 真实挂载到 document.body，
    // 覆盖 VNode 内 checkbox 的 onChange 处理器链路（其余用例全部 mock 掉 confirm，该链路从未执行过）
    const uploadMock = (window as any).pywebview.api.upload_files

    const wrapper = mount(DeviceDetail, { props: { device: makeDevice() } })
    await clickUpload(wrapper)
    await flushPromises() // 等待记忆读取完成、MessageBox 同步挂载到 body

    const checkbox = document.querySelector('.el-message-box input[type="checkbox"]') as HTMLInputElement | null
    expect(checkbox).not.toBeNull()
    expect(checkbox!.checked).toBe(false) // 无记忆时默认不覆盖
    checkbox!.checked = true
    checkbox!.dispatchEvent(new Event('change', { bubbles: true }))

    const confirmBtn = document.querySelector('.el-message-box__btns .el-button--primary') as HTMLButtonElement | null
    expect(confirmBtn).not.toBeNull()
    expect(confirmBtn!.textContent).toContain('选择文件') // confirmButtonText 透传
    confirmBtn!.click()
    await nextTick() // 等待 MessageBox emit action 并 resolve confirm 的 Promise
    await flushPromises()

    expect(uploadMock).toHaveBeenCalledWith('dev1', '/sdcard/Download', true)

    // 清理弹窗 DOM：MessageBox 关闭后的移除依赖 rAF（jsdom 中约 2 帧后才执行），这里手动兜底
    document.querySelector('.el-message-box')?.remove()
    document.querySelector('.el-overlay')?.remove()
  })
})
