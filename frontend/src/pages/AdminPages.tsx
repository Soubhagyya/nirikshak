import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Building2, KeyRound, Package, Plus, Settings, Users } from 'lucide-react';
import { toast } from 'sonner';
import { api } from '@/services/api';
import { IntegrityBadge, SkeletonBlock } from '@/components/common/Badges';
import { PageHeader, PageMotion } from '@/components/common/EnterpriseUI';
import type { TestingKit, UnitInfo, UserProfile } from '@/types';

export const AdminDashboardPage: React.FC = () => {
  const qc = useQueryClient();
  const { data: ov } = useQuery({ queryKey: ['admin-ov'], queryFn: () => api.get('/analytics/overview') });
  const { data: users } = useQuery({ queryKey: ['admin-users'], queryFn: () => api.get<{ items: UserProfile[] }>('/admin/users') });
  const { data: kits } = useQuery({ queryKey: ['admin-kits'], queryFn: () => api.get<{ items: TestingKit[] }>('/kits?include_inactive=true') });
  const { data: keys } = useQuery({ queryKey: ['admin-keys'], queryFn: () => api.get('/admin/keys') });
  const { data: configs } = useQuery({ queryKey: ['admin-configs'], queryFn: () => api.get('/admin/configs') });
  const retentionCfg = (configs?.items || []).find((c: any) => c.key === 'retention_policy')?.value;
  const [retDays, setRetDays] = useState<number | ''>('');
  const effectiveRet = retDays === '' ? (retentionCfg?.evidence_retention_days ?? 2555) : retDays;

  const saveRetention = async () => {
    try {
      await api.put('/admin/configs/retention_policy', {
        value: { ...(retentionCfg || {}), evidence_retention_days: Number(effectiveRet) },
        description: 'Evidence retention policy in days.',
      });
      toast.success('Retention policy updated and logged in audit trail.');
      qc.invalidateQueries({ queryKey: ['admin-configs'] });
    } catch (err: any) {
      toast.error(err?.message || 'Failed to update retention policy.');
    }
  };

  return (
    <PageMotion>
      <PageHeader
        kicker="Platform Governance"
        title="System Administration Console"
        description="Manage operators, RBAC permissions, organisational units, versioned kit profiles, trusted signing keys, and retention policy."
      />
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {[
          { to: '/admin/users', icon: <Users className="h-5 w-5" />, title: 'Operators & Roles', val: `${users?.items?.length ?? '—'} Users` },
          { to: '/admin/units', icon: <Building2 className="h-5 w-5" />, title: 'Organisational Units', val: 'Zones & Units' },
          { to: '/admin/kits', icon: <Package className="h-5 w-5" />, title: 'Kits & Profiles', val: `${kits?.items?.length ?? '—'} Kits` },
          { to: '/admin/keys', icon: <KeyRound className="h-5 w-5" />, title: 'Trusted Signing Keys', val: `${keys?.items?.length ?? '—'} Active` },
        ].map((card) => (
          <Link key={card.to} to={card.to} className="forensic-card forensic-card-interactive p-5 flex items-center gap-4">
            <div className="flex h-11 w-11 shrink-0 items-center justify-center rounded-xl bg-[#142C49] dark:bg-[#244B75] text-white">
              {card.icon}
            </div>
            <div>
              <p className="text-[11px] font-semibold uppercase tracking-wider text-forensic-muted">{card.title}</p>
              <p className="text-lg font-bold text-forensic-text tabular mt-0.5">{card.val}</p>
            </div>
          </Link>
        ))}
      </div>
      <div className="grid grid-cols-1 lg:grid-cols-2 gap-4">
        <div className="forensic-card p-5 text-xs flex flex-wrap items-center justify-between gap-3">
          <div className="space-y-1">
            <p className="font-bold flex items-center gap-2 text-sm"><Settings className="h-4 w-4 text-[#244B75] dark:text-sky-300" /> Platform Integrity Snapshot</p>
            <p className="text-forensic-muted">
              Total Evidence Records: <strong className="text-forensic-text tabular">{ov?.total_tests ?? '—'}</strong> · Audit Chain: <strong className="text-forensic-text">{ov?.audit_chain_status ?? '—'}</strong>
            </p>
          </div>
          <IntegrityBadge status={ov?.audit_chain_status || 'PENDING'} />
        </div>
        <div className="forensic-card p-5 text-xs flex flex-wrap items-center justify-between gap-3">
          <div>
            <p className="font-bold text-sm">Evidence Retention Policy</p>
            <p className="text-forensic-muted mt-0.5">Archive duration (days) before eligibility for controlled review.</p>
          </div>
          <div className="flex items-center gap-2">
            <input
              type="number"
              min={365}
              max={7300}
              className="forensic-input w-24 text-xs font-mono tabular"
              value={effectiveRet}
              onChange={(e) => setRetDays(e.target.value ? Number(e.target.value) : '')}
            />
            <button onClick={saveRetention} className="btn-primary text-xs">Save Policy</button>
          </div>
        </div>
      </div>
    </PageMotion>
  );
};

export const AdminUsersPage: React.FC = () => {
  const qc = useQueryClient();
  const { data, isLoading } = useQuery({ queryKey: ['admin-users'], queryFn: () => api.get<{ items: UserProfile[] }>('/admin/users') });
  const { data: units } = useQuery({ queryKey: ['units-list'], queryFn: () => api.get<{ items: UnitInfo[] }>('/units') });
  const [form, setForm] = useState({ operator_id: '', email: '', full_name: '', password: '', role_code: 'FIELD_OFFICER', unit_id: '' });

  const createUser = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.post('/admin/users', { ...form, unit_id: form.unit_id || null });
      toast.success('Operator account created.');
      setForm({ operator_id: '', email: '', full_name: '', password: '', role_code: 'FIELD_OFFICER', unit_id: '' });
      qc.invalidateQueries({ queryKey: ['admin-users'] });
    } catch (err: any) {
      toast.error(err?.message || 'Failed to create user.');
    }
  };

  const toggleStatus = async (u: UserProfile) => {
    const next = u.status === 'ACTIVE' ? 'SUSPENDED' : 'ACTIVE';
    await api.patch(`/admin/users/${u.id}`, { status: next });
    toast.success(`Operator ${u.operator_id} set to ${next}`);
    qc.invalidateQueries({ queryKey: ['admin-users'] });
  };

  return (
    <PageMotion>
      <PageHeader kicker="Identity & Access Control" title="User & Role Management" description="Provision operator accounts, assign roles & units, and suspend/reactivate credentials." />
      <form onSubmit={createUser} className="forensic-card p-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-7 gap-2.5">
        <input className="forensic-input text-xs" placeholder="Operator ID (NCB-OFF-199)" value={form.operator_id} onChange={(e) => setForm({ ...form, operator_id: e.target.value })} required />
        <input className="forensic-input text-xs" placeholder="Full Name" value={form.full_name} onChange={(e) => setForm({ ...form, full_name: e.target.value })} required />
        <input type="email" className="forensic-input text-xs" placeholder="Email" value={form.email} onChange={(e) => setForm({ ...form, email: e.target.value })} required />
        <input type="password" minLength={8} className="forensic-input text-xs" placeholder="Temp Password" value={form.password} onChange={(e) => setForm({ ...form, password: e.target.value })} required />
        <select className="forensic-input text-xs" value={form.role_code} onChange={(e) => setForm({ ...form, role_code: e.target.value })}>
          <option value="FIELD_OFFICER">Field Officer</option>
          <option value="SUPERVISOR">Supervisor</option>
          <option value="FORENSIC_REVIEWER">Forensic Reviewer</option>
          <option value="SYSTEM_ADMINISTRATOR">System Admin</option>
        </select>
        <select className="forensic-input text-xs" value={form.unit_id} onChange={(e) => setForm({ ...form, unit_id: e.target.value })}>
          <option value="">Central HQ</option>
          {(units?.items || []).map((u) => <option key={u.id} value={u.id}>{u.code}</option>)}
        </select>
        <button type="submit" className="btn-primary text-xs"><Plus className="h-4 w-4" /> Add User</button>
      </form>
      <div className="forensic-card overflow-hidden">
        {isLoading ? (
          <SkeletonBlock className="h-40 m-4" />
        ) : (
          <div className="overflow-x-auto">
            <table className="forensic-table">
              <thead>
                <tr><th>Operator ID</th><th>Name / Email</th><th>Role</th><th>Unit</th><th>Status</th><th>Action</th></tr>
              </thead>
              <tbody>
                {(data?.items || []).map((u) => (
                  <tr key={u.id}>
                    <td className="font-mono font-bold text-[#142C49] dark:text-sky-300">{u.operator_id}</td>
                    <td><p className="font-semibold text-forensic-text">{u.full_name}</p><p className="text-[10.5px] text-forensic-muted">{u.email}</p></td>
                    <td>{u.role.name}</td>
                    <td className="font-mono text-[11px]">{u.unit?.code || 'HQ'}</td>
                    <td><span className={`font-bold text-[11px] ${u.status === 'ACTIVE' ? 'text-[#16865B]' : 'text-[#C74747]'}`}>{u.status}</span></td>
                    <td><button onClick={() => toggleStatus(u)} className="btn-secondary px-2.5 py-1 text-[10.5px]">{u.status === 'ACTIVE' ? 'Suspend' : 'Activate'}</button></td>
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

export const AdminUnitsPage: React.FC = () => {
  const qc = useQueryClient();
  const { data } = useQuery({ queryKey: ['units-list'], queryFn: () => api.get<{ items: UnitInfo[] }>('/units') });
  const [form, setForm] = useState({ code: '', name: '', zone: '', city: '', state: '' });

  const create = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.post('/admin/units', form);
      toast.success('Organisational unit created.');
      setForm({ code: '', name: '', zone: '', city: '', state: '' });
      qc.invalidateQueries({ queryKey: ['units-list'] });
    } catch (err: any) {
      toast.error(err?.message || 'Failed to add unit.');
    }
  };

  return (
    <PageMotion>
      <PageHeader kicker="Command Structure" title="Organisational Units" description="Configure zonal offices and forensic units." />
      <form onSubmit={create} className="forensic-card p-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-2.5">
        <input className="forensic-input text-xs" placeholder="Code (NCB-CHN)" value={form.code} onChange={(e) => setForm({ ...form, code: e.target.value })} required />
        <input className="forensic-input text-xs lg:col-span-2" placeholder="Unit Name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required />
        <input className="forensic-input text-xs" placeholder="Zone" value={form.zone} onChange={(e) => setForm({ ...form, zone: e.target.value })} required />
        <input className="forensic-input text-xs" placeholder="City" value={form.city} onChange={(e) => setForm({ ...form, city: e.target.value })} required />
        <button type="submit" className="btn-primary text-xs"><Plus className="h-4 w-4" /> Add Unit</button>
      </form>
      <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
        {(data?.items || []).map((u) => (
          <div key={u.id} className="forensic-card forensic-card-interactive p-5">
            <p className="font-mono text-xs font-bold text-[#244B75] dark:text-sky-300">{u.code}</p>
            <p className="text-sm font-bold text-forensic-text mt-1">{u.name}</p>
            <p className="text-xs text-forensic-muted mt-1">{u.zone} · {u.city}, {u.state}</p>
          </div>
        ))}
      </div>
    </PageMotion>
  );
};

export const AdminKitsPage: React.FC = () => {
  const qc = useQueryClient();
  const { data } = useQuery({ queryKey: ['admin-kits'], queryFn: () => api.get<{ items: TestingKit[] }>('/kits?include_inactive=true') });
  const [form, setForm] = useState({ kit_code: '', name: '', reagent_family: '', manufacturer: '', default_batch_number: '' });

  const createKit = async (e: React.FormEvent) => {
    e.preventDefault();
    try {
      await api.post('/admin/kits', { ...form, is_demo_kit: true });
      toast.success('Testing kit added to catalogue (marked DEMO until validated profile is attached).');
      setForm({ kit_code: '', name: '', reagent_family: '', manufacturer: '', default_batch_number: '' });
      qc.invalidateQueries({ queryKey: ['admin-kits'] });
    } catch (err: any) {
      toast.error(err?.message || 'Failed to add kit.');
    }
  };

  return (
    <PageMotion>
      <PageHeader
        kicker="Configuration Management"
        title="Testing Kit Catalogue & Versioned Profiles"
        description="Profiles are immutable once referenced by historical tests. Only approved profiles should be enabled in production mode."
      />
      <form onSubmit={createKit} className="forensic-card p-4 grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-6 gap-2.5">
        <input className="forensic-input text-xs" placeholder="Kit Code (KIT-FRD-01)" value={form.kit_code} onChange={(e) => setForm({ ...form, kit_code: e.target.value })} required />
        <input className="forensic-input text-xs lg:col-span-2" placeholder="Kit Name" value={form.name} onChange={(e) => setForm({ ...form, name: e.target.value })} required />
        <input className="forensic-input text-xs" placeholder="Reagent Family" value={form.reagent_family} onChange={(e) => setForm({ ...form, reagent_family: e.target.value })} required />
        <input className="forensic-input text-xs" placeholder="Default Batch" value={form.default_batch_number} onChange={(e) => setForm({ ...form, default_batch_number: e.target.value })} />
        <button type="submit" className="btn-primary text-xs"><Plus className="h-4 w-4" /> Register Kit</button>
      </form>
      <div className="space-y-4">
        {(data?.items || []).map((kit) => (
          <div key={kit.id} className="forensic-card p-5 space-y-3">
            <div className="flex flex-wrap items-start justify-between gap-2">
              <div>
                <p className="font-mono text-xs font-bold text-[#244B75] dark:text-sky-300">{kit.kit_code} · Batch {kit.default_batch_number}</p>
                <h2 className="text-base font-bold text-forensic-text">{kit.name}</h2>
                <p className="text-xs text-forensic-muted">{kit.reagent_family} · {kit.manufacturer}</p>
              </div>
              <span className={`rounded-full px-2.5 py-0.5 text-[10px] font-bold ${kit.is_demo_kit ? 'bg-amber-100 text-[#A87212] dark:bg-amber-950/60 dark:text-amber-300' : 'bg-emerald-100 text-[#13744F]'}`}>
                {kit.is_demo_kit ? 'DEMO SYNTHETIC' : 'PRODUCTION'}
              </span>
            </div>
            {(kit.profiles || []).map((prof) => (
              <div key={prof.id} className="rounded-xl border bg-forensic-surfaceAlt p-4 text-xs space-y-2.5">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-bold text-forensic-text">{prof.name}</span>
                  <span className="font-mono text-[11px] text-forensic-muted">Active: <strong className="text-forensic-text">{prof.active_version?.version_label || 'None'}</strong> ({prof.active_version?.validation_status})</span>
                </div>
                {prof.active_version?.reference_patches && prof.active_version.reference_patches.length > 0 && (
                  <div className="flex flex-wrap gap-2 pt-1">
                    {prof.active_version.reference_patches.map((p) => (
                      <div key={p.patch_code} className="flex items-center gap-1.5 rounded-md border bg-forensic-surface px-2 py-1 text-[10px]">
                        <span className="h-3.5 w-3.5 rounded-sm border" style={{ background: `rgb(${p.expected_r},${p.expected_g},${p.expected_b})` }} />
                        <span className="font-mono font-semibold">{p.patch_code}</span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            ))}
          </div>
        ))}
      </div>
    </PageMotion>
  );
};

export const AdminKeysPage: React.FC = () => {
  const { data } = useQuery({ queryKey: ['admin-keys'], queryFn: () => api.get('/admin/keys') });
  return (
    <PageMotion>
      <PageHeader
        kicker="Cryptographic Key Governance"
        title="Trusted Ed25519 Signing Keys"
        description="Public keys only. Private signing keys remain strictly server-side and should be migrated to an HSM/KMS for production deployment."
        icon={<KeyRound className="h-3.5 w-3.5" />}
      />
      <div className="space-y-4">
        {(data?.items || []).map((k: any) => (
          <div key={k.id} className="forensic-card p-5 space-y-2.5 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="font-mono font-bold text-sm text-[#142C49] dark:text-sky-300">{k.key_id}</span>
              <IntegrityBadge status={k.status === 'ACTIVE' ? 'VERIFIED' : k.status} />
            </div>
            <p className="text-forensic-muted">{k.description}</p>
            <p className="font-mono text-[11px] break-all text-forensic-text">Fingerprint: {k.fingerprint_sha256}</p>
            <pre className="rounded-lg border bg-forensic-surfaceAlt p-3.5 font-mono text-[10.5px] overflow-x-auto leading-relaxed">{k.public_key_pem}</pre>
          </div>
        ))}
      </div>
    </PageMotion>
  );
};
