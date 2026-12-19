import React from 'react';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import {
  ResponsiveContainer,
  PieChart,
  Pie,
  Cell,
  Tooltip,
  AreaChart,
  Area,
  XAxis,
  YAxis,
  CartesianGrid,
} from 'recharts';
import {
  AlertTriangle,
  ArrowRight,
  BarChart3,
  CheckCircle2,
  ClipboardCheck,
  Database,
  FileSearch,
  HelpCircle,
  ShieldAlert,
  ShieldCheck,
} from 'lucide-react';
import { api } from '@/services/api';
import { useAuthStore } from '@/store/useAuthStore';
import {
  EmptyState,
  IntegrityBadge,
  OutcomeBadge,
  ReviewBadge,
  SkeletonBlock,
  StatCard,
} from '@/components/common/Badges';
import { ForensicChartTooltip, PageHeader, PageMotion } from '@/components/common/EnterpriseUI';
import type { TestSummary } from '@/types';

const PIE_COLORS: Record<string, string> = {
  POSITIVE: '#C74747',
  NEGATIVE: '#16865B',
  INCONCLUSIVE: '#D99A28',
  'MANUAL REVIEW REQUIRED': '#244B75',
  'INVALID IMAGE': '#9F1239',
  UNANALYSED: '#94A3B8',
};

export const CommandDashboardPage: React.FC<{ isReviewer?: boolean }> = ({ isReviewer = false }) => {
  const { user } = useAuthStore();
  const { data: ov, isLoading } = useQuery({
    queryKey: ['command-overview'],
    queryFn: () => api.get('/analytics/overview'),
  });
  const { data: trends } = useQuery({
    queryKey: ['command-trends'],
    queryFn: () => api.get('/analytics/trends?days=30'),
  });
  const { data: outcomes } = useQuery({
    queryKey: ['command-outcomes'],
    queryFn: () => api.get('/analytics/outcomes'),
  });
  const { data: latest } = useQuery({
    queryKey: ['command-latest-tests'],
    queryFn: () => api.get<{ items: TestSummary[] }>('/tests?page_size=7'),
  });

  return (
    <PageMotion>
      <PageHeader
        kicker={isReviewer ? 'Forensic Examination Workbench' : 'Command & Evidence Management'}
        title={isReviewer ? `Reviewer Console — ${user?.full_name}` : 'Operations Overview'}
        description="Real-time operational metrics, review queue health, and cryptographic audit integrity computed directly from persisted records."
        actions={
          <>
            <Link to="/reviews" className="btn-primary text-xs">
              <ClipboardCheck className="h-4 w-4" /> Review Queue ({ov?.pending_reviews ?? 0})
            </Link>
            <Link to="/analytics" className="btn-secondary text-xs">
              <BarChart3 className="h-4 w-4" /> Full Analytics
            </Link>
          </>
        }
      />

      {/* KPI Grid */}
      {isLoading ? (
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
          {[1, 2, 3, 4, 5, 6, 7, 8].map((n) => (
            <SkeletonBlock key={n} className="h-24" />
          ))}
        </div>
      ) : (
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
          <StatCard title="Total Registered Tests" value={ov?.total_tests ?? 0} icon={<FileSearch className="h-4.5 w-4.5" />} accent="navy" />
          <StatCard title="Positive (Presumptive)" value={ov?.positive_count ?? 0} subtitle="Requires lab confirmation" icon={<AlertTriangle className="h-4.5 w-4.5" />} accent="danger" />
          <StatCard title="Negative (Presumptive)" value={ov?.negative_count ?? 0} icon={<CheckCircle2 className="h-4.5 w-4.5" />} accent="success" />
          <StatCard title="Inconclusive / Manual" value={ov?.inconclusive_count ?? 0} icon={<HelpCircle className="h-4.5 w-4.5" />} accent="warning" />
          <StatCard title="Pending Reviews" value={ov?.pending_reviews ?? 0} icon={<ClipboardCheck className="h-4.5 w-4.5" />} accent="warning" />
          <StatCard title="Pending Sync" value={ov?.pending_sync_count ?? 0} icon={<Database className="h-4.5 w-4.5" />} accent="blue" />
          <StatCard title="Verified Evidence" value={ov?.verified_count ?? 0} subtitle={`Audit: ${ov?.audit_chain_status || '—'}`} icon={<ShieldCheck className="h-4.5 w-4.5" />} accent="success" />
          <StatCard title="Integrity Failures" value={ov?.integrity_failures ?? 0} icon={<ShieldAlert className="h-4.5 w-4.5" />} accent={ov?.integrity_failures ? 'danger' : 'success'} />
        </div>
      )}

      {/* Charts */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div className="lg:col-span-2 forensic-card overflow-hidden">
          <div className="panel-header">
            <div>
              <h2 className="text-sm font-bold text-forensic-text">Field Tests Over Time</h2>
              <p className="text-[11px] text-forensic-muted">Rolling 30-day volume vs. inconclusive readings</p>
            </div>
          </div>
          <div className="p-5 h-64 w-full">
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={trends?.timeline || []} margin={{ top: 6, right: 12, left: -12, bottom: 0 }}>
                <defs>
                  <linearGradient id="navyGrad" x1="0" y1="0" x2="0" y2="1">
                    <stop offset="5%" stopColor="#244B75" stopOpacity={0.28} />
                    <stop offset="95%" stopColor="#244B75" stopOpacity={0.01} />
                  </linearGradient>
                </defs>
                <CartesianGrid strokeDasharray="3 3" stroke="currentColor" className="text-slate-200 dark:text-slate-800" />
                <XAxis dataKey="date" tick={{ fontSize: 10, fill: 'var(--text-muted)' }} />
                <YAxis allowDecimals={false} tick={{ fontSize: 10, fill: 'var(--text-muted)' }} />
                <Tooltip content={<ForensicChartTooltip />} />
                <Area type="monotone" dataKey="total" stroke="#142C49" fill="url(#navyGrad)" strokeWidth={2.2} name="Total Tests" />
                <Area type="monotone" dataKey="inconclusive" stroke="#D99A28" fill="none" strokeWidth={2} name="Inconclusive" />
              </AreaChart>
            </ResponsiveContainer>
          </div>
        </div>

        <div className="forensic-card overflow-hidden flex flex-col">
          <div className="panel-header">
            <div>
              <h2 className="text-sm font-bold text-forensic-text">Outcome Distribution</h2>
              <p className="text-[11px] text-forensic-muted">Presumptive classification breakdown</p>
            </div>
          </div>
          <div className="p-5 flex-1 flex flex-col justify-between">
            <div className="h-48 w-full">
              <ResponsiveContainer width="100%" height="100%">
                <PieChart>
                  <Pie data={outcomes?.outcomes || []} dataKey="value" nameKey="name" innerRadius={48} outerRadius={76} paddingAngle={2} stroke="none">
                    {(outcomes?.outcomes || []).map((entry: any) => (
                      <Cell key={entry.name} fill={PIE_COLORS[entry.name] || '#64748B'} />
                    ))}
                  </Pie>
                  <Tooltip content={<ForensicChartTooltip />} />
                </PieChart>
              </ResponsiveContainer>
            </div>
            <div className="mt-3 grid grid-cols-1 gap-1.5 text-[11px] border-t pt-3">
              {(outcomes?.outcomes || []).map((o: any) => (
                <div key={o.name} className="flex items-center justify-between gap-2">
                  <span className="inline-flex items-center gap-1.5 text-forensic-muted truncate">
                    <span className="h-2.5 w-2.5 rounded-sm shrink-0" style={{ background: PIE_COLORS[o.name] || '#64748B' }} />
                    <span className="truncate">{o.name}</span>
                  </span>
                  <span className="font-mono font-bold text-forensic-text tabular">{o.value}</span>
                </div>
              ))}
            </div>
          </div>
        </div>
      </div>

      {/* Latest Evidence Table */}
      <div className="forensic-card overflow-hidden">
        <div className="panel-header">
          <div>
            <h2 className="text-sm font-bold text-forensic-text">Latest Evidence Submissions</h2>
            <p className="text-[11px] text-forensic-muted">Most recent cryptographically signed field test records</p>
          </div>
          <Link to="/records" className="text-xs font-semibold text-[#244B75] hover:underline dark:text-sky-300 inline-flex items-center gap-1">
            All Records <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </div>
        {(latest?.items || []).length === 0 ? (
          <EmptyState
            icon={<FileSearch className="h-6 w-6" />}
            title="No evidence records yet"
            description="Submitted field tests will appear here in real time with their integrity and review status."
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="forensic-table">
              <thead>
                <tr>
                  <th>Evidence ID</th>
                  <th>Officer / Unit</th>
                  <th>Date</th>
                  <th>Outcome</th>
                  <th>Review</th>
                  <th>Integrity</th>
                </tr>
              </thead>
              <tbody>
                {latest!.items.map((r) => (
                  <tr key={r.id}>
                    <td className="font-mono font-bold text-[#142C49] dark:text-sky-300 tabular">
                      <Link to={`/evidence/${r.evidence_id}`} className="hover:underline">{r.evidence_id}</Link>
                    </td>
                    <td>
                      <span className="font-medium text-forensic-text">{r.officer_name}</span>
                      <span className="ml-1.5 font-mono text-[10.5px] text-forensic-muted">{r.unit_code}</span>
                    </td>
                    <td className="tabular text-forensic-muted">{r.testing_date}</td>
                    <td><OutcomeBadge outcome={r.machine_outcome} /></td>
                    <td><ReviewBadge status={r.review_status} /></td>
                    <td><IntegrityBadge status={r.integrity_status} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </PageMotion>
  );
};
