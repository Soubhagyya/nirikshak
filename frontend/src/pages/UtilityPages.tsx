import React, { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import {
  Bell,
  Camera,
  CheckCheck,
  Database,
  HardDrive,
  MapPin,
  RefreshCw,
  ScrollText,
  ShieldCheck,
  Trash2,
  User as UserIcon,
  Wifi,
  WifiOff,
} from 'lucide-react';
import { toast } from 'sonner';
import { api } from '@/services/api';
import { deleteOfflineDraft, listOfflineDrafts } from '@/services/offlineStore';
import { useAuthStore } from '@/store/useAuthStore';
import { EmptyState, IntegrityBadge, SkeletonBlock } from '@/components/common/Badges';
import { PageHeader, PageMotion } from '@/components/common/EnterpriseUI';
import type { AuditEntry, OfflineDraft } from '@/types';

/* ================= OFFLINE RECORDS QUEUE ================= */
export const OfflineRecordsPage: React.FC = () => {
  const { isOnline, isSyncing, syncPendingDrafts, refreshOfflineCount, lastSyncedAt } = useAuthStore();
  const [drafts, setDrafts] = useState<OfflineDraft[]>([]);

  const load = async () => {
    const rows = await listOfflineDrafts();
    setDrafts(rows);
  };

  useEffect(() => {
    load();
  }, [isSyncing]);

  const handleSync = async () => {
    const res = await syncPendingDrafts();
    await load();
    if (res.synced > 0) toast.success(`Synced ${res.synced} record(s) and signed on server.`);
    if (res.failed > 0) toast.error(`${res.failed} record(s) failed — local copies preserved safely.`);
    if (res.synced === 0 && res.failed === 0) toast.info('No pending records to synchronise.');
  };

  const handleDelete = async (id: string) => {
    await deleteOfflineDraft(id);
    await refreshOfflineCount();
    await load();
    toast.info('Removed local draft.');
  };

  return (
    <PageMotion>
      <PageHeader
        kicker="Offline-First Storage"
        title="Offline Evidence Queue (IndexedDB)"
        description={`Offline records are NOT server-signed or verified until uploaded. Last sync: ${lastSyncedAt ? new Date(lastSyncedAt).toLocaleString() : 'Never'}.`}
        actions={
          <button onClick={handleSync} disabled={!isOnline || isSyncing} className="btn-primary text-xs">
            <RefreshCw className={`h-4 w-4 ${isSyncing ? 'animate-spin' : ''}`} />
            {isSyncing ? 'Synchronising…' : 'Sync Pending Now'}
          </button>
        }
      />

      <div className="forensic-card divide-y overflow-hidden">
        {drafts.length === 0 ? (
          <EmptyState
            icon={<Database className="h-6 w-6" />}
            title="Offline queue is empty"
            description="Field tests captured while disconnected are preserved safely inside browser IndexedDB until connectivity returns."
          />
        ) : (
          drafts.map((d) => (
            <div key={d.id} className="p-4 flex flex-wrap items-center justify-between gap-3 text-xs hover:bg-forensic-surfaceHover transition-colors">
              <div className="space-y-1 min-w-0">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="font-mono font-bold text-[#142C49] dark:text-sky-300">{d.id}</span>
                  <span className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${
                    d.sync_status === 'COMPLETED' ? 'bg-emerald-100 text-[#13744F] dark:bg-emerald-950/60 dark:text-emerald-300'
                    : d.sync_status === 'FAILED' ? 'bg-red-100 text-[#B83232] dark:bg-red-950/60 dark:text-red-300'
                    : 'bg-amber-100 text-[#A87212] dark:bg-amber-950/60 dark:text-amber-300'
                  }`}>
                    {d.sync_status === 'COMPLETED' ? 'SYNC COMPLETED' : d.sync_status === 'FAILED' ? 'SYNC FAILED' : d.sync_status}
                  </span>
                </div>
                <p className="text-forensic-text font-medium">{d.case_data.location_name} · Sample: <span className="font-mono">{d.case_data.sample_reference_id}</span></p>
                <p className="text-[11px] text-forensic-muted tabular">
                  Created: {new Date(d.created_at).toLocaleString()} · Attempts: {d.attempts}
                  {d.server_evidence_id && <> · Signed: <Link to={`/evidence/${d.server_evidence_id}`} className="font-mono underline text-[#16865B]">{d.server_evidence_id}</Link></>}
                </p>
                {d.last_error && <p className="text-[11px] text-[#C74747]">Error: {d.last_error}</p>}
              </div>
              <button onClick={() => handleDelete(d.id)} className="btn-secondary p-2 text-[#C74747]" title="Remove local copy">
                <Trash2 className="h-4 w-4" />
              </button>
            </div>
          ))
        )}
      </div>
    </PageMotion>
  );
};

/* ================= DEVICE HEALTH ================= */
export const DeviceHealthPage: React.FC = () => {
  const { isOnline, appVersion, lastSyncedAt, pendingOfflineCount } = useAuthStore();
  const [cam, setCam] = useState('checking');
  const [geo, setGeo] = useState('checking');
  const [storageInfo, setStorageInfo] = useState('Checking…');

  useEffect(() => {
    (async () => {
      try {
        const c = await navigator.permissions?.query({ name: 'camera' as PermissionName });
        setCam(c?.state || 'prompt');
      } catch {
        setCam(navigator.mediaDevices ? 'available' : 'unsupported');
      }
      try {
        const g = await navigator.permissions?.query({ name: 'geolocation' as PermissionName });
        setGeo(g?.state || 'prompt');
      } catch {
        setGeo(navigator.geolocation ? 'available' : 'unsupported');
      }
      try {
        const est = await navigator.storage?.estimate?.();
        if (est?.quota) {
          const usedMB = ((est.usage || 0) / 1048576).toFixed(1);
          const freeMB = (((est.quota || 0) - (est.usage || 0)) / 1048576).toFixed(0);
          setStorageInfo(`${usedMB} MB used · ${freeMB} MB free`);
        } else {
          setStorageInfo('Quota API unavailable');
        }
      } catch {
        setStorageInfo('Unavailable');
      }
    })();
  }, []);

  const cards = [
    { label: 'Network Status', value: isOnline ? 'ONLINE' : 'OFFLINE', icon: isOnline ? <Wifi className="h-5 w-5 text-[#16865B]" /> : <WifiOff className="h-5 w-5 text-[#D99A28]" /> },
    { label: 'Camera Permission', value: cam.toUpperCase(), icon: <Camera className="h-5 w-5 text-[#244B75] dark:text-sky-300" /> },
    { label: 'Location Permission', value: geo.toUpperCase(), icon: <MapPin className="h-5 w-5 text-[#244B75] dark:text-sky-300" /> },
    { label: 'Local Storage Quota', value: storageInfo, icon: <HardDrive className="h-5 w-5 text-[#142C49] dark:text-sky-300" /> },
    { label: 'Pending Offline Records', value: String(pendingOfflineCount), icon: <Database className="h-5 w-5 text-[#D99A28]" /> },
    { label: 'Application Version', value: `v${appVersion}`, icon: <ShieldCheck className="h-5 w-5 text-[#16865B]" /> },
  ];

  return (
    <PageMotion>
      <PageHeader
        kicker="Endpoint Diagnostics"
        title="Device Health & Readiness"
        description={`Last successful offline sync: ${lastSyncedAt ? new Date(lastSyncedAt).toLocaleString() : 'No offline sync yet'}`}
      />
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-3 gap-4">
        {cards.map((c) => (
          <div key={c.label} className="forensic-card forensic-card-interactive p-5 flex items-center gap-4">
            <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-forensic-surfaceAlt border">
              {c.icon}
            </div>
            <div className="min-w-0">
              <p className="text-[10.5px] font-semibold uppercase tracking-wider text-forensic-muted">{c.label}</p>
              <p className="text-sm font-bold text-forensic-text mt-0.5 truncate tabular">{c.value}</p>
            </div>
          </div>
        ))}
      </div>
    </PageMotion>
  );
};

/* ================= NOTIFICATIONS ================= */
export const NotificationsPage: React.FC = () => {
  const qc = useQueryClient();
  const { data, isLoading } = useQuery({
    queryKey: ['notifications-list'],
    queryFn: () => api.get('/notifications'),
  });

  const markRead = async (id: string) => {
    await api.patch(`/notifications/${id}/read`);
    qc.invalidateQueries({ queryKey: ['notifications-list'] });
    qc.invalidateQueries({ queryKey: ['notifications-count'] });
  };

  return (
    <PageMotion className="max-w-3xl">
      <PageHeader
        kicker="Activity & Security Alerts"
        title="Notification Centre"
        description={`${data?.unread_count ?? 0} unread alert(s) for your operator account.`}
        actions={
          <button onClick={() => markRead('all')} className="btn-secondary text-xs">
            <CheckCheck className="h-4 w-4" /> Mark All Read
          </button>
        }
      />
      <div className="forensic-card divide-y overflow-hidden">
        {isLoading ? (
          <div className="p-5 space-y-2"><SkeletonBlock className="h-14" /><SkeletonBlock className="h-14" /></div>
        ) : (data?.items || []).length === 0 ? (
          <EmptyState
            icon={<Bell className="h-6 w-6" />}
            title="You’re all caught up"
            description="Submission alerts, review updates, sync status changes, and security notices will appear here."
          />
        ) : (
          data.items.map((n: any) => (
            <div key={n.id} className={`p-4 flex items-start justify-between gap-3 text-xs transition-colors ${n.is_read ? 'opacity-70' : 'bg-blue-50/45 dark:bg-sky-950/25'}`}>
              <div className="space-y-0.5 min-w-0">
                <p className="font-bold text-forensic-text flex items-center gap-2">
                  {!n.is_read && <span className="h-2 w-2 rounded-full bg-[#244B75] dark:bg-sky-400 shrink-0" />}
                  {n.title}
                </p>
                <p className="text-forensic-muted leading-snug">{n.message}</p>
                <div className="flex flex-wrap items-center gap-3 text-[10.5px] text-forensic-muted pt-1 tabular">
                  <span>{new Date(n.created_at).toLocaleString()}</span>
                  {n.resource_id && <Link to={`/evidence/${n.resource_id}`} className="font-mono font-semibold text-[#244B75] hover:underline dark:text-sky-300">Open {n.resource_id}</Link>}
                </div>
              </div>
              {!n.is_read && <button onClick={() => markRead(n.id)} className="btn-secondary px-2.5 py-1 text-[10.5px] whitespace-nowrap">Mark Read</button>}
            </div>
          ))
        )}
      </div>
    </PageMotion>
  );
};

/* ================= PROFILE ================= */
export const ProfilePage: React.FC = () => {
  const { user } = useAuthStore();
  if (!user) return null;
  return (
    <PageMotion className="max-w-2xl">
      <PageHeader kicker="Authenticated Identity" title="Operator Profile" />
      <div className="forensic-card p-6 flex items-center gap-4">
        <div className="flex h-16 w-16 shrink-0 items-center justify-center rounded-2xl bg-[#142C49] text-white font-bold text-xl border border-sky-300/30">
          <UserIcon className="h-8 w-8" />
        </div>
        <div className="min-w-0">
          <h2 className="text-xl font-bold text-forensic-text truncate">{user.full_name}</h2>
          <p className="text-xs font-mono font-semibold text-[#244B75] dark:text-sky-300">{user.operator_id} · {user.role.name}</p>
          <p className="text-xs text-forensic-muted mt-0.5 truncate">{user.email}</p>
        </div>
      </div>
      <div className="forensic-card p-6 grid grid-cols-1 sm:grid-cols-2 gap-4 text-xs">
        {[
          ['Assigned Unit', user.unit?.name || 'Central HQ'],
          ['Zone / City', user.unit ? `${user.unit.zone} · ${user.unit.city}` : '—'],
          ['Designation', user.designation || '—'],
          ['Badge Number', user.badge_number || '—'],
          ['Account Status', user.status],
          ['Last Sign-In', user.last_login_at ? new Date(user.last_login_at).toLocaleString() : 'Current session'],
        ].map(([k, v]) => (
          <div key={k} className="rounded-lg border bg-forensic-surfaceAlt p-3">
            <span className="text-[10px] font-semibold uppercase tracking-wider text-forensic-muted">{k}</span>
            <p className={`font-semibold mt-0.5 ${k === 'Account Status' ? 'text-[#16865B]' : 'text-forensic-text'}`}>{v}</p>
          </div>
        ))}
      </div>
    </PageMotion>
  );
};

/* ================= AUDIT HASH CHAIN ================= */
export const AuditLogsPage: React.FC = () => {
  const [resourceFilter, setResourceFilter] = useState('');
  const [chainReport, setChainReport] = useState<any>(null);
  const [verifying, setVerifying] = useState(false);

  const { data, isLoading } = useQuery({
    queryKey: ['audit-logs', resourceFilter],
    queryFn: () => api.get<{ total: number; items: AuditEntry[] }>(`/audit?page_size=60${resourceFilter ? `&resource_id=${encodeURIComponent(resourceFilter)}` : ''}`),
  });

  const verifyChain = async () => {
    setVerifying(true);
    try {
      const res = await api.post('/audit/verify');
      setChainReport(res);
      if (res.status === 'VERIFIED') toast.success(res.message);
      else toast.error(res.message);
    } finally {
      setVerifying(false);
    }
  };

  return (
    <PageMotion>
      <PageHeader
        kicker="Immutable Accountability"
        title="Append-Only Audit Hash Chain"
        description="Every event commits to the previous entry hash — any modification, deletion, or reordering breaks chain verification."
        icon={<ScrollText className="h-3.5 w-3.5" />}
        actions={
          <button onClick={verifyChain} disabled={verifying} className="btn-primary text-xs">
            <ShieldCheck className="h-4 w-4" /> {verifying ? 'Verifying Chain…' : 'Verify Full Hash Chain'}
          </button>
        }
      />

      {chainReport && (
        <div className={`forensic-card p-4 flex flex-wrap items-center justify-between gap-3 border-2 ${
          chainReport.status === 'VERIFIED' ? 'border-[#16865B]' : 'border-[#C74747]'
        }`}>
          <div className="text-xs">
            <p className="font-bold text-sm">{chainReport.status}</p>
            <p className="text-forensic-muted">{chainReport.message}</p>
          </div>
          <IntegrityBadge status={chainReport.status} />
        </div>
      )}

      <div className="forensic-card p-3.5">
        <input
          className="forensic-input max-w-sm text-xs"
          placeholder="Filter by Evidence ID / Case Number…"
          value={resourceFilter}
          onChange={(e) => setResourceFilter(e.target.value)}
        />
      </div>

      <div className="forensic-card overflow-hidden">
        {isLoading ? (
          <div className="p-5 space-y-2"><SkeletonBlock className="h-10" /><SkeletonBlock className="h-10" /></div>
        ) : (
          <div className="overflow-x-auto">
            <table className="forensic-table">
              <thead>
                <tr>
                  <th>Seq</th>
                  <th>Action</th>
                  <th>Actor</th>
                  <th>Resource</th>
                  <th>Timestamp</th>
                  <th>Hash Link</th>
                </tr>
              </thead>
              <tbody className="tabular">
                {(data?.items || []).map((a) => (
                  <tr key={a.event_id}>
                    <td className="font-mono font-bold text-[#142C49] dark:text-sky-300">#{a.sequence_number}</td>
                    <td className="font-semibold text-forensic-text">{a.action}</td>
                    <td className="font-mono text-[11px]">{a.actor_operator_id || 'SYSTEM'}</td>
                    <td className="font-mono text-[11px]">{a.resource_id}</td>
                    <td className="text-[11px] text-forensic-muted whitespace-nowrap">{new Date(a.occurred_at).toLocaleString()}</td>
                    <td className="font-mono text-[10px] text-forensic-muted max-w-[220px] truncate">{a.entry_hash}</td>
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
