# 图片发送目标目录记忆 实现计划

> **面向 AI 代理的工作者：** 必需子技能：使用 superpowers:subagent-driven-development（推荐）或 superpowers:executing-plans 逐任务实现此计划。步骤使用复选框（`- [ ]`）语法来跟踪进度。
>
> 注意：按全局 CLAUDE.md 规则，每次 commit 前必须向用户展示变更摘要，获得确认后才提交。

**目标：** ImageModule 的"发送到设备"目标目录输入用 localStorage 记住，模式与 DeviceDetail 传输文件一致。

**架构：** 纯前端改动。`sendImagesToDevices` 的 prompt `inputValue` 从 `localStorage.getItem('autojs-helper:send-image-target-dir')` 读（无则 `/sdcard/AutoJS6/images`），`startsWith('/')` 校验通过后写回。

**技术栈：** Vue3 + vitest（前端）。

---

## 文件结构

| 文件 | 职责 | 操作 |
|---|---|---|
| `frontend/src/components/ImageModule.vue` | sendImagesToDevices 读/写 localStorage | 修改 |
| `frontend/src/components/ImageModule.test.ts` | 新增 3 个 localStorage 测试 | 修改 |

---

### 任务 1：图片发送目标目录 localStorage 记忆

**文件：**
- 修改：`frontend/src/components/ImageModule.vue`
- 测试：`frontend/src/components/ImageModule.test.ts`

- [ ] **步骤 1：编写失败的测试**

在 `frontend/src/components/ImageModule.test.ts` 的 `describe('ImageModule - 发送到设备')` 内追加 3 个测试（该 describe 已有 `afterEach(vi.restoreAllMocks())`）：

```ts
  it('prompt 默认值使用 localStorage 中上次的目录', async () => {
    localStorage.setItem('autojs-helper:send-image-target-dir', '/sdcard/mem')
    const promptSpy = vi.spyOn(ElMessageBox, 'prompt')
      .mockResolvedValue({ value: '/sdcard/mem' } as any)
    useDevices().devices.value = [{
      id: 'dev1', name: 'dev1', ip: '1.1.1.1', port: 9319, status: 'online',
      latency: null, resolution: null, autojsVersion: null, onlineDuration: null,
      reconnectRetry: 0, reconnectMax: 10, autoReconnect: true, selected: true,
    }]

    const wrapper = mount(ImageModule, { attachTo: document.body })
    await new Promise(r => setTimeout(r, 50))
    await nextTick()
    const table = wrapper.findComponent({ ref: 'tableRef' })
    await table.vm.$emit('selection-change', [{ id: '1', name: 'a.png' }])
    await nextTick()

    const sendBtn = wrapper.findAll('button').find(b => b.text().includes('发送到设备'))!
    await sendBtn.trigger('click')
    await flushPromises()

    expect(promptSpy).toHaveBeenCalledWith(
      expect.any(String), expect.any(String),
      expect.objectContaining({ inputValue: '/sdcard/mem' })
    )
  })

  it('无 localStorage 值时 prompt 默认 /sdcard/AutoJS6/images', async () => {
    localStorage.removeItem('autojs-helper:send-image-target-dir')
    const promptSpy = vi.spyOn(ElMessageBox, 'prompt')
      .mockResolvedValue({ value: '/sdcard/AutoJS6/images' } as any)
    useDevices().devices.value = [{
      id: 'dev1', name: 'dev1', ip: '1.1.1.1', port: 9319, status: 'online',
      latency: null, resolution: null, autojsVersion: null, onlineDuration: null,
      reconnectRetry: 0, reconnectMax: 10, autoReconnect: true, selected: true,
    }]

    const wrapper = mount(ImageModule, { attachTo: document.body })
    await new Promise(r => setTimeout(r, 50))
    await nextTick()
    const table = wrapper.findComponent({ ref: 'tableRef' })
    await table.vm.$emit('selection-change', [{ id: '1', name: 'a.png' }])
    await nextTick()

    const sendBtn = wrapper.findAll('button').find(b => b.text().includes('发送到设备'))!
    await sendBtn.trigger('click')
    await flushPromises()

    expect(promptSpy).toHaveBeenCalledWith(
      expect.any(String), expect.any(String),
      expect.objectContaining({ inputValue: '/sdcard/AutoJS6/images' })
    )
  })

  it('确认目录后写回 localStorage', async () => {
    localStorage.removeItem('autojs-helper:send-image-target-dir')
    vi.spyOn(ElMessageBox, 'prompt').mockResolvedValue({ value: '/sdcard/test' } as any)
    useDevices().devices.value = [{
      id: 'dev1', name: 'dev1', ip: '1.1.1.1', port: 9319, status: 'online',
      latency: null, resolution: null, autojsVersion: null, onlineDuration: null,
      reconnectRetry: 0, reconnectMax: 10, autoReconnect: true, selected: true,
    }]

    const wrapper = mount(ImageModule, { attachTo: document.body })
    await new Promise(r => setTimeout(r, 50))
    await nextTick()
    const table = wrapper.findComponent({ ref: 'tableRef' })
    await table.vm.$emit('selection-change', [{ id: '1', name: 'a.png' }])
    await nextTick()

    const sendBtn = wrapper.findAll('button').find(b => b.text().includes('发送到设备'))!
    await sendBtn.trigger('click')
    await flushPromises()

    expect(localStorage.getItem('autojs-helper:send-image-target-dir')).toBe('/sdcard/test')
  })
```

（参考该 describe 现有测试"批量发送：勾选设备后向 send_image_to_device 透传参数并汇总提示"的 setup 模式；`ElMessageBox`、`flushPromises`、`nextTick`、`useDevices` 均已在文件头部导入）

- [ ] **步骤 2：运行测试验证失败**

运行：`cd frontend && npx vitest run src/components/ImageModule.test.ts`
预期：FAIL（inputValue 断言与写回断言失败——实现未读写 localStorage）

- [ ] **步骤 3：编写实现代码**

修改 `frontend/src/components/ImageModule.vue` 的 `sendImagesToDevices`（约 1240 行附近）：

① 函数开头的 `let targetDir = '/sdcard/AutoJS6/images'` 改为：

```ts
  let targetDir = localStorage.getItem('autojs-helper:send-image-target-dir') || '/sdcard/AutoJS6/images'
```

② `if (!targetDir.startsWith('/'))` 校验分支之后加写回：

```ts
  localStorage.setItem('autojs-helper:send-image-target-dir', targetDir)
```

- [ ] **步骤 4：运行测试验证通过**

运行：`cd frontend && npx vitest run src/components/ImageModule.test.ts`
预期：PASS（原测试 + 3 个新测试全过）

- [ ] **步骤 5：类型检查**

运行：`cd frontend && npx vue-tsc --noEmit`
预期：无报错

- [ ] **步骤 6：Commit**

```bash
git add frontend/src/components/ImageModule.vue frontend/src/components/ImageModule.test.ts
git commit -m "feat: 图片发送到设备记住上次目标目录（localStorage）"
```

（提交前先向用户展示变更摘要并确认）

---

### 任务 2：全量验证

- [ ] **步骤 1：前端全量测试**

运行：`cd frontend && npx vitest run`
预期：全部 PASS（85 + 3 = 88）

- [ ] **步骤 2：后端全量测试（确认未受影响）**

运行：`python -m pytest tests/ -q`
预期：全部 PASS（193）

- [ ] **步骤 3：Commit（如有调整）**

若发现问题并修复，修复后走一遍相关测试并 commit。

---

## 自检记录

- **规格覆盖度：** 设计文档节 3（图片发送目标目录）→ 任务 1；测试节 ImageModule 部分 → 任务 1 步骤 1；不做的事（import_images 对话框不记忆）→ 未触碰。
- **占位符扫描：** 无。
- **类型一致性：** localStorage key `autojs-helper:send-image-target-dir` 在实现、3 个测试间一致；与传输文件 key（`upload-target-dir`）区分。
