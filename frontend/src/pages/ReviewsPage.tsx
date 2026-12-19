import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { ClipboardCheck, ExternalLink, MessageSquarePlus } from 'lucide-react';
import { toast } from 'sonner';
import { api } from '@/services/api';
import { EmptyState, OutcomeBadge, ReviewBadge, SkeletonBlock } from '@/components/common/Badges';
import { PageHeader, PageMotion } from '@/components/common/EnterpriseUI';
import type { ReviewItem } from '@/types';

export const ReviewsPage: React.FC = () => {
  const qc = useQueryClient();
  const [statusFilter, setStatusFilter] = useState('PENDING_REVIEW');
  const [selected, setSelected] = useState<ReviewItem | null>(null);
  const [comment, setComment] = useState('');
  const [decision, setDecision] = useState('CONFIRMED_PRESUMPTIVE');
  const [busy, setBusy] = useState(false);

  const { data, isLoading } = useQuery({
    queryKey: ['reviews-queue', statusFilter],
    queryFn: () => api.get<{ total: number; items: ReviewItem[] }>(`/reviews${statusFilter ? `?status=${statusFilter}` : ''}`),
  });

  const addAnnotation = async () => {
    if (!selected || !comment.trim()) return;
    setBusy(true);
    try {
      const updated = await api.post(`/reviews/${selected.id}/comment`, {
        comment,
        annotation_type: 'EXPERT_ANNOTATION',
      });
      setSelected(updated);
      setComment('');
      toast.success('Annotation added to audit trail.');
      qc.invalidateQueries({ queryKey: ['reviews-queue'] });
    } catch (err: any) {
      toast.error(err?.message || 'Failed to add annotation.');
    } finally {
      setBusy(false);
    }
  };

  const submitDecision = async (close = false) => {
    if (!selected) return;
    setBusy(true);
    try {
      await api.post(`/reviews/${selected.id}/decision`, {
        decision,
        comments: comment || `Decision recorded: ${decision}`,
        close_review: close,
      });
      toast.success('Review decision recorded.');
      setSelected(null);
      setComment('');
      qc.invalidateQueries({ queryKey: ['reviews-queue'] });
    } catch (err: any) {
      toast.error(err?.message || 'Failed to record decision.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <PageMotion>
      <PageHeader
        kicker="Quality Assurance Workflow"
        title="Forensic & Supervisor Review Queue"
        description="Submitted → Pending Review → Under Review → Reviewed → Closed. Machine-generated outcomes remain preserved immutably."
        actions={
          <select className="forensic-input w-48 text-xs" value={statusFilter} onChange={(e) => setStatusFilter(e.target.value)}>
            <option value="PENDING_REVIEW">Pending Review</option>
            <option value="UNDER_REVIEW">Under Review</option>
            <option value="REVIEWED">Reviewed</option>
            <option value="CLOSED">Closed</option>
            <option value="">All Reviews</option>
          </select>
        }
      />

      <div className="grid grid-cols-1 lg:grid-cols-5 gap-5">
        <div className="lg:col-span-3 forensic-card overflow-hidden">
          <div className="panel-header">
            <h2 className="text-sm font-bold text-forensic-text">Submissions</h2>
            <span className="rounded-full bg-forensic-surfaceAlt border px-2 py-0.5 font-mono text-[10.5px] font-bold text-forensic-muted tabular">
              {data?.total ?? 0} case(s)
            </span>
          </div>
          {isLoading ? (
            <div className="p-5 space-y-2">
              {[1, 2, 3, 4].map((n) => (
                <SkeletonBlock key={n} className="h-14" />
              ))}
            </div>
          ) : (data?.items || []).length === 0 ? (
            <EmptyState
              icon={<ClipboardCheck className="h-6 w-6" />}
              title="Queue is clear"
              description="No cases are currently awaiting action in this review stage."
            />
          ) : (
            <div className="divide-y">
              {data!.items.map((item) => {
                const active = selected?.id === item.id;
                return (
                  <button
                    key={item.id}
                    type="button"
                    onClick={() => setSelected(item)}
                    className={`relative w-full text-left px-4 py-3.5 transition-colors hover:bg-forensic-surfaceHover ${
                      active ? 'bg-blue-50/70 dark:bg-sky-950/35' : ''
                    }`}
                  >
                    {active && <span className="absolute left-0 top-0 bottom-0 w-1 bg-[#244B75] dark:bg-sky-400" />}
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-mono text-xs font-bold text-[#142C49] dark:text-sky-300 tabular">
                        {item.test?.evidence_id}
                      </span>
                      <div className="flex items-center gap-1.5">
                        <OutcomeBadge outcome={item.test?.machine_outcome} />
                        <ReviewBadge status={item.status} />
                      </div>
                    </div>
                    <p className="mt-1 text-[11px] text-forensic-muted truncate">
                      <span className="font-mono">{item.test?.case_number}</span> · {item.test?.officer_name} · {item.test?.testing_date} · {item.test?.kit_code}
                    </p>
                  </button>
                );
              })}
            </div>
          )}
        </div>

        <div className="lg:col-span-2 forensic-card p-5 space-y-4 h-fit sticky top-20">
          {!selected ? (
            <EmptyState
              icon={<ClipboardCheck className="h-6 w-6" />}
              title="No case selected"
              description="Select a submission from the queue to inspect details, add expert annotations, or record a review decision."
            />
          ) : (
            <>
              <div className="flex items-start justify-between gap-2 border-b pb-3">
                <div className="min-w-0">
                  <p className="font-mono text-sm font-bold text-forensic-text tabular">{selected.test?.evidence_id}</p>
                  <p className="text-[11px] text-forensic-muted truncate">{selected.test?.location_name}</p>
                </div>
                <Link to={`/evidence/${selected.test?.evidence_id}`} className="btn-secondary px-2.5 py-1.5 text-[11px] whitespace-nowrap">
                  Examine <ExternalLink className="h-3 w-3" />
                </Link>
              </div>
              <div className="flex flex-wrap gap-2">
                <OutcomeBadge outcome={selected.test?.machine_outcome} />
                <ReviewBadge status={selected.status} />
              </div>

              {(selected.expert_annotations || []).length > 0 && (
                <div className="space-y-2 max-h-48 overflow-y-auto pr-1">
                  {selected.expert_annotations.map((a, i) => (
                    <div key={i} className="rounded-lg border bg-forensic-surfaceAlt p-2.5 text-[11px]">
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold text-forensic-text">{a.author_name}</span>
                        <span className="font-mono text-[9.5px] text-forensic-muted">{a.author_operator_id}</span>
                      </div>
                      <p className="mt-1 text-forensic-text leading-snug">{a.comment}</p>
                    </div>
                  ))}
                </div>
              )}

              <div className="space-y-2.5 border-t pt-3">
                <label className="block text-xs font-semibold">Expert Annotation / Decision Remarks</label>
                <textarea
                  rows={3}
                  className="forensic-input text-xs"
                  value={comment}
                  onChange={(e) => setComment(e.target.value)}
                  placeholder="Document calibration review, image clarity notes, or rationale…"
                />
                <button onClick={addAnnotation} disabled={busy || !comment.trim()} className="btn-secondary w-full text-xs">
                  <MessageSquarePlus className="h-3.5 w-3.5" /> Add Annotation Only
                </button>
                <select className="forensic-input text-xs" value={decision} onChange={(e) => setDecision(e.target.value)}>
                  <option value="CONFIRMED_PRESUMPTIVE">Confirm Presumptive Result</option>
                  <option value="INCONCLUSIVE_UPHELD">Uphold Inconclusive Result</option>
                  <option value="RECAPTURE_REQUESTED">Request Recapture</option>
                  <option value="ESCALATED_LAB">Escalate for Lab Confirmation</option>
                  <option value="ANNOTATION_APPROVED">Approve Officer Annotation</option>
                  <option value="ANNOTATION_REJECTED">Reject Officer Annotation</option>
                </select>
                <div className="grid grid-cols-2 gap-2">
                  <button onClick={() => submitDecision(false)} disabled={busy} className="btn-primary text-xs">
                    Mark Reviewed
                  </button>
                  <button onClick={() => submitDecision(true)} disabled={busy} className="btn-secondary text-xs">
                    Review &amp; Close
                  </button>
                </div>
              </div>
            </>
          )}
        </div>
      </div>
    </PageMotion>
  );
};
