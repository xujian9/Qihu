import { Brain, CalendarDays, GitBranch, HeartHandshake, Network, Shield } from 'lucide-vue-next'

const icons = new Map([
  ['coordinator', GitBranch], ['companion', HeartHandshake], ['cognition', Brain],
  ['care', CalendarDays], ['safety', Shield],
])

export function agentIcon(id: string) {
  return icons.get(id) || Network
}
