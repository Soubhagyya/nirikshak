import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import {
  ArrowRight,
  Camera,
  ClipboardList,
  Clock,
  Database,
  FilePlus2,
  MapPin,
  PlusCircle,
  Wifi,
  WifiOff,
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
import { PageMotion } from '@/components/common/EnterpriseUI';
import type { TestSummary } from '@/types';

export const OfficerDashboardPage: React.FC = () => {
  const { user, isOnline, pendingOfflineCount, lastSyncedAt } = useAuthStore();
  const [camPerm, setCamPerm] = useState<string>('checking');
  const [gpsPerm, setGpsPerm] = useState<string>('checking');

  useEffect(() => {
    const checkPerms = async () => {
      if (!navigator.permissions) {
        setCamPerm(navigator.mediaDevices ? 'available' : 'unavailable');
        setGpsPerm(navigator.geolocation ? 'available' : 'unavailable');
        return;
      }
      try {
        const c = await navigator.permissions.query({ name: 'camera' as PermissionName });
        setCamPerm(c.state);
      } catch {
        setCamPerm(navigator.mediaDevices ? 'prompt' : 'unavailable');
      }
      try {
        const g = await navigator.permissions.query({ name: 'geolocation' as PermissionName });
        setGpsPerm(g.state);
      } catch {
        setGpsPerm(navigator.geolocation ? 'prompt' : 'unavailable');
      }
    };
    checkPerms();
  }, []);

  const { data: overview, isLoading: loadingOv } = useQuery({
    queryKey: ['officer-overview'],
    queryFn: () => api.get('/analytics/overview'),
  });

  const { data: recent, isLoading: loadingRecent } = useQuery({
    queryKey: ['officer-recent-tests'],
    queryFn: () => api.get<{ items: TestSummary[] }>('/tests?mine_only=true&page_size=8'),
  });

  const permTile = (label: string, state: string, icon: React.ReactNode) => {
    const ok = state === 'granted' || state === 'available' || state === 'online';
    const warn = state === 'prompt';
    return (
      <div
        className={`forensic-card flex items-center justify-between gap-3 px-4 py-3 text-xs ${
          ok
            ? 'border-emerald-200/80 dark:border-emerald-800/60'
            : warn
              ? 'border-amber-200/80 dark:border-amber-800/60'
              : ''
        }`}
      >
        <div className="flex items-center gap-2.5">
          <div
            className={`flex h-8 w-8 items-center justify-center rounded-lg ${
              ok
                ? 'bg-emerald-50 text-[#16865B] dark:bg-emerald-950/50 dark:text-emerald-300'
                : warn
                  ? 'bg-amber-50 text-[#B47D15] dark:bg-amber-950/50 dark:text-amber-300'
                  : 'bg-forensic-surfaceAlt text-forensic-muted'
            }`}
          >
            {icon}
          </div>
          <span className="font-semibold text-forensic-text">{label}</span>
        </div>
        <span
          className={`rounded-full px-2 py-0.5 text-[10px] font-bold uppercase tracking-wider ${
            ok
              ? 'bg-emerald-50 text-[#13744F] dark:bg-emerald-950/60 dark:text-emerald-300'
              : warn
                ? 'bg-amber-50 text-[#A87212] dark:bg-amber-950/60 dark:text-amber-300'
                : 'bg-forensic-surfaceAlt text-forensic-muted'
          }`}
        >
          {state}
        </span>
      </div>
    );
  };

  return (
    <PageMotion>
      {/* Hero Command Banner */}
      <div className="relative overflow-hidden rounded-xl border border-navy-light/40 bg-[#142C49] text-white p-6 lg:p-7 shadow-elevated">
        <div
          className="pointer-events-none absolute inset-0 opacity-[0.06]"
          style={{
            backgroundImage:
              'linear-gradient(to right, rgba(255,255,255,0.6) 1px, transparent 1px), linear-gradient(to bottom, rgba(255,255,255,0.6) 1px, transparent 1px)',
            backgroundSize: '36px 36px',
          }}
        />
        <div className="relative z-10 flex flex-col md:flex-row md:items-center md:justify-between gap-4">
          <div>
            <p className="text-[10.5px] font-bold uppercase tracking-[0.12em] text-sky-300">
              Field Officer Workspace · {user?.operator_id}
            </p>
            <h1 className="mt-1 text-2xl font-bold tracking-tight">Welcome, {user?.full_name}</h1>
            <p className="mt-1.5 text-xs text-slate-300">
              {user?.unit?.name || 'Assigned Field Unit'} · Last sync:{' '}
              <span className="font-mono text-sky-200/90">
                {lastSyncedAt || overview?.last_synced_at
                  ? new Date(lastSyncedAt || overview.last_synced_at).toLocaleString()
                  : 'Up to date'}
              </span>
            </p>
          </div>
          <Link
            to="/field-test/new"
            className="btn-success px-5 py-3 text-sm rounded-xl whitespace-nowrap"
          >
            <PlusCircle className="h-5 w-5" />
            START NEW FIELD TEST
          </Link>
        </div>
      </div>

      {/* Live KPI Cards */}
      {loadingOv ? (
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
          {[1, 2, 3, 4].map((n) => (
            <SkeletonBlock key={n} className="h-24" />
          ))}
        </div>
      ) : (
        <div className="grid grid-cols-2 lg:grid-cols-4 gap-4">
          <StatCard
            title="Total Tests Conducted"
            value={overview?.total_tests ?? 0}
            subtitle={`${overview?.draft_tests ?? 0} local/server draft(s)`}
            icon={<ClipboardList className="h-4.5 w-4.5" />}
            accent="navy"
          />
          <StatCard
            title="Tests Today"
            value={overview?.tests_today ?? 0}
            subtitle="Registered on current UTC date"
            icon={<FilePlus2 className="h-4.5 w-4.5" />}
            accent="blue"
          />
          <StatCard
            title="Pending Reviews"
            value={overview?.pending_reviews ?? 0}
            subtitle="Awaiting supervisor / forensic sign-off"
            icon={<Clock className="h-4.5 w-4.5" />}
            accent="warning"
          />
          <StatCard
            title="Pending Sync"
            value={pendingOfflineCount + (overview?.pending_sync_count ?? 0)}
            subtitle={pendingOfflineCount > 0 ? 'Stored in local IndexedDB queue' : 'All records synchronised'}
            icon={<Database className="h-4.5 w-4.5" />}
            accent={pendingOfflineCount > 0 ? 'warning' : 'success'}
          />
        </div>
      )}

      {/* Device Readiness Strip */}
      <div className="grid grid-cols-1 sm:grid-cols-3 gap-3">
        {permTile('Network Connectivity', isOnline ? 'online' : 'offline', isOnline ? <Wifi className="h-4 w-4" /> : <WifiOff className="h-4 w-4" />)}
        {permTile('Rear Camera', camPerm, <Camera className="h-4 w-4" />)}
        {permTile('GPS Location', gpsPerm, <MapPin className="h-4 w-4" />)}
      </div>

      {/* Recent Test Records */}
      <div className="forensic-card overflow-hidden">
        <div className="panel-header">
          <div>
            <h2 className="text-sm font-bold text-forensic-text">My Recent Field Tests</h2>
            <p className="text-[11px] text-forensic-muted">Live database records with cryptographic signature status.</p>
          </div>
          <Link to="/my-tests" className="text-xs font-semibold text-[#244B75] hover:underline dark:text-sky-300 inline-flex items-center gap-1 whitespace-nowrap">
            View All <ArrowRight className="h-3.5 w-3.5" />
          </Link>
        </div>
        {loadingRecent ? (
          <div className="p-5 space-y-2">
            {[1, 2, 3].map((n) => (
              <SkeletonBlock key={n} className="h-10" />
            ))}
          </div>
        ) : (recent?.items || []).length === 0 ? (
          <EmptyState
            icon={<ClipboardList className="h-6 w-6" />}
            title="No field tests recorded yet"
            description="Start a guided 7-step field test to capture, calibrate, analyse, and cryptographically seal your first colorimetric record."
            action={
              <Link to="/field-test/new" className="btn-primary text-xs">
                <PlusCircle className="h-4 w-4" /> Start New Field Test
              </Link>
            }
          />
        ) : (
          <div className="overflow-x-auto">
            <table className="forensic-table">
              <thead>
                <tr>
                  <th>Evidence ID</th>
                  <th>Case / Date</th>
                  <th>Kit</th>
                  <th>Outcome (Presumptive)</th>
                  <th>Review</th>
                  <th>Integrity</th>
                </tr>
              </thead>
              <tbody>
                {recent!.items.map((row) => (
                  <tr key={row.id}>
                    <td className="font-mono font-semibold text-[#142C49] dark:text-sky-300 tabular">
                      <Link to={`/evidence/${row.evidence_id}`} className="hover:underline">
                        {row.evidence_id}
                      </Link>
                    </td>
                    <td>
                      <p className="font-mono text-[11.5px] font-medium text-forensic-text">{row.case_number}</p>
                      <p className="text-[10.5px] text-forensic-muted tabular">{row.testing_date}</p>
                    </td>
                    <td className="font-mono text-[11.5px] text-forensic-text">{row.kit_code}</td>
                    <td><OutcomeBadge outcome={row.machine_outcome} /></td>
                    <td><ReviewBadge status={row.review_status} /></td>
                    <td><IntegrityBadge status={row.integrity_status} /></td>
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
