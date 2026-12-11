import { useSyncExternalStore, type SetStateAction } from 'react'
import { api } from './api'
import type { GenerateResult } from './types'
import presets from './referenceScenarios.json'

// 任务与草稿独立于路由组件，切换页面不终止轮询或丢弃结果。
let state = {
  desc: presets[0].description, business: 'drill', scene: 'auto',
  loading: false, stage: '', elapsed: 0, error: '', sampleKey: '',
  result: null as GenerateResult | null, saveName: '', tab: 'topo', selected: null as string | null,
}
const listeners = new Set<() => void>()
let revision = 0
let timer: ReturnType<typeof setInterval> | undefined
let wake: (() => void) | undefined

function patch(values: Partial<typeof state>) {
  state = { ...state, ...values }
  listeners.forEach((listener) => listener())
}

function set<K extends keyof typeof state>(key: K, value: SetStateAction<(typeof state)[K]>) {
  patch({ [key]: typeof value === 'function' ? (value as (old: (typeof state)[K]) => (typeof state)[K])(state[key]) : value })
}

export function useTopologyGeneration() {
  return { ...useSyncExternalStore((listener) => { listeners.add(listener); return () => { listeners.delete(listener) } }, () => state),
    set, generate, stop,
  }
}

function stop() {
  if (!state.loading) return
  ++revision // 已提交的后端任务无法由现有接口取消；禁止迟到的响应更新新任务。
  clearInterval(timer)
  wake?.()
  patch({ loading: false, stage: '已停止等待本次生成；后端任务可能仍在运行。' })
}

async function generate() {
  if (state.loading || !state.desc.trim()) return
  const token = ++revision
  const { desc, business, scene } = state
  const started = Date.now()
  patch({ loading: true, result: null, error: '', elapsed: 0, stage: '提交生成任务…', selected: null })
  timer = setInterval(() => patch({ elapsed: Math.floor((Date.now() - started) / 1000) }), 1000)
  try {
    const preset = presets.find((item) => item.description === desc.trim())
    let job = await api.startGeneration({ description: desc, industry: 'mobile', business, scene, name: preset?.name })
    while (token === revision && (job.status === 'queued' || job.status === 'running')) {
      patch({ stage: job.status === 'queued' ? '等待模型处理…' : `${job.stage === 'repairing' ? '正在修复并校验结果' : 'AI 正在抽取实体与关系'} · 已接收 ${job.characters.toLocaleString()} 字符` })
      await new Promise<void>((resolve) => {
        const timeout = setTimeout(() => { wake = undefined; resolve() }, 1500)
        wake = () => { clearTimeout(timeout); wake = undefined; resolve() }
      })
      if (token !== revision) return
      job = await api.generationJob(job.id)
    }
    if (token !== revision) return
    if (job.status === 'failed' || !job.result) throw new Error(job.error || '生成失败')
    patch({ result: job.result, saveName: job.result.scenario.name, tab: 'topo', selected: null, stage: '' })
  } catch (error) {
    if (token === revision) patch({ error: error instanceof Error ? error.message : '生成失败，请检查后端服务', stage: '' })
  } finally {
    if (token === revision) { clearInterval(timer); patch({ loading: false }) }
  }
}
