const assert = require('node:assert/strict')
const React = require('react')
const { act, create } = require('react-test-renderer')
const deferred = () => {
  let resolve, reject
  const promise = new Promise((yes, no) => { resolve = yes; reject = no })
  return { promise, resolve, reject }
}
const pause = () => new Promise((resolve) => setTimeout(resolve, 1600))
const job = (id, status = 'running', result = null) => ({ id, status, stage: 'extracting', characters: 123, result, error: '' })
const result = { scenario: { name: '生成结果', nodes: [], links: [], zones: [] }, generator: 'llm' }

async function main() {
  const { createServer } = await import('vite')
  const server = await createServer({ server: { middlewareMode: true, hmr: false }, appType: 'custom', logLevel: 'error' })
  let view, current
  try {
    const { api } = await server.ssrLoadModule('/src/lib/api.ts')
    const { useTopologyGeneration } = await server.ssrLoadModule('/src/lib/topologyGeneration.ts')
    function Page() { current = useTopologyGeneration(); return React.createElement('div', null, current.stage) }
    async function mount() { await act(async () => { view = create(React.createElement(Page)) }) }
    async function leave() { await act(async () => { view.unmount(); view = null }) }
    await mount()

    // 切换页面时提交和轮询都继续；返回后恢复输入、进度和完成结果，不重复提交。
    let starts = 0, polls = 0
    const submitted = deferred(), polled = deferred()
    api.startGeneration = () => { starts++; return submitted.promise }
    api.generationJob = (id) => { assert.equal(id, 'first'); polls++; return polled.promise }
    await act(async () => {
      current.set('desc', '我的需求')
      current.set('scene', 'communication_network_and_services')
      current.set('business', 'drill')
      void current.generate()
      void current.generate()
    })
    assert.equal(current.loading, true)
    assert.equal(starts, 1)
    await leave()
    submitted.resolve(job('first'))
    await act(pause)
    assert.equal(polls, 1)
    await mount()
    assert.equal(current.loading, true)
    assert.equal(current.desc, '我的需求')
    assert.equal(current.scene, 'communication_network_and_services')
    assert.ok(current.elapsed >= 1)
    await leave()
    polled.resolve(job('first', 'succeeded', result))
    await act(async () => {})
    await mount()
    assert.equal(current.loading, false)
    assert.equal(current.result, result)
    assert.equal(current.saveName, '生成结果')
    await act(async () => { current.set('result', (old) => ({ ...old, generator: 'edited' })); current.set('tab', 'code') })
    await leave()
    await mount()
    assert.equal(current.result.generator, 'edited')
    assert.equal(current.tab, 'code')

    // 提交尚未返回时停止，立即可发起新任务；旧响应不能恢复已停止的任务。
    const oldSubmit = deferred(), newSubmit = deferred()
    const submissions = [oldSubmit, newSubmit]
    api.startGeneration = () => submissions.shift().promise
    await act(async () => { void current.generate(); current.stop() })
    assert.equal(current.loading, false)
    assert.match(current.stage, /已停止等待/)
    await act(async () => { void current.generate(); oldSubmit.resolve(job('stopped-submit')) })
    assert.equal(current.loading, true)
    await act(async () => { newSubmit.resolve(job('second', 'succeeded', result)) })
    assert.equal(current.result, result)
    assert.equal(current.loading, false)

    // 轮询正在返回时停止后重试，旧错误与 finally 不得修改新任务。
    const oldPoll = deferred(), retry = deferred()
    api.startGeneration = async () => job('polling')
    api.generationJob = () => oldPoll.promise
    await act(async () => { void current.generate() })
    await act(pause)
    await act(async () => { current.stop() })
    api.startGeneration = () => retry.promise
    await act(async () => { void current.generate(); oldPoll.reject(new Error('旧请求错误')) })
    assert.equal(current.loading, true)
    assert.equal(current.error, '')
    await act(async () => { retry.resolve(job('retry', 'succeeded', result)) })
    assert.equal(current.loading, false)
    assert.equal(current.result, result)

    // 停止会清掉下一次轮询等待；离开后返回不自动恢复已停止的请求。
    polls = 0
    api.startGeneration = async () => job('waiting')
    api.generationJob = async () => { polls++; return job('waiting') }
    await act(async () => { void current.generate() })
    await act(async () => { current.stop() })
    await leave()
    await act(pause)
    await mount()
    assert.equal(polls, 0)
    assert.equal(current.loading, false)
    assert.match(current.stage, /后端任务可能仍在运行/)

    // 失败在页面外也保存并恢复，下一次生成可以成功。
    const failure = deferred()
    api.startGeneration = () => failure.promise
    await act(async () => { void current.generate() })
    await leave()
    failure.resolve({ ...job('failed', 'failed'), error: '模型暂不可用' })
    await act(async () => {})
    await mount()
    assert.equal(current.error, '模型暂不可用')
    assert.equal(current.loading, false)
    api.startGeneration = async () => job('done', 'succeeded', result)
    await act(async () => { await current.generate() })
    assert.equal(current.error, '')
    assert.equal(current.result, result)
    console.log('Generation checks passed: route return restores inputs/progress/results/edits, no duplicate start, stop during submit/poll/wait, retry ignores stale responses and errors, background failure recovery.')
  } finally {
    if (current) await act(async () => { current.stop() })
    if (view) await act(async () => { view.unmount() })
    await server.close()
  }
}
main().catch((error) => { console.error(error); process.exitCode = 1 })
