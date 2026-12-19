import React from 'react';
import { motion } from 'framer-motion';

/** Subtle command-centre entrance animation wrapper respecting reduced motion. */
export const PageMotion: React.FC<{ children: React.ReactNode; className?: string }> = ({
  children,
  className = '',
}) => (
  <motion.div
    initial={{ opacity: 0, y: 7 }}
    animate={{ opacity: 1, y: 0 }}
    transition={{ duration: 0.24, ease: [0.22, 1, 0.36, 1] }}
    className={`space-y-5 ${className}`}
  >
    {children}
  </motion.div>
);

export const PanelMotion: React.FC<{
  children: React.ReactNode;
  delay?: number;
  className?: string;
}> = ({ children, delay = 0, className = '' }) => (
  <motion.div
    initial={{ opacity: 0, y: 8 }}
    animate={{ opacity: 1, y: 0 }}
    transition={{ duration: 0.26, delay, ease: [0.22, 1, 0.36, 1] }}
    className={className}
  >
    {children}
  </motion.div>
);

/** Consistent enterprise page header for all authenticated views. */
export const PageHeader: React.FC<{
  kicker?: string;
  title: string;
  description?: string;
  actions?: React.ReactNode;
  icon?: React.ReactNode;
}> = ({ kicker, title, description, actions, icon }) => (
  <div className="flex flex-col sm:flex-row sm:items-end sm:justify-between gap-3 pb-1">
    <div className="min-w-0">
      {kicker && (
        <p className="section-kicker mb-1 flex items-center gap-1.5">
          {icon}
          <span>{kicker}</span>
        </p>
      )}
      <h1 className="text-xl lg:text-[22px] font-bold tracking-tight text-forensic-text leading-tight">
        {title}
      </h1>
      {description && (
        <p className="mt-1 text-xs text-forensic-muted max-w-2xl leading-relaxed">
          {description}
        </p>
      )}
    </div>
    {actions && <div className="flex flex-wrap items-center gap-2 shrink-0">{actions}</div>}
  </div>
);

/** Unified forensic dark/light-aware Recharts tooltip. */
export const ForensicChartTooltip: React.FC<any> = ({ active, payload, label }) => {
  if (!active || !payload || payload.length === 0) return null;
  return (
    <div className="rounded-lg border border-slate-200 dark:border-[#304D73] bg-white/95 dark:bg-[#0E1B2D]/95 backdrop-blur-sm px-3 py-2 shadow-lg text-xs">
      {label !== undefined && label !== '' && (
        <p className="font-semibold text-[#142C49] dark:text-sky-200 mb-1 border-b border-slate-100 dark:border-white/10 pb-1">
          {label}
        </p>
      )}
      <div className="space-y-1">
        {payload.map((entry: any, idx: number) => (
          <div key={idx} className="flex items-center justify-between gap-4">
            <span className="inline-flex items-center gap-1.5 text-forensic-muted">
              <span
                className="h-2 w-2 rounded-full shrink-0"
                style={{ backgroundColor: entry.color || entry.payload?.fill || '#244B75' }}
              />
              {entry.name}
            </span>
            <span className="font-mono font-semibold text-forensic-text tabular">
              {typeof entry.value === 'number' ? entry.value.toLocaleString() : entry.value}
            </span>
          </div>
        ))}
      </div>
    </div>
  );
};
