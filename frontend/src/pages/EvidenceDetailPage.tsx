import React, { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { motion } from 'framer-motion';
import { QRCodeSVG } from 'qrcode.react';
import {
  ArrowLeft,
  Copy,
  FileArchive,
  FileText,
  Printer,
  ShieldCheck,
} from 'lucide-react';
import { toast } from 'sonner';
import { api, authenticatedImageUrl } from '@/services/api';
import {
  EmptyState,
  IntegrityBadge,
  OutcomeBadge,
  ReviewBadge,
  ScientificDisclaimer,
  SkeletonBlock,
} from '@/components/common/Badges';
import { PageMotion } from '@/components/common/EnterpriseUI';
import { useAuthStore } from '@/store/useAuthStore';
import type { AuditEntry, ImageRecord } from '@/types';

const TABS = ['Overview', 'Images', 'Analysis', 'Digital Evidence', 'Audit Trail', 'Reviews'] as const;

export const EvidenceDetailPage: React.FC = () => {
  const { evidenceId } = useParams<{ evidenceId: string }>();
  const { user } = useAuthStore();
  const qc = useQueryClient();
  const [tab, setTab] = useState<(typeof TABS)[number]>('Overview');
  const [comment, setComment] = useState('');
  const [decision, setDecision] = useState('CONFIRMED_PRESUMPTIVE');
  const [saving, setSaving] = useState(false);

  const { data, isLoading } = useQuery({
    queryKey: ['evidence-detail', evidenceId],
    queryFn: () => api.get(`/evidence/${evidenceId}`),
    enabled: Boolean(evidenceId),
  });

  if (isLoading) {
    return (
      <div className="space-y-4">
        <SkeletonBlock className="h-28" />
        <SkeletonBlock className="h-80" />
      </div>
    );
  }
  if (!data) {
    return (
      <div className="forensic-card">
        <EmptyState
          icon={<FileText className="h-6 w-6" />}
          title="Evidence record not found"
          description="Verify the Evidence ID or confirm your role has permission to inspect this record."
        />
      </div>
    );
  }

  const origImg = (data.images || []).find((i: ImageRecord) => i.image_role === 'ORIGINAL');
  const calImg = [...(data.images || [])].reverse().find((i: ImageRecord) => i.image_role === 'CALIBRATED');
  const roiImg = [...(data.images || [])].reverse().find((i: ImageRecord) => i.image_role === 'ROI_CROP');
  const canReview = ['SUPERVISOR', 'FORENSIC_REVIEWER', 'SYSTEM_ADMINISTRATOR'].includes(user?.role.code || '');
  const openReview = (data.reviews || [])[0];

  const copyHash = (h: string) => {
    navigator.clipboard.writeText(h);
    toast.success('Copied digest to clipboard.');
  };

  const handleReviewDecision = async () => {
    if (!openReview) return;
    setSaving(true);
    try {
      await api.post(`/reviews/${openReview.id}/decision`, {
        decision,
        comments: comment || 'Reviewed via Evidence Detail console.',
      });
      toast.success('Review decision recorded & appended to audit trail.');
      setComment('');
      qc.invalidateQueries({ queryKey: ['evidence-detail', evidenceId] });
    } catch (err: any) {
      toast.error(err?.message || 'Failed to record review.');
    } finally {
      setSaving(false);
    }
  };

  return (
    <PageMotion>
      {/* Dossier Header */}
      <div className="forensic-card p-5 lg:p-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div className="min-w-0">
            <Link
              to={user?.role.code === 'FIELD_OFFICER' ? '/my-tests' : '/records'}
              className="no-print text-xs font-semibold text-[#244B75] hover:underline dark:text-sky-300 inline-flex items-center gap-1 mb-2"
            >
              <ArrowLeft className="h-3.5 w-3.5" /> Back to records
            </Link>
            <div className="flex flex-wrap items-center gap-2">
              <h1 className="font-mono text-xl lg:text-2xl font-bold tracking-tight text-forensic-text tabular">
                {data.evidence_id}
              </h1>
              <OutcomeBadge outcome={data.machine_outcome} size="md" />
              <IntegrityBadge status={data.verification?.overall_status || data.integrity_status} />
              <ReviewBadge status={data.review_status} />
            </div>
            <p className="mt-1.5 text-xs text-forensic-muted">
              Case <span className="font-mono font-semibold text-forensic-text">{data.case_number}</span> · Record v{data.record_version}
              {data.is_demo_record && (
                <span className="ml-2 rounded bg-amber-100 dark:bg-amber-950/60 px-1.5 py-0.5 text-[10px] font-bold text-[#A87212] dark:text-amber-300">
                  DEMO SYNTHETIC
                </span>
              )}
            </p>
          </div>
          <div className="no-print flex flex-wrap gap-2">
            <Link to={`/verify?evidence_id=${data.evidence_id}`} className="btn-primary text-xs">
              <ShieldCheck className="h-4 w-4" /> Verify
            </Link>
            {canReview && (
              <>
                <button onClick={() => api.download(`/evidence/${data.evidence_id}/export`, `NIRIKSHAK_${data.evidence_id}.zip`)} className="btn-secondary text-xs">
                  <FileArchive className="h-4 w-4" /> Export ZIP
                </button>
                <button onClick={() => api.download(`/evidence/${data.evidence_id}/report-pdf`, `NIRIKSHAK_${data.evidence_id}.pdf`)} className="btn-secondary text-xs">
                  <FileText className="h-4 w-4" /> PDF Report
                </button>
              </>
            )}
            <button onClick={() => window.print()} className="btn-secondary text-xs">
              <Printer className="h-4 w-4" /> Print
            </button>
          </div>
        </div>
      </div>

      <ScientificDisclaimer compact />

      {/* Underline Tab Bar with shared layoutId */}
      <div className="no-print flex overflow-x-auto border-b gap-1">
        {TABS.map((t) => {
          const active = tab === t;
          return (
            <button
              key={t}
              onClick={() => setTab(t)}
              className={`relative px-4 py-2.5 text-xs font-semibold whitespace-nowrap transition-colors ${
                active ? 'text-[#142C49] dark:text-sky-300' : 'text-forensic-muted hover:text-forensic-text'
              }`}
            >
              {t}
              {active && (
                <motion.span
                  layoutId="evidence-active-tab"
                  transition={{ duration: 0.2, ease: [0.22, 1, 0.36, 1] }}
                  className="absolute bottom-0 left-0 right-0 h-[2px] bg-[#142C49] dark:bg-sky-300"
                />
              )}
            </button>
          );
        })}
      </div>

      {/* TAB 1: OVERVIEW */}
      {tab === 'Overview' && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
          <div className="lg:col-span-2 forensic-card p-5 space-y-4">
            <h2 className="text-sm font-bold text-forensic-text">Case &amp; Acquisition Metadata</h2>
            <dl className="grid grid-cols-1 sm:grid-cols-2 gap-3 text-xs">
              {[
                ['Sample Reference', data.sample_reference_id || '—'],
                ['Officer', `${data.officer_name} (${data.officer_operator_id})`],
                ['Unit', data.unit_name || '—'],
                ['Testing Date / Time', `${data.testing_date} ${data.case?.testing_time || ''}`],
                ['Kit', `${data.kit_name} (${data.kit_code})`],
                ['Batch / Profile', `${data.kit_batch_number || '—'} · ${data.profile_version_label || 'No Profile'}`],
                ['Location', data.location_name],
                ['Location Source', data.location_source],
                ['Coordinates', data.location_snapshot?.latitude != null ? `${data.location_snapshot.latitude}, ${data.location_snapshot.longitude} (±${data.location_snapshot.accuracy_m}m)` : 'Not GPS-verified'],
                ['Machine vs Human Outcome', `${data.machine_outcome || '—'} / ${data.human_reviewed_outcome || 'Pending'}`],
              ].map(([k, v]) => (
                <div key={k} className="rounded-lg border bg-forensic-surfaceAlt p-3">
                  <dt className="text-[10px] font-semibold uppercase tracking-wider text-forensic-muted">{k}</dt>
                  <dd className="mt-0.5 font-medium text-forensic-text break-words tabular">{v}</dd>
                </div>
              ))}
            </dl>
            <p className="text-[11px] text-forensic-muted italic border-t pt-3">{data.timestamp_disclaimer}</p>
            {data.officer_observations && (
              <div className="rounded-lg border border-amber-200/80 bg-amber-50/60 dark:border-amber-800/60 dark:bg-amber-950/25 p-3.5 text-xs">
                <strong>Officer Observations:</strong> {data.officer_observations}
              </div>
            )}
          </div>

          <div className="forensic-card p-6 flex flex-col items-center justify-center text-center space-y-3.5">
            <div className="bg-white p-3.5 rounded-xl border shadow-sm">
              <QRCodeSVG value={`${window.location.origin}/verify?evidence_id=${data.evidence_id}`} size={146} fgColor="#142C49" />
            </div>
            <div>
              <p className="text-xs font-bold text-forensic-text">Evidence Verification QR</p>
              <p className="text-[11px] text-forensic-muted mt-1 max-w-[220px] leading-relaxed">
                Encodes only a non-sensitive Evidence ID verification URL — zero confidential case details.
              </p>
            </div>
          </div>
        </div>
      )}

      {/* TAB 2: IMAGES */}
      {tab === 'Images' && (
        <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
          {[
            { label: 'Original Immutable Image', img: origImg, note: 'Exact captured bytes hashed at capture time' },
            { label: 'Calibrated Analysis Copy', img: calImg, note: 'Perspective & illumination corrected copy' },
            { label: 'Extracted Reaction ROI', img: roiImg, note: 'Magnified zone sampled for CIELAB features' },
          ].map(({ label, img, note }) => (
            <div key={label} className="forensic-card p-4 space-y-3">
              <p className="text-xs font-bold text-forensic-text">{label}</p>
              <div className="aspect-[4/3] rounded-lg border bg-[#0A1422] flex items-center justify-center overflow-hidden">
                {img ? (
                  <img src={authenticatedImageUrl(img.url)} alt={label} className="h-full w-full object-contain" />
                ) : (
                  <span className="text-xs text-slate-400">Not available</span>
                )}
              </div>
              <p className="text-[11px] text-forensic-muted">{note}</p>
              {img && (
                <div className="flex items-center gap-1.5">
                  <code className="flex-1 truncate rounded-md bg-forensic-surfaceAlt border px-2 py-1 font-mono text-[10px]">
                    {img.sha256_hash}
                  </code>
                  <button onClick={() => copyHash(img.sha256_hash)} className="btn-secondary p-1.5" title="Copy SHA-256">
                    <Copy className="h-3 w-3" />
                  </button>
                </div>
              )}
            </div>
          ))}
        </div>
      )}

      {/* TAB 3: ANALYSIS */}
      {tab === 'Analysis' && (
        <div className="forensic-card p-5 space-y-4">
          {data.latest_analysis ? (
            <>
              <div className="flex flex-wrap items-center justify-between gap-2 border-b pb-3">
                <div>
                  <h2 className="text-sm font-bold">Colorimetric Classification Report</h2>
                  <p className="text-xs font-mono text-forensic-muted mt-0.5">
                    {data.latest_analysis.algorithm_version} · {data.latest_analysis.classifier_mode}
                  </p>
                </div>
                <OutcomeBadge outcome={data.latest_analysis.outcome} size="md" />
              </div>
              <div className="grid grid-cols-2 sm:grid-cols-4 gap-3 text-xs tabular">
                <div className="rounded-lg border bg-forensic-surfaceAlt p-3"><span className="text-[10px] uppercase text-forensic-muted">Image Quality</span><p className="font-bold mt-0.5">{data.latest_analysis.image_quality_status}</p></div>
                <div className="rounded-lg border bg-forensic-surfaceAlt p-3"><span className="text-[10px] uppercase text-forensic-muted">Calibration</span><p className="font-bold mt-0.5">{data.latest_analysis.calibration_status}</p></div>
                <div className="rounded-lg border bg-forensic-surfaceAlt p-3"><span className="text-[10px] uppercase text-forensic-muted">Match Score</span><p className="font-mono font-bold mt-0.5">{data.latest_analysis.confidence_score ?? 'N/A'}</p></div>
                <div className="rounded-lg border bg-forensic-surfaceAlt p-3"><span className="text-[10px] uppercase text-forensic-muted">Mean ΔE00 After</span><p className="font-mono font-bold text-[#16865B] mt-0.5">{data.latest_calibration?.mean_delta_e_after ?? '—'}</p></div>
              </div>
              <p className="text-xs leading-relaxed bg-forensic-surfaceAlt border rounded-xl p-4">{data.latest_analysis.decision_rationale}</p>
              {(data.latest_analysis.warnings || []).map((w: any, i: number) => (
                <div key={i} className="rounded-lg border border-amber-200 bg-amber-50 p-3 text-xs text-amber-950 dark:border-amber-800/80 dark:bg-amber-950/35 dark:text-amber-200">
                  <strong>{w.code}:</strong> {w.message}
                </div>
              ))}
            </>
          ) : (
            <EmptyState
              icon={<FileText className="h-6 w-6" />}
              title="No analysis recorded"
              description="Run colorimetric analysis from the field test workflow to populate this report."
            />
          )}
        </div>
      )}

      {/* TAB 4: DIGITAL EVIDENCE */}
      {tab === 'Digital Evidence' && (
        <div className="forensic-card p-5 space-y-4">
          <div className="flex items-center justify-between border-b pb-3">
            <h2 className="text-sm font-bold">Cryptographic Manifest &amp; Ed25519 Signature</h2>
            <IntegrityBadge status={data.verification?.overall_status} />
          </div>
          {data.manifest ? (
            <div className="space-y-3.5 text-xs">
              {[
                ['Original Image SHA-256', data.manifest.image_sha256],
                ['Canonical Manifest SHA-256', data.manifest.manifest_sha256],
                ['Signing Key ID', data.manifest.signature?.signing_key_id || '—'],
                ['Signature Algorithm', data.manifest.signature?.algorithm || 'Ed25519'],
                ['Ed25519 Signature (Base64)', data.manifest.signature?.signature_b64 || '—'],
              ].map(([k, v]) => (
                <div key={k}>
                  <span className="text-[10px] font-semibold uppercase tracking-wider text-forensic-muted">{k}</span>
                  <div className="mt-1 flex items-center gap-2">
                    <code className="flex-1 break-all rounded-lg border bg-forensic-surfaceAlt p-2.5 font-mono text-[11px]">{v}</code>
                    <button onClick={() => copyHash(v)} className="btn-secondary p-2" title="Copy"><Copy className="h-3.5 w-3.5" /></button>
                  </div>
                </div>
              ))}
              <p className="text-[11px] text-forensic-muted border-t pt-3 leading-relaxed">{data.verification?.limitations}</p>
            </div>
          ) : (
            <p className="text-xs text-forensic-muted py-6 text-center">This record has not yet been submitted and server-signed.</p>
          )}
        </div>
      )}

      {/* TAB 5: AUDIT TRAIL (Connected Timeline) */}
      {tab === 'Audit Trail' && (
        <div className="forensic-card overflow-hidden">
          <div className="panel-header">
            <h2 className="text-sm font-bold">Append-Only Hash-Chained Activity Timeline</h2>
            <IntegrityBadge status={data.verification?.checks?.audit_chain?.status} />
          </div>
          <div className="p-5">
            <ol className="relative border-l-2 border-slate-200 dark:border-slate-700 ml-2.5 space-y-5">
              {(data.audit_trail || []).map((e: AuditEntry) => (
                <li key={e.event_id} className="ml-5 text-xs space-y-1">
                  <span className="absolute -left-[9px] flex h-4 w-4 items-center justify-center rounded-full bg-[#142C49] ring-4 ring-forensic-surface dark:bg-sky-400" />
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="font-mono rounded bg-[#142C49] dark:bg-[#244B75] px-1.5 py-0.5 text-[10px] font-bold text-white tabular">
                        #{e.sequence_number}
                      </span>
                      <span className="font-bold text-forensic-text">{e.action}</span>
                      <span className="text-forensic-muted">by <span className="font-mono">{e.actor_operator_id || 'SYSTEM'}</span></span>
                    </div>
                    <span className="font-mono text-[10.5px] text-forensic-muted tabular">{new Date(e.occurred_at).toLocaleString()}</span>
                  </div>
                  <p className="font-mono text-[10px] text-forensic-muted truncate rounded bg-forensic-surfaceAlt border px-2 py-1">
                    hash: {e.entry_hash} ← prev: {e.previous_hash.slice(0, 16)}…
                  </p>
                </li>
              ))}
            </ol>
          </div>
        </div>
      )}

      {/* TAB 6: REVIEWS */}
      {tab === 'Reviews' && (
        <div className="space-y-4">
          {canReview && openReview && (
            <div className="no-print forensic-card p-5 space-y-3">
              <h2 className="text-sm font-bold">Record Supervisor / Forensic Review Decision</h2>
              <div className="grid grid-cols-1 md:grid-cols-3 gap-3">
                <select className="forensic-input text-xs" value={decision} onChange={(e) => setDecision(e.target.value)}>
                  <option value="CONFIRMED_PRESUMPTIVE">Confirm Presumptive Reading</option>
                  <option value="INCONCLUSIVE_UPHELD">Uphold Inconclusive Status</option>
                  <option value="RECAPTURE_REQUESTED">Request Recapture</option>
                  <option value="ESCALATED_LAB">Escalate for Lab Confirmation</option>
                  <option value="ANNOTATION_APPROVED">Approve Officer Annotation</option>
                  <option value="ANNOTATION_REJECTED">Reject Officer Annotation</option>
                </select>
                <input
                  className="forensic-input text-xs md:col-span-2"
                  placeholder="Enter forensic review remarks (machine outcome stays untouched)…"
                  value={comment}
                  onChange={(e) => setComment(e.target.value)}
                />
              </div>
              <button onClick={handleReviewDecision} disabled={saving} className="btn-primary text-xs">
                {saving ? 'Recording…' : 'Save Review Decision'}
              </button>
            </div>
          )}

          <div className="forensic-card divide-y">
            {(data.reviews || []).length === 0 ? (
              <EmptyState
                icon={<ShieldCheck className="h-6 w-6" />}
                title="No reviews recorded yet"
                description="Reviewer decisions and expert annotations will be preserved here chronologically."
              />
            ) : (
              data.reviews.map((r: any) => (
                <div key={r.id} className="p-5 space-y-2.5 text-xs">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <ReviewBadge status={r.status} />
                      {r.decision && <span className="font-bold text-forensic-text">{r.decision.replace(/_/g, ' ')}</span>}
                    </div>
                    <span className="text-forensic-muted font-medium">{r.reviewer_name || 'Unassigned'}</span>
                  </div>
                  {r.comments && <p className="text-forensic-text leading-relaxed">{r.comments}</p>}
                  {(r.expert_annotations || []).map((a: any, idx: number) => (
                    <div key={idx} className="rounded-lg bg-forensic-surfaceAlt border px-3 py-2 text-[11px]">
                      <strong>{a.author_name} ({a.type}):</strong> {a.comment}
                    </div>
                  ))}
                </div>
              ))
            )}
          </div>
        </div>
      )}
    </PageMotion>
  );
};
