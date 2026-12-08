import { Navigate, Route, Routes } from 'react-router-dom'
import { AppShell } from '@/components/layout/AppShell'
import Overview from '@/pages/Overview'
import CallManagement from '@/pages/CallManagement'
import { CallAnalysisIndex, CallWorkspace } from '@/pages/CallAnalysis'
import NLPIntelligence from '@/pages/NLPIntelligence'
import AudioIntelligence from '@/pages/AudioIntelligence'
import PolicyIntelligence from '@/pages/PolicyIntelligence'
import ConversationQuality from '@/pages/ConversationQuality'
import RiskDetection from '@/pages/RiskDetection'
import CallSummaries from '@/pages/CallSummaries'
import TelecallerPerformance from '@/pages/TelecallerPerformance'
import ReportsAnalytics from '@/pages/ReportsAnalytics'
import AIModels from '@/pages/AIModels'
import KnowledgeBase from '@/pages/KnowledgeBase'
import Settings from '@/pages/Settings'

export default function App() {
  return (
    <AppShell>
      <Routes>
        <Route path="/" element={<Overview />} />
        <Route path="/calls" element={<CallManagement />} />
        <Route path="/calls/:callId" element={<CallWorkspace />} />
        <Route path="/analysis" element={<CallAnalysisIndex />} />
        <Route path="/nlp" element={<NLPIntelligence />} />
        <Route path="/audio" element={<AudioIntelligence />} />
        <Route path="/policy" element={<PolicyIntelligence />} />
        <Route path="/quality" element={<ConversationQuality />} />
        <Route path="/risk" element={<RiskDetection />} />
        <Route path="/summaries" element={<CallSummaries />} />
        <Route path="/performance" element={<TelecallerPerformance />} />
        <Route path="/reports" element={<ReportsAnalytics />} />
        <Route path="/models" element={<AIModels />} />
        <Route path="/knowledge" element={<KnowledgeBase />} />
        <Route path="/settings" element={<Settings />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </AppShell>
  )
}
