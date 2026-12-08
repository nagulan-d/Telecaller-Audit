import { PageHeader } from '@/components/common/PageHeader'
import { UploadPanel } from '@/components/call-analysis/UploadPanel'
import { CallList } from '@/components/call-analysis/CallList'
import { useApp } from '@/context/AppContext'

export default function CallManagement() {
  const { refresh } = useApp()
  return (
    <>
      <PageHeader title="Call Management" subtitle="Upload completed call recordings and browse every call. Select a call to open its full analysis." />
      <div className="space-y-5"><UploadPanel onUploaded={refresh} /><CallList title="All calls" pageSize={10} /></div>
    </>
  )
}
