import type { TopoNode } from './types'

const networkFunctions: Record<string, string> = {
  SMF: '会话管理网元', AMF: '接入与移动性管理网元', UPF: '用户面网元',
  AUSF: '鉴权服务网元', NRF: '网络功能注册网元', MME: '移动性管理网元',
  UDM: '统一数据管理网元', PCF: '策略控制网元', UDR: '统一数据存储网元',
  UE: '用户终端', GNB: '5G基站', BBU: '基带处理单元',
}

export function deviceName(node: TopoNode) {
  const name = node.name === node.canonical_name && node.raw_name ? node.raw_name : node.name
  const abbreviation = name?.replace(/(?:网元|实例)$/u, '').trim() || ''
  const role = networkFunctions[abbreviation.toUpperCase()]
  return role ? `${role}（${abbreviation}）` : name
}
