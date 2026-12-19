import React from 'react';

interface LogoProps {
  compact?: boolean;
  light?: boolean;
  className?: string;
}

/** Custom NIRIKSHAK brand mark combining a forensic shield, verification checkmark, and optical analysis motif. */
export const NirikshakLogo: React.FC<LogoProps> = ({ compact = false, light = false, className = '' }) => {
  const primary = light ? '#FFFFFF' : '#142C49';
  const accent = light ? '#7DD3FC' : '#244B75';
  const check = '#16865B';

  return (
    <div className={`inline-flex items-center gap-2.5 select-none ${className}`}>
      <svg width={compact ? 32 : 38} height={compact ? 36 : 42} viewBox="0 0 40 44" fill="none" xmlns="http://www.w3.org/2000/svg" aria-hidden="true">
        {/* Shield silhouette */}
        <path
          d="M20 2L5 8V20.5C5 30.2 11.4 38.9 20 42C28.6 38.9 35 30.2 35 20.5V8L20 2Z"
          fill={light ? 'rgba(255,255,255,0.12)' : '#142C49'}
          stroke={light ? '#FFFFFF' : '#244B75'}
          strokeWidth="2"
        />
        {/* Inner optical reticle ring */}
        <circle cx="20" cy="20" r="8.5" stroke={accent === '#244B75' ? '#93C5FD' : accent} strokeWidth="1.6" strokeDasharray="3 2" />
        {/* Colour spectrum arcs (subtle scientific motif) */}
        <path d="M12.5 20A7.5 7.5 0 0 1 20 12.5" stroke="#D99A28" strokeWidth="1.8" strokeLinecap="round" />
        {/* Verification checkmark */}
        <path
          d="M15.8 20.4L18.8 23.4L24.8 17"
          stroke={light ? '#4ADE80' : '#34D399'}
          strokeWidth="2.4"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
        {/* Subtle bottom dot */}
        <circle cx="20" cy="33" r="1.4" fill={light ? '#CBD5E1' : '#93C5FD'} />
      </svg>
      {!compact && (
        <div className="leading-tight">
          <div className="flex items-baseline gap-1.5">
            <span className={`font-bold tracking-wider ${light ? 'text-white' : 'text-[#142C49] dark:text-white'} text-base`}>
              NIRIKSHAK
            </span>
            <span className={`text-[10px] font-medium ${light ? 'text-sky-200/90' : 'text-forensic-muted'}`}>
              निरीक्षक
            </span>
          </div>
          <p className={`text-[10px] tracking-wide uppercase ${light ? 'text-slate-300' : 'text-forensic-muted'}`}>
            MHA · NCB Forensic Companion
          </p>
        </div>
      )}
    </div>
  );
};
