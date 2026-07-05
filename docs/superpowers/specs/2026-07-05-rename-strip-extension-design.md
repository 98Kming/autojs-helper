# 重命名输入框不再展示后缀

## 背景

当前图片重命名时，`ElMessageBox.prompt` 将完整的文件名（含后缀，如 `screenshot.png`）填入输入框。
用户在输入框内可以修改后缀，虽然前端和后端均有校验拦截，但体验不好——展示了不允许修改的内容，还让用户多一次驳回。

## 目标

重命名输入框只展示文件主干名（不含后缀），用户确认后自动拼接原后缀提交。

## 改动范围

| 文件 | 函数 | 改动量 |
|------|------|--------|
| `frontend/src/components/ImageModule.vue` | `ctxRename()` | ~5 行 |

后端 `ImageAPI.rename_image()` 无需改动，`pywebview.d.ts` 类型声明无需改动。

## 具体设计

### 提取主干名

```typescript
const ext = row.name.replace(/.*\./, '')      // 原后缀，保持
const stem = row.name.replace(/\.\w+$/, '')   // 文件主干名
```

### 输入框配置

| 字段 | 原值 | 新值 |
|------|------|------|
| `inputValue` | `row.name` | `stem` |
| `inputPlaceholder` | `请输入文件名` | `文件名（无需输入后缀）` |
| `inputPattern` | 校验后缀的正则 | 移除 |
| `inputErrorMessage` | `扩展名不可修改` | 移除 |
| `beforeClose` | 校验扩展名未变 | 移除整个块 |

### 提交逻辑

```typescript
const newName = newStem + '.' + ext
// 调用后端 api.rename_image(row.id, newName)
```

### 边界情况

| 场景 | 行为 |
|------|------|
| 文件无后缀 | `ext = ""`，`stem = row.name`，提交时不拼接多余点号 |
| 文件多点点（如 `my.screenshot.v2.png`） | `ext = "png"`，`stem = "my.screenshot.v2"` |
| 用户输入空 | `ElMessageBox` 内置拦截 |
| 用户输入原名 | `newName !== row.name` 判断跳过 |
| 文件已被删除 | 后端返回错误，前端已有处理 |

## 不变的部分

- 后端 `rename_image` 二次校验扩展名一致性
- 右键菜单触发位置和关闭逻辑
- `refreshImageList()` 刷新流程
- API 类型声明

## 测试策略

- 调用层测试覆盖：通过 `_RootAPI` 验证后端 `rename_image` 的扩展名校验
- 前端逻辑靠手动验证，无需自动化测试
