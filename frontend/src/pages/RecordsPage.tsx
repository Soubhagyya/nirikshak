import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { ChevronLeft, ChevronRight, Download, FileSearch, RotateCcw, Search } from 'lucide-react';
import { api } from '@/services/api';
import { useAuthStore } from '@/store/useAuthStore';
import {
  EmptyState,
  IntegrityBadge,
  OutcomeBadge,
  ReviewBadge,
  SkeletonBlock,
} from '@/components/common/Badges';
import { PageHeader, PageMotion } from '@/components/common/EnterpriseUI';
import type { TestSummary, TestingKit, UnitInfo } from '@/types';

export const RecordsPage: React.FC<{ mineOnly?: boolean; title?: string }> = ({
  mineOnly = false,
  title = 'All Evidence Records',
}) => {
  const { user } = useAuthStore();
  const [search, setSearch] = useState('');
  const [outcome, setOutcome] = useState('');
  const [reviewStatus, setReviewStatus] = useState('');
  const [unitId, setUnitId] = useState('');
  const [kitId, setKitId] = useState('');
  const [dateFrom, setDateFrom] = useState('');
  const [dateTo, setDateTo] = useState('');
  const [page, setPage] = useState(1);

  const canExport = user?.role.code !== 'FIELD_OFFICER';

  const activeFiltersCount = [search, outcome, reviewStatus, unitId, kitId, dateFrom, dateTo].filter(Boolean).length;

  const clearFilters = () => {
    setSearch('');
    setOutcome('');
    setReviewStatus('');
    setUnitId('');
    setKitId('');
    setDateFrom('');
    setDateTo('');
    setPage(1);
  };

  const params = new URLSearchParams({ page: String(page), page_size: '12' });
  if (mineOnly) params.set('mine_only', 'true');
  if (search) params.set('search', search);
  if (outcome) params.set('outcome', outcome);
  if (reviewStatus) params.set('review_status', reviewStatus);
  if (unitId) params.set('unit_id', unitId);
  if (kitId) params.set('kit_id', kitId);
  if (dateFrom) params.set('date_from', dateFrom);
  if (dateTo) params.set('date_to', dateTo);

  const { data, isLoading } = useQuery({
    queryKey: ['records', params.toString()],
    queryFn: () => api.get<{ total: number; items: TestSummary[] }>(`/tests?${params.toString()}`),
  });

  const { data: units } = useQuery({
    queryKey: ['units-list'],
    queryFn: () => api.get<{ items: UnitInfo[] }>('/units'),
  });
  const { data: kits } = useQuery({
    queryKey: ['kits-list'],
    queryFn: () => api.get<{ items: TestingKit[] }>('/kits'),
  });

  const totalPages = Math.max(1, Math.ceil((data?.total || 0) / 12));

  return (
    <PageMotion>
      <PageHeader
        kicker={mineOnly ? 'Field Officer Archive' : 'Central Evidence Repository'}
        title={title}
        description={`${data?.total ?? 0} total matching database record(s). Select any Evidence ID to inspect imagery, CIELAB analysis, and Ed25519 signature status.`}
        actions={
          canExport ? (
            <button
              onClick={() => api.download('/reports/export-csv', 'nirikshak_records_export.csv')}
              className="btn-secondary text-xs"
            >
              <Download className="h-4 w-4" /> Export CSV
            </button>
          ) : undefined
        }
      />

      {/* Filter Toolbar */}
      <div className="forensic-card p-4 space-y-2.5">
        <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-2.5">
          <div className="lg:col-span-2 relative">
            <Search className="absolute left-2.5 top-1/2 -translate-y-1/2 h-4 w-4 text-forensic-muted" />
            <input
              className="forensic-input pl-8 text-xs"
              placeholder="Search Evidence ID, Case ID, location, batch…"
              value={search}
              onChange={(e) => { setSearch(e.target.value); setPage(1); }}
            />
          </div>
          <select className="forensic-input text-xs" value={outcome} onChange={(e) => { setOutcome(e.target.value); setPage(1); }}>
            <option value="">All Outcomes</option>
            <option value="POSITIVE">POSITIVE</option>
            <option value="NEGATIVE">NEGATIVE</option>
            <option value="INCONCLUSIVE">INCONCLUSIVE</option>
            <option value="MANUAL REVIEW REQUIRED">MANUAL REVIEW REQUIRED</option>
            <option value="INVALID IMAGE">INVALID IMAGE</option>
          </select>
          <select className="forensic-input text-xs" value={reviewStatus} onChange={(e) => { setReviewStatus(e.target.value); setPage(1); }}>
            <option value="">All Review States</option>
            <option value="PENDING_REVIEW">Pending Review</option>
            <option value="UNDER_REVIEW">Under Review</option>
            <option value="REVIEWED">Reviewed</option>
            <option value="CLOSED">Closed</option>
          </select>
          {!mineOnly ? (
            <select className="forensic-input text-xs" value={unitId} onChange={(e) => { setUnitId(e.target.value); setPage(1); }}>
              <option value="">All Units</option>
              {(units?.items || []).map((u) => (
                <option key={u.id} value={u.id}>{u.code} — {u.city}</option>
              ))}
            </select>
          ) : (
            <input type="date" className="forensic-input text-xs" value={dateFrom} onChange={(e) => { setDateFrom(e.target.value); setPage(1); }} />
          )}
          <select className="forensic-input text-xs" value={kitId} onChange={(e) => { setKitId(e.target.value); setPage(1); }}>
            <option value="">All Kits</option>
            {(kits?.items || []).map((k) => (
              <option key={k.id} value={k.id}>{k.kit_code}</option>
            ))}
          </select>
        </div>

        <div className="flex flex-wrap items-center gap-2.5 pt-2 border-t text-xs">
          <span className="text-[11px] font-semibold text-forensic-muted">Date Range:</span>
          <input type="date" aria-label="From date" className="forensic-input w-40 text-xs py-1" value={dateFrom} onChange={(e) => { setDateFrom(e.target.value); setPage(1); }} />
          <span className="text-forensic-muted">to</span>
          <input type="date" aria-label="To date" className="forensic-input w-40 text-xs py-1" value={dateTo} onChange={(e) => { setDateTo(e.target.value); setPage(1); }} />
          {activeFiltersCount > 0 && (
            <button onClick={clearFilters} className="ml-auto inline-flex items-center gap-1 font-semibold text-[#244B75] hover:underline dark:text-sky-300 text-[11px]">
              <RotateCcw className="h-3 w-3" /> Clear {activeFiltersCount} filter(s)
            </button>
          )}
        </div>
      </div>

      {/* Data Table */}
      <div className="forensic-card overflow-hidden">
        {isLoading ? (
          <div className="p-5 space-y-2">
            {[1, 2, 3, 4, 5, 6].map((n) => (
              <SkeletonBlock key={n} className="h-10" />
            ))}
          </div>
        ) : (data?.items || []).length === 0 ? (
          <EmptyState
            icon={<FileSearch className="h-6 w-6" />}
            title="No matching evidence records"
            description="Adjust or clear your search criteria to view additional records in the repository."
            action={
              activeFiltersCount > 0 ? (
                <button onClick={clearFilters} className="btn-secondary text-xs">
                  <RotateCcw className="h-3.5 w-3.5" /> Reset Filters
                </button>
              ) : undefined
            }
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="forensic-table">
              <thead>
                <tr>
                  <th>Evidence ID</th>
                  <th>Case / Sample</th>
                  <th>Officer / Unit</th>
                  <th>Date / Location</th>
                  <th>Kit</th>
                  <th>Result</th>
                  <th>Review</th>
                  <th>Integrity</th>
                </tr>
              </thead>
              <tbody>
                {data!.items.map((r) => (
                  <tr key={r.id}>
                    <td className="font-mono font-bold text-[#142C49] dark:text-sky-300 tabular">
                      <Link to={`/evidence/${r.evidence_id}`} className="hover:underline">{r.evidence_id}</Link>
                    </td>
                    <td>
                      <p className="font-mono text-[11px] font-medium text-forensic-text tabular">{r.case_number}</p>
                      <p className="text-[10px] text-forensic-muted">{r.sample_reference_id || '—'}</p>
                    </td>
                    <td>
                      <p className="font-medium text-forensic-text">{r.officer_name}</p>
                      <p className="font-mono text-[10px] text-forensic-muted">{r.unit_code || '—'}</p>
                    </td>
                    <td className="max-w-[210px]">
                      <p className="font-medium text-forensic-text tabular">{r.testing_date}</p>
                      <p className="truncate text-[10px] text-forensic-muted">{r.location_name}</p>
                    </td>
                    <td className="font-mono text-[11px]">{r.kit_code}</td>
                    <td><OutcomeBadge outcome={r.machine_outcome} /></td>
                    <td><ReviewBadge status={r.review_status} /></td>
                    <td><IntegrityBadge status={r.integrity_status} /></td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {/* Pagination */}
        <div className="flex items-center justify-between px-4 py-3 border-t bg-forensic-surfaceAlt text-xs tabular">
          <span className="text-forensic-muted">
            Page <strong className="text-forensic-text">{page}</strong> of <strong className="text-forensic-text">{totalPages}</strong> · {data?.total ?? 0} record(s)
          </span>
          <div className="flex gap-1.5">
            <button disabled={page <= 1} onClick={() => setPage((p) => p - 1)} className="btn-secondary px-2.5 py-1 text-xs" aria-label="Previous page">
              <ChevronLeft className="h-3.5 w-3.5" />
            </button>
            <button disabled={page >= totalPages} onClick={() => setPage((p) => p + 1)} className="btn-secondary px-2.5 py-1 text-xs" aria-label="Next page">
              <ChevronRight className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>
      </div>
    </PageMotion>
  );
};
