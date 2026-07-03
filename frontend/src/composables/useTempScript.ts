import type { Ref } from 'vue'
import { ref } from 'vue'

/** 模块级状态，跨组件生命周期保持临时脚本内容 */
const cachedContent: Ref<string | null> = ref(null)

export function useTempScript() {
  return { cachedContent }
}
