import { PageHeader } from '@/components/common/PageHeader'
import { Card, CardBody, CardHeader } from '@/components/common/Card'
import { Notice } from '@/components/common/Misc'
import { Badge, StatusBadge } from '@/components/common/Badge'
import { DataTable } from '@/components/tables/DataTable'
import { PipelineFlow } from '@/components/ai-intelligence/PipelineFlow'
import { MECHANISMS, MODEL_GROUPS, PIPELINE } from '@/config/mechanisms'
import { api } from '@/services/api'
import { useResource } from '@/hooks/useResource'
import { fmtDate } from '@/utils/format'

export default function AIModels() {
  const mech = useResource(() => api.mechanismStatus())
  const rows = MODEL_GROUPS.flatMap(g => g.models.map(m => ({ id: `${g.layer}-${m}`, layer: g.layer, task: g.task, model: m })))
  const statusFor = (layer: string, model: string) => mech.data?.find(s => s.models?.includes(model) && (MECHANISMS.find(d => d.id === s.id)?.candidates.includes(model)))
  return (
    <>
      <PageHeader title="AI Models & Processing" subtitle="The processing architecture and candidate technologies. Nothing is shown as deployed or connected unless the backend reports it." />
      <Card><CardHeader title="Processing pipeline" /><CardBody><PipelineFlow steps={PIPELINE} /></CardBody></Card>
      <div className="mt-4"><Notice>Models listed below are candidate technologies. “Not connected” means the backend has not reported that model as integrated.</Notice></div>
      <Card className="mt-4"><CardHeader title="Model registry" subtitle="Add a model: extend config/mechanisms.ts and report it from GET /api/mechanisms/status" />
        <DataTable rows={rows} rowKey={r => r.id} pageSize={12} columns={[
          { key: 'layer', header: 'Processing layer', sortValue: r => r.layer, render: r => <span className="font-medium text-ink">{r.layer}</span> },
          { key: 'model', header: 'Model / technology', sortValue: r => r.model }, { key: 'task', header: 'Assigned task' },
          { key: 'cat', header: 'Category', render: r => <Badge>Candidate</Badge> },
          { key: 'int', header: 'Integration', render: r => <StatusBadge status={statusFor(r.layer, r.model)?.status ?? 'not_connected'} /> },
          { key: 'last', header: 'Last execution', render: r => fmtDate(statusFor(r.layer, r.model)?.last_run) }]} /></Card>
    </>
  )
}
