import React from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  FlaskConical,
  HelpCircle,
  ShieldAlert,
  ShieldCheck,
  XCircle,
  Clock,
} from 'lucide-react';

export const OutcomeBadge: React.FC<{ outcome?: string | null; size?: 'sm' | 'md' }> = ({
  outcome,
  size = 'sm',
}) => {
  const val = (outcome || 'UNANALYSED').toUpperCase();
  const base = size === 'md' ? 'px-3 py-1 text-[11px] font-bold tracking-wide' : 'px-2.5 py-0.5 text-[10.5px] font-semibold tracking-wide';

  let cls = 'bg-slate-100 text-slate-700 border-slate-200 dark:bg-slate-800/80 dark:text-slate-200 dark:border-slate-700';
  let Icon = HelpCircle;

  if (val === 'POSITIVE') {
    cls = 'bg-red-50 text-[#B83232] border-red-200/90 dark:bg-red-950/55 dark:text-red-300 dark:border-red-800/80';
    Icon = AlertTriangle;
  } else if (val === 'NEGATIVE') {
    cls = 'bg-emerald-50 text-[#13744F] border-emerald-200/90 dark:bg-emerald-950/55 dark:text-emerald-300 dark:border-emerald-800/80';
    Icon = CheckCircle2;
  } else if (val === 'INCONCLUSIVE') {
    cls = 'bg-amber-50 text-[#A87212] border-amber-200/90 dark:bg-amber-950/55 dark:text-amber-300 dark:border-amber-800/80';
    Icon = HelpCircle;
  } else if (val === 'MANUAL REVIEW REQUIRED') {
    cls = 'bg-blue-50 text-[#1D4066] border-blue-200/90 dark:bg-blue-950/55 dark:text-sky-200 dark:border-blue-800/80';
    Icon = Clock;
  } else if (val === 'INVALID IMAGE') {
    cls = 'bg-rose-50 text-rose-800 border-rose-200/90 dark:bg-rose-950/55 dark:text-rose-300 dark:border-rose-800/80';
    Icon = XCircle;
  }

  return (
    <span className={`inline-flex items-center gap-1 rounded-full border whitespace-nowrap ${base} ${cls}`}>
      <Icon className="h-3 w-3 shrink-0" />
      {val}
    </span>
  );
};

export const IntegrityBadge: React.FC<{ status?: string | null }> = ({ status }) => {
  const val = (status || 'UNKNOWN').toUpperCase();
  if (val === 'VERIFIED' || val === 'SIGNED' || val === 'PASS' || val === 'ACTIVE') {
    return (
      <span className="inline-flex items-center gap-1 rounded-full border border-emerald-200/90 bg-emerald-50 px-2.5 py-0.5 text-[10.5px] font-semibold tracking-wide text-[#13744F] whitespace-nowrap dark:border-emerald-800/80 dark:bg-emerald-950/55 dark:text-emerald-300">
        <ShieldCheck className="h-3 w-3 shrink-0" /> {val}
      </span>
    );
  }
  if (val === 'UNSIGNED' || val === 'PENDING' || val === 'RECORD INCOMPLETE') {
    return (
      <span className="inline-flex items-center gap-1 rounded-full border border-amber-200/90 bg-amber-50 px-2.5 py-0.5 text-[10.5px] font-semibold tracking-wide text-[#A87212] whitespace-nowrap dark:border-amber-800/80 dark:bg-amber-950/55 dark:text-amber-300">
        <Clock className="h-3 w-3 shrink-0" /> {val}
      </span>
    );
  }
  return (
    <span className="inline-flex items-center gap-1 rounded-full border border-red-200/90 bg-red-50 px-2.5 py-0.5 text-[10.5px] font-semibold tracking-wide text-[#B83232] whitespace-nowrap dark:border-red-800/80 dark:bg-red-950/55 dark:text-red-300">
      <ShieldAlert className="h-3 w-3 shrink-0" /> {val}
    </span>
  );
};

export const ReviewBadge: React.FC<{ status?: string | null }> = ({ status }) => {
  const val = (status || 'NOT_SUBMITTED').replace(/_/g, ' ');
  const map: Record<string, string> = {
    'PENDING REVIEW': 'bg-amber-50/90 text-[#A87212] border-amber-200/90 dark:bg-amber-950/50 dark:text-amber-300 dark:border-amber-800/80',
    'UNDER REVIEW': 'bg-blue-50/90 text-[#1D4066] border-blue-200/90 dark:bg-blue-950/50 dark:text-sky-200 dark:border-blue-800/80',
    'REVIEWED': 'bg-emerald-50/90 text-[#13744F] border-emerald-200/90 dark:bg-emerald-950/50 dark:text-emerald-300 dark:border-emerald-800/80',
    'CLOSED': 'bg-slate-100 text-slate-700 border-slate-300/80 dark:bg-slate-800/80 dark:text-slate-300 dark:border-slate-700',
    'SUBMITTED': 'bg-sky-50 text-sky-800 border-sky-200/90 dark:bg-sky-950/50 dark:text-sky-300 dark:border-sky-800/80',
  };
  return (
    <span className={`inline-flex items-center rounded-md border px-2 py-0.5 text-[10.5px] font-semibold tracking-wide whitespace-nowrap ${map[val] || 'bg-slate-50 text-slate-600 border-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:border-slate-700'}`}>
      {val}
    </span>
  );
};

export const DemoModeBanner: React.FC = () => (
  <div className="no-print flex items-center justify-center gap-2 bg-[#0E2036] px-3 py-1.5 text-[11px] font-medium text-amber-200/95 border-b border-white/10">
    <span className="inline-flex items-center gap-1 rounded bg-amber-400/15 border border-amber-300/30 px-1.5 py-0.2 text-[9.5px] font-bold tracking-widest uppercase text-amber-200">
      <FlaskConical className="h-3 w-3 shrink-0" /> DEMO
    </span>
    <span className="truncate">
      Synthetic demonstration profiles &amp; sample fixtures are active. Not scientifically validated for live enforcement.
    </span>
  </div>
);

export const ScientificDisclaimer: React.FC<{ compact?: boolean }> = ({ compact = false }) => (
  <div className={`flex items-start gap-2.5 rounded-lg border border-amber-300/80 bg-amber-50/85 text-amber-950 dark:border-amber-700/50 dark:bg-amber-950/35 dark:text-amber-100 ${compact ? 'px-3.5 py-2.5 text-xs' : 'p-4 text-[13px]'}`}>
    <AlertTriangle className="h-4 w-4 shrink-0 mt-0.5 text-[#D99A28]" />
    <p className="leading-snug">
      <strong className="font-semibold">Presumptive field-test result only. Laboratory confirmatory testing is required.</strong>{' '}
      {!compact && 'NIRIKSHAK supports objective documentation alongside existing colorimetric test kits and does not independently identify chemical substances.'}
    </p>
  </div>
);

export const StatCard: React.FC<{
  title: string;
  value: string | number;
  subtitle?: string;
  icon: React.ReactNode;
  accent?: 'navy' | 'success' | 'warning' | 'danger' | 'blue';
}> = ({ title, value, subtitle, icon, accent = 'navy' }) => {
  const accentStyles = {
    navy: {
      bar: 'bg-[#142C49] dark:bg-sky-400',
      icon: 'bg-[#142C49]/[0.08] text-[#142C49] dark:bg-sky-400/15 dark:text-sky-300',
    },
    blue: {
      bar: 'bg-[#244B75] dark:bg-blue-400',
      icon: 'bg-[#244B75]/[0.09] text-[#244B75] dark:bg-blue-400/15 dark:text-blue-300',
    },
    success: {
      bar: 'bg-[#16865B] dark:bg-emerald-400',
      icon: 'bg-[#16865B]/[0.10] text-[#16865B] dark:bg-emerald-400/15 dark:text-emerald-300',
    },
    warning: {
      bar: 'bg-[#D99A28] dark:bg-amber-400',
      icon: 'bg-[#D99A28]/[0.14] text-[#B47D15] dark:bg-amber-400/15 dark:text-amber-300',
    },
    danger: {
      bar: 'bg-[#C74747] dark:bg-red-400',
      icon: 'bg-[#C74747]/[0.10] text-[#C74747] dark:bg-red-400/15 dark:text-red-300',
    },
  };
  const s = accentStyles[accent];

  return (
    <div className="forensic-card forensic-card-interactive relative overflow-hidden p-4 pl-5">
      <span className={`absolute left-0 top-0 bottom-0 w-1 ${s.bar}`} aria-hidden="true" />
      <div className="flex items-start justify-between gap-3">
        <div className="min-w-0">
          <p className="text-[10.5px] font-semibold uppercase tracking-[0.07em] text-forensic-muted truncate">
            {title}
          </p>
          <p className="mt-1.5 text-[26px] font-bold leading-none tracking-tight text-forensic-text tabular">
            {value}
          </p>
          {subtitle && (
            <p className="mt-1.5 text-[11px] text-forensic-muted leading-snug truncate">
              {subtitle}
            </p>
          )}
        </div>
        <div className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-lg ${s.icon}`}>
          {icon}
        </div>
      </div>
    </div>
  );
};

export const SkeletonBlock: React.FC<{ className?: string }> = ({ className = 'h-24 w-full' }) => (
  <div className={`animate-pulse rounded-lg bg-slate-200/75 dark:bg-slate-800/80 ${className}`} />
);

export const EmptyState: React.FC<{
  icon: React.ReactNode;
  title: string;
  description: string;
  action?: React.ReactNode;
}> = ({ icon, title, description, action }) => (
  <div className="flex flex-col items-center justify-center px-6 py-14 text-center">
    <div className="mb-3.5 flex h-12 w-12 items-center justify-center rounded-xl border border-dashed border-slate-300 dark:border-slate-700 bg-forensic-surfaceAlt text-forensic-muted">
      {icon}
    </div>
    <h3 className="text-sm font-semibold text-forensic-text">{title}</h3>
    <p className="mt-1 max-w-sm text-xs text-forensic-muted leading-relaxed">{description}</p>
    {action && <div className="mt-4">{action}</div>}
  </div>
);
