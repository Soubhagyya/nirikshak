import React, { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import {
  ResponsiveContainer,
  LineChart,
  Line,
  BarChart,
  Bar,
  PieChart,
  Pie,
  Cell,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  Legend,
} from 'recharts';
import { Download, FileText } from 'lucide-react';
import { api } from '@/services/api';
import { SkeletonBlock } from '@/components/common/Badges';
import { ForensicChartTooltip, PageHeader, PageMotion } from '@/components/common/EnterpriseUI';
import type { TestingKit, UnitInfo } from '@/types';

const COLORS = ['#142C49', '#244B75', '#16865B', '#D99A28', '#C74747', '#64748B'];

export const AnalyticsPage: React.FC = () => {
  const [days, setDays] = useState(30);
  const [unitId, setUnitId] = useState('');
  const [kitId, setKitId] = useState('');

  const qs = new URLSearchParams({ days: String(days) });
  if (unitId) qs.set('unit_id', unitId);
  if (kitId) qs.set('kit_id', kitId);

  const { data: trends, isLoading } = useQuery({
    queryKey: ['analytics-trends', qs.toString()],
    queryFn: () => api.get(`/analytics/trends?${qs.toString()}`),
  });
  const { data: outcomes } = useQuery({
    queryKey: ['analytics-outcomes', unitId, kitId],
    queryFn: () => api.get(`/analytics/outcomes?unit_id=${unitId}&kit_id=${kitId}`),
  });
  const { data: units } = useQuery({ queryKey: ['units-list'], queryFn: () => api.get<{ items: UnitInfo[] }>('/units') });
  const { data: kits } = useQuery({ queryKey: ['kits-list'], queryFn: () => api.get<{ items: TestingKit[] }>('/kits') });

  return (
    <PageMotion>
      <PageHeader
        kicker="Operational Intelligence"
        title="Analytics & Reports"
        description="Aggregate operational statistics, calibration quality, and sync telemetry — contains zero personal identifying case data."
        actions={
          <>
            <button
              onClick={() => api.download(`/reports/export-csv${unitId ? `?unit_id=${unitId}` : ''}`, 'nirikshak_records.csv')}
              className="btn-secondary text-xs"
            >
              <Download className="h-4 w-4" /> Export CSV
            </button>
            <button
              onClick={() => api.download(`/reports/analytics-pdf?period_label=Last+${days}+Days`, 'nirikshak_analytics_report.pdf')}
              className="btn-primary text-xs"
            >
              <FileText className="h-4 w-4" /> Export PDF Report
            </button>
          </>
        }
      />

      {/* Filter Bar */}
      <div className="forensic-card p-3.5 flex flex-wrap gap-2.5">
        <select className="forensic-input w-40 text-xs" value={days} onChange={(e) => setDays(Number(e.target.value))}>
          <option value={7}>Last 7 Days</option>
          <option value={30}>Last 30 Days</option>
          <option value={90}>Last 90 Days</option>
          <option value={180}>Last 180 Days</option>
        </select>
        <select className="forensic-input w-56 text-xs" value={unitId} onChange={(e) => setUnitId(e.target.value)}>
          <option value="">All Organisational Units</option>
          {(units?.items || []).map((u) => <option key={u.id} value={u.id}>{u.name}</option>)}
        </select>
        <select className="forensic-input w-52 text-xs" value={kitId} onChange={(e) => setKitId(e.target.value)}>
          <option value="">All Test Kits</option>
          {(kits?.items || []).map((k) => <option key={k.id} value={k.id}>{k.kit_code}</option>)}
        </select>
      </div>

      {isLoading ? (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
          {[1, 2, 3, 4].map((n) => <SkeletonBlock key={n} className="h-64" />)}
        </div>
      ) : (
        <div className="grid grid-cols-1 lg:grid-cols-2 gap-5">
          {/* 1. Tests & Outcome Trends */}
          <div className="forensic-card overflow-hidden">
            <div className="panel-header">
              <div>
                <h2 className="text-sm font-bold">Tests, Inconclusive &amp; Manual Review Trends</h2>
                <p className="text-[11px] text-forensic-muted">Daily volume tracking over selected period</p>
              </div>
            </div>
            <div className="p-5 h-64">
              <ResponsiveContainer width="100%" height="100%">
                <LineChart data={trends?.timeline || []} margin={{ left: -12, right: 8 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="currentColor" className="text-slate-200 dark:text-slate-800" />
                  <XAxis dataKey="date" tick={{ fontSize: 10, fill: 'var(--text-muted)' }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 10, fill: 'var(--text-muted)' }} />
                  <Tooltip content={<ForensicChartTooltip />} />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  <Line type="monotone" dataKey="total" stroke="#142C49" strokeWidth={2.2} dot={{ r: 2 }} name="Total" />
                  <Line type="monotone" dataKey="inconclusive" stroke="#D99A28" strokeWidth={2} dot={{ r: 2 }} name="Inconclusive" />
                  <Line type="monotone" dataKey="manual_review" stroke="#244B75" strokeWidth={2} dot={{ r: 2 }} name="Manual Review" />
                </LineChart>
              </ResponsiveContainer>
            </div>
          </div>

          {/* 2. Calibration & Image Quality Failures */}
          <div className="forensic-card overflow-hidden">
            <div className="panel-header">
              <div>
                <h2 className="text-sm font-bold">Calibration &amp; Image Quality Failures</h2>
                <p className="text-[11px] text-forensic-muted">Diagnostic quality blockers captured by OpenCV</p>
              </div>
            </div>
            <div className="p-5 h-64">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={trends?.timeline || []} margin={{ left: -12, right: 8 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="currentColor" className="text-slate-200 dark:text-slate-800" />
                  <XAxis dataKey="date" tick={{ fontSize: 10, fill: 'var(--text-muted)' }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 10, fill: 'var(--text-muted)' }} />
                  <Tooltip content={<ForensicChartTooltip />} />
                  <Legend wrapperStyle={{ fontSize: 11 }} />
                  <Bar dataKey="cal_failures" fill="#D99A28" name="Calibration Failures" radius={[3, 3, 0, 0]} />
                  <Bar dataKey="img_failures" fill="#C74747" name="Image Quality Failures" radius={[3, 3, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          {/* 3. Unit-wise Activity */}
          <div className="forensic-card overflow-hidden">
            <div className="panel-header">
              <h2 className="text-sm font-bold">Unit-Wise Testing Activity</h2>
            </div>
            <div className="p-5 h-60">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={trends?.by_unit || []} layout="vertical" margin={{ left: 10, right: 12 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="currentColor" className="text-slate-200 dark:text-slate-800" />
                  <XAxis type="number" allowDecimals={false} tick={{ fontSize: 10, fill: 'var(--text-muted)' }} />
                  <YAxis type="category" dataKey="unit" width={135} tick={{ fontSize: 10, fill: 'var(--text-muted)' }} />
                  <Tooltip content={<ForensicChartTooltip />} />
                  <Bar dataKey="tests" name="Tests" fill="#142C49" radius={[0, 4, 4, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          {/* 4. Officer-wise Activity */}
          <div className="forensic-card overflow-hidden">
            <div className="panel-header">
              <h2 className="text-sm font-bold">Officer-Wise Testing Activity</h2>
            </div>
            <div className="p-5 h-60">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={trends?.by_officer || []} layout="vertical" margin={{ left: 10, right: 12 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="currentColor" className="text-slate-200 dark:text-slate-800" />
                  <XAxis type="number" allowDecimals={false} tick={{ fontSize: 10, fill: 'var(--text-muted)' }} />
                  <YAxis type="category" dataKey="officer" width={145} tick={{ fontSize: 10, fill: 'var(--text-muted)' }} />
                  <Tooltip content={<ForensicChartTooltip />} />
                  <Bar dataKey="tests" name="Tests" fill="#244B75" radius={[0, 4, 4, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          {/* 5. Calibration Quality Breakdown */}
          <div className="forensic-card overflow-hidden">
            <div className="panel-header">
              <h2 className="text-sm font-bold">Calibration Quality Distribution</h2>
            </div>
            <div className="p-5 h-64 flex flex-col">
              <div className="flex-1 min-h-0">
                <ResponsiveContainer width="100%" height="100%">
                  <PieChart>
                    <Pie data={outcomes?.calibration_quality || []} dataKey="value" nameKey="name" innerRadius={36} outerRadius={62} paddingAngle={2} stroke="none" label>
                      {(outcomes?.calibration_quality || []).map((_: any, i: number) => (
                        <Cell key={i} fill={COLORS[i % COLORS.length]} />
                      ))}
                    </Pie>
                    <Tooltip content={<ForensicChartTooltip />} />
                    <Legend wrapperStyle={{ fontSize: 11 }} />
                  </PieChart>
                </ResponsiveContainer>
              </div>
            </div>
          </div>

          {/* 6. Offline Sync Performance */}
          <div className="forensic-card overflow-hidden">
            <div className="panel-header">
              <h2 className="text-sm font-bold">Offline Synchronisation Performance</h2>
            </div>
            <div className="p-5 h-60">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={trends?.sync_performance || []} margin={{ left: -12, right: 8 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="currentColor" className="text-slate-200 dark:text-slate-800" />
                  <XAxis dataKey="status" tick={{ fontSize: 11, fill: 'var(--text-muted)' }} />
                  <YAxis allowDecimals={false} tick={{ fontSize: 10, fill: 'var(--text-muted)' }} />
                  <Tooltip content={<ForensicChartTooltip />} />
                  <Bar dataKey="count" name="Sync Jobs" fill="#16865B" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>
        </div>
      )}
    </PageMotion>
  );
};
