import React, { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import {
  AlertTriangle,
  CheckCircle2,
  KeyRound,
  Search,
  ShieldAlert,
  ShieldCheck,
  Upload,
  XCircle,
} from 'lucide-react';
import { toast } from 'sonner';
import { api } from '@/services/api';
import { NirikshakLogo } from '@/components/common/NirikshakLogo';
import { IntegrityBadge } from '@/components/common/Badges';
import { PageMotion } from '@/components/common/EnterpriseUI';
import { useAuthStore } from '@/store/useAuthStore';
import type { VerificationReport } from '@/types';

export const VerifyEvidencePage: React.FC = () => {
  const { user } = useAuthStore();
  const [params] = useSearchParams();
  const [evidenceId, setEvidenceId] = useState(params.get('evidence_id') || '');
  const [report, setReport] = useState<VerificationReport | null>(null);
  const [loading, setLoading] = useState(false);

  const { data: keysData } = useQuery({
    queryKey: ['trusted-public-keys'],
    queryFn: () => api.get('/evidence/trusted-keys'),
  });

  const runVerify = async (id: string, simulateTamper?: string) => {
    const clean = id.trim();
    if (!clean) {
      toast.error('Please enter an Evidence ID.');
      return;
    }
    setLoading(true);
    try {
      const qs = simulateTamper ? `?simulate_tamper=${simulateTamper}` : '';
      const res = await api.post<VerificationReport>(`/evidence/${encodeURIComponent(clean)}/verify${qs}`);
      setReport(res);
      if (res.overall_status === 'VERIFIED') toast.success('Evidence verified intact.');
      else toast.error(`Verification alert: ${res.overall_status}`);
    } catch (err: any) {
      setReport(null);
      toast.error(err?.message || 'Verification failed.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    const pre = params.get('evidence_id');
    if (pre) runVerify(pre);
  }, [params]);

  const handlePackageUpload = async (e: React.ChangeEvent<HTMLInputElement>) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setLoading(true);
    try {
      const fd = new FormData();
      fd.append('file', file);
      const res = await api.post<VerificationReport>('/evidence/verify-package', fd);
      setReport(res);
      toast.info(`Package verification result: ${res.overall_status}`);
    } catch (err: any) {
      toast.error(err?.message || 'Package verification error.');
    } finally {
      setLoading(false);
    }
  };

  const checkRow = (label: string, status?: string, detail?: string) => {
    const ok = status === 'PASS' || status === 'VERIFIED';
    return (
      <div className="flex items-start justify-between gap-3 rounded-lg border bg-forensic-surfaceAlt px-4 py-3 text-xs">
        <div className="min-w-0">
          <p className="font-semibold text-forensic-text">{label}</p>
          {detail && <p className="font-mono text-[10.5px] text-forensic-muted break-all mt-0.5">{detail}</p>}
        </div>
        <span className={`inline-flex items-center gap-1 rounded-full px-2.5 py-0.5 text-[10px] font-bold shrink-0 ${
          ok ? 'bg-emerald-100 text-[#13744F] dark:bg-emerald-950/60 dark:text-emerald-300' : 'bg-red-100 text-[#B83232] dark:bg-red-950/60 dark:text-red-300'
        }`}>
          {ok ? <CheckCircle2 className="h-3 w-3" /> : <XCircle className="h-3 w-3" />}
          {status || 'UNKNOWN'}
        </span>
      </div>
    );
  };

  const content = (
    <PageMotion className="max-w-4xl mx-auto">
      <div className="relative overflow-hidden rounded-xl border border-navy-light/40 bg-[#142C49] text-white p-6 lg:p-8 shadow-elevated">
        <div
          className="pointer-events-none absolute inset-0 opacity-[0.06]"
          style={{
            backgroundImage:
              'linear-gradient(to right, rgba(255,255,255,0.6) 1px, transparent 1px), linear-gradient(to bottom, rgba(255,255,255,0.6) 1px, transparent 1px)',
            backgroundSize: '36px 36px',
          }}
        />
        <div className="relative z-10">
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div>
              <span className="inline-flex items-center gap-1.5 text-[10.5px] font-bold uppercase tracking-[0.12em] text-sky-300">
                <ShieldCheck className="h-4 w-4" /> Independent Cryptographic Verifier
              </span>
              <h1 className="mt-1 text-2xl font-bold tracking-tight">Verify Digital Evidence</h1>
              <p className="mt-1.5 text-xs text-slate-300 max-w-xl leading-relaxed">
                Validate original image SHA-256 digests, Ed25519 signatures strictly against NIRIKSHAK’s trusted public key registry, and append-only audit chain integrity.
              </p>
            </div>
            {!user && <Link to="/login" className="btn-secondary text-xs text-[#142C49]">Operator Sign In</Link>}
          </div>

          <div className="mt-6 grid grid-cols-1 md:grid-cols-3 gap-3">
            <div className="md:col-span-2 flex flex-col sm:flex-row gap-2">
              <div className="relative flex-1">
                <Search className="absolute left-3 top-1/2 -translate-y-1/2 h-4 w-4 text-slate-300" />
                <input
                  className="w-full rounded-lg border border-white/25 bg-white/10 pl-9 pr-3 py-2.5 text-sm text-white placeholder:text-slate-300 font-mono focus:outline-none focus:ring-2 focus:ring-sky-400"
                  placeholder="Enter Evidence ID (e.g., EVD-...)"
                  value={evidenceId}
                  onChange={(e) => setEvidenceId(e.target.value)}
                />
              </div>
              <button onClick={() => runVerify(evidenceId)} disabled={loading} className="btn-success px-5 py-2.5 whitespace-nowrap">
                {loading ? 'Checking…' : 'Verify Record'}
              </button>
            </div>
            <label className="flex items-center justify-center gap-2 rounded-lg border border-dashed border-sky-300/60 bg-white/[0.06] px-3 py-2.5 text-xs font-semibold text-sky-100 cursor-pointer hover:bg-white/[0.12] transition-colors">
              <Upload className="h-4 w-4" /> Verify Exported ZIP
              <input type="file" accept=".zip" className="hidden" onChange={handlePackageUpload} />
            </label>
          </div>
        </div>
      </div>

      {report && (
        <div className={`forensic-card p-6 space-y-5 border-2 shadow-elevated ${
          report.overall_status === 'VERIFIED' ? 'border-[#16865B]' : 'border-[#C74747]'
        }`}>
          <div className="flex flex-wrap items-center justify-between gap-3 border-b pb-4">
            <div className="flex items-center gap-3.5">
              {report.overall_status === 'VERIFIED' ? (
                <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-emerald-50 text-[#16865B] dark:bg-emerald-950/60">
                  <ShieldCheck className="h-7 w-7" />
                </div>
              ) : (
                <div className="flex h-12 w-12 items-center justify-center rounded-xl bg-red-50 text-[#C74747] dark:bg-red-950/60">
                  <ShieldAlert className="h-7 w-7" />
                </div>
              )}
              <div>
                <p className="text-[10.5px] font-bold uppercase tracking-wider text-forensic-muted">Verification Outcome</p>
                <h2 className="text-xl font-bold text-forensic-text">{report.overall_status}</h2>
                <p className="font-mono text-xs text-forensic-muted tabular">{report.evidence_id}</p>
              </div>
            </div>
            <div className="text-right text-[11px] text-forensic-muted tabular">
              <p>Checked: {new Date(report.verified_at).toLocaleString()}</p>
              {report.public_key_id && <p className="font-mono mt-0.5">{report.public_key_id}</p>}
            </div>
          </div>

          {report.is_simulation && (
            <div className="rounded-lg border border-amber-300 bg-amber-50 p-3 text-xs text-amber-950 dark:border-amber-700/60 dark:bg-amber-950/35 dark:text-amber-100 flex items-center gap-2">
              <AlertTriangle className="h-4 w-4 shrink-0 text-[#D99A28]" />
              <span><strong>Non-Destructive Tamper Simulation:</strong> Stored immutable database &amp; disk evidence were NOT altered.</span>
            </div>
          )}

          {report.manifest_payload && (
            <div className="rounded-xl border bg-forensic-surfaceAlt p-4 grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs">
              <div>
                <p className="text-[10px] font-semibold uppercase tracking-wider text-forensic-muted">Kit ID</p>
                <p className="font-mono font-semibold mt-0.5">{String(report.manifest_payload.kit_id || '—')}</p>
              </div>
              <div>
                <p className="text-[10px] font-semibold uppercase tracking-wider text-forensic-muted">Profile Version</p>
                <p className="font-mono font-semibold mt-0.5">{String(report.manifest_payload.analysis_profile_version || 'Unconfigured')}</p>
              </div>
              <div>
                <p className="text-[10px] font-semibold uppercase tracking-wider text-forensic-muted">Presumptive Result</p>
                <p className="font-semibold mt-0.5">{String(report.manifest_payload.analysis_result || '—')}</p>
              </div>
              <div>
                <p className="text-[10px] font-semibold uppercase tracking-wider text-forensic-muted">Classifier Mode</p>
                <p className="font-mono text-[10.5px] font-semibold mt-0.5">{String(report.manifest_payload.classifier_mode || '—')}</p>
              </div>
              {report.manifest_payload.privacy_notice && (
                <p className="col-span-full text-[10.5px] text-forensic-muted border-t pt-2">
                  {String(report.manifest_payload.privacy_notice)}
                </p>
              )}
            </div>
          )}

          {report.checks && (
            <div className="space-y-2.5">
              {checkRow('Original Image SHA-256 Digest', report.checks.image_hash?.status, report.checks.image_hash?.computed || report.checks.image_hash?.stored)}
              {checkRow('Canonical Manifest SHA-256', report.checks.manifest_hash?.status, report.checks.manifest_hash?.computed || report.checks.manifest_hash?.stored)}
              {checkRow('Ed25519 Signature (Trusted Key Registry)', report.checks.signature?.status, report.checks.signature?.key_fingerprint ? `Fingerprint: ${report.checks.signature.key_fingerprint}` : undefined)}
              {checkRow('Append-Only Audit Hash Chain', report.checks.audit_chain?.status, report.checks.audit_chain?.message || report.checks.audit_chain?.note)}
            </div>
          )}

          {evidenceId && (
            <div className="rounded-xl border border-dashed bg-forensic-surfaceAlt p-3.5 flex flex-wrap items-center justify-between gap-2 text-xs">
              <span className="font-semibold text-forensic-muted">Interactive Integrity Demo (non-destructive):</span>
              <div className="flex flex-wrap gap-2">
                <button onClick={() => runVerify(evidenceId, 'image_byte')} className="btn-secondary text-[11px] py-1.5">
                  Simulate 1-Byte Image Tamper
                </button>
                <button onClick={() => runVerify(evidenceId, 'manifest_field')} className="btn-secondary text-[11px] py-1.5">
                  Simulate Manifest Tamper
                </button>
                <button onClick={() => runVerify(evidenceId)} className="btn-primary text-[11px] py-1.5">
                  Re-Verify Clean Record
                </button>
              </div>
            </div>
          )}

          <p className="text-[11px] text-forensic-muted border-t pt-3 leading-relaxed">
            <strong>Verification Limitations:</strong> {report.limitations}
          </p>
        </div>
      )}

      <div className="forensic-card overflow-hidden">
        <div className="panel-header">
          <div className="flex items-center gap-2">
            <KeyRound className="h-4 w-4 text-[#244B75] dark:text-sky-300" />
            <h3 className="text-sm font-bold">Trusted Server Public Key Registry</h3>
          </div>
        </div>
        <div className="p-5 space-y-3">
          <p className="text-xs text-forensic-muted leading-relaxed">
            Packages never self-certify. Verifiers validate signatures strictly against the trusted public keys listed below — private signing keys never leave the server.
          </p>
          <div className="space-y-2.5">
            {(keysData?.keys || []).map((k: any) => (
              <div key={k.key_id} className="rounded-lg border bg-forensic-surfaceAlt p-3.5 text-xs space-y-1">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-mono font-bold text-[#142C49] dark:text-sky-300">{k.key_id} ({k.algorithm})</span>
                  <IntegrityBadge status={k.status === 'ACTIVE' ? 'VERIFIED' : k.status} />
                </div>
                <p className="font-mono text-[10px] text-forensic-muted break-all">SHA-256 Fingerprint: {k.fingerprint_sha256}</p>
              </div>
            ))}
          </div>
        </div>
      </div>
    </PageMotion>
  );

  if (!user) {
    return (
      <div className="min-h-screen bg-forensic-bg p-4 lg:p-8">
        <header className="max-w-4xl mx-auto mb-5 flex items-center justify-between">
          <NirikshakLogo />
        </header>
        <main>{content}</main>
      </div>
    );
  }
  return content;
};
