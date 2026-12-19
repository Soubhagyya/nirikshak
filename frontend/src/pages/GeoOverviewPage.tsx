import React, { useState } from 'react';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { ExternalLink, MapPin } from 'lucide-react';
import { api } from '@/services/api';
import { EmptyState, OutcomeBadge } from '@/components/common/Badges';
import { PageHeader, PageMotion } from '@/components/common/EnterpriseUI';

const OUTCOME_COLOR: Record<string, string> = {
  POSITIVE: '#C74747',
  NEGATIVE: '#16865B',
  INCONCLUSIVE: '#D99A28',
  'MANUAL REVIEW REQUIRED': '#38BDF8',
  'INVALID IMAGE': '#F43F5E',
};

function projectIndia(lat: number, lon: number) {
  const minLat = 6.5, maxLat = 37.0, minLon = 68.0, maxLon = 97.5;
  const x = ((lon - minLon) / (maxLon - minLon)) * 460 + 20;
  const y = ((maxLat - lat) / (maxLat - minLat)) * 500 + 20;
  return { x: Math.max(15, Math.min(485, x)), y: Math.max(15, Math.min(525, y)) };
}

export const GeoOverviewPage: React.FC = () => {
  const [outcome, setOutcome] = useState('');
  const [selected, setSelected] = useState<any>(null);

  const { data } = useQuery({
    queryKey: ['geo-markers', outcome],
    queryFn: () => api.get(`/analytics/geo${outcome ? `?outcome=${encodeURIComponent(outcome)}` : ''}`),
  });

  const markers = data?.items || [];

  return (
    <PageMotion>
      <PageHeader
        kicker="Spatial Field Activity"
        title="Geographic Testing Overview"
        description={`Authorised GPS-annotated field-test markers (${markers.length} plotted). Sensitive case notes remain hidden.`}
        actions={
          <select className="forensic-input w-48 text-xs" value={outcome} onChange={(e) => setOutcome(e.target.value)}>
            <option value="">All Outcomes</option>
            <option value="POSITIVE">POSITIVE</option>
            <option value="NEGATIVE">NEGATIVE</option>
            <option value="INCONCLUSIVE">INCONCLUSIVE</option>
            <option value="MANUAL REVIEW REQUIRED">MANUAL REVIEW REQUIRED</option>
          </select>
        }
      />

      <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
        <div className="lg:col-span-2 rounded-xl border border-[#1F3A5F] bg-[#0D1E33] p-4 text-white overflow-hidden shadow-elevated">
          <div className="flex flex-wrap items-center justify-between gap-2 mb-3 text-[11px] text-slate-300">
            <span className="font-semibold tracking-wide">India Zone Coordinate Plot (Offline-Safe Vector Projection)</span>
            <span className="font-mono text-sky-300/80">6.5°–37°N · 68°–97.5°E</span>
          </div>
          <svg viewBox="0 0 500 540" className="w-full h-[420px] rounded-lg bg-[#142C49] border border-white/10">
            {[100, 200, 300, 400].map((gx) => (
              <line key={`x${gx}`} x1={gx} y1="0" x2={gx} y2="540" stroke="rgba(148,163,184,0.12)" strokeDasharray="3 3" />
            ))}
            {[100, 200, 300, 400].map((gy) => (
              <line key={`y${gy}`} x1="0" y1={gy} x2="500" y2={gy} stroke="rgba(148,163,184,0.12)" strokeDasharray="3 3" />
            ))}
            <path
              d="M170,40 L215,35 L255,65 L270,115 L310,140 L375,165 L425,180 L405,215 L360,220 L345,250 L315,285 L275,315 L250,355 L230,415 L210,485 L188,495 L165,435 L150,375 L125,310 L95,250 L105,205 L145,160 L150,110 Z"
              fill="rgba(36, 75, 117, 0.45)"
              stroke="rgba(125, 211, 252, 0.42)"
              strokeWidth="1.5"
            />
            {[
              { name: 'Delhi NCR', lat: 28.6, lon: 77.2 },
              { name: 'Mumbai', lat: 19.0, lon: 72.8 },
              { name: 'Bengaluru', lat: 13.0, lon: 77.6 },
              { name: 'Kolkata', lat: 22.5, lon: 88.3 },
            ].map((c) => {
              const p = projectIndia(c.lat, c.lon);
              return (
                <text key={c.name} x={p.x + 12} y={p.y + 4} fill="rgba(226,232,240,0.68)" fontSize="10" fontWeight="600">
                  {c.name}
                </text>
              );
            })}
            {markers.map((m: any) => {
              const p = projectIndia(m.latitude, m.longitude);
              const col = OUTCOME_COLOR[m.outcome] || '#38BDF8';
              const isSel = selected?.evidence_id === m.evidence_id;
              return (
                <g key={m.evidence_id} onClick={() => setSelected(m)} className="cursor-pointer">
                  <circle cx={p.x} cy={p.y} r={isSel ? 17 : 10} fill={col} opacity={isSel ? 0.3 : 0.2} />
                  {isSel && <circle cx={p.x} cy={p.y} r={11} fill="none" stroke={col} strokeWidth={1.2} opacity={0.8} />}
                  <circle cx={p.x} cy={p.y} r={isSel ? 7 : 5} fill={col} stroke="#FFFFFF" strokeWidth={1.5} />
                </g>
              );
            })}
          </svg>
          {/* Legend */}
          <div className="mt-3 flex flex-wrap gap-3 text-[10.5px] text-slate-300">
            {Object.entries(OUTCOME_COLOR).map(([lbl, col]) => (
              <span key={lbl} className="inline-flex items-center gap-1.5">
                <span className="h-2.5 w-2.5 rounded-full" style={{ background: col }} />
                {lbl}
              </span>
            ))}
          </div>
        </div>

        <div className="space-y-4">
          {selected && (
            <div className="forensic-card p-4 space-y-2 border-[#244B75] dark:border-sky-500/60 shadow-elevated">
              <div className="flex items-start justify-between gap-2">
                <span className="font-mono text-xs font-bold text-[#142C49] dark:text-sky-300 tabular">{selected.evidence_id}</span>
                <OutcomeBadge outcome={selected.outcome} />
              </div>
              <p className="text-xs font-semibold text-forensic-text">{selected.location_name}</p>
              <p className="font-mono text-[11px] text-forensic-muted tabular">
                {selected.latitude.toFixed(5)}, {selected.longitude.toFixed(5)} (±{selected.accuracy_m ?? '—'} m)
              </p>
              <p className="text-[11px] text-forensic-muted">{selected.unit_name} · {selected.testing_date}</p>
              <Link to={`/evidence/${selected.evidence_id}`} className="btn-primary w-full text-xs py-1.5 mt-1">
                Open Evidence Detail <ExternalLink className="h-3 w-3" />
              </Link>
            </div>
          )}

          <div className="forensic-card overflow-hidden">
            <div className="panel-header">
              <h2 className="text-xs font-bold uppercase tracking-wider text-forensic-muted">Plotted Sites</h2>
              <span className="font-mono text-[10.5px] text-forensic-muted tabular">{markers.length}</span>
            </div>
            {markers.length === 0 ? (
              <EmptyState
                icon={<MapPin className="h-5 w-5" />}
                title="No GPS markers"
                description="No records match the current outcome filter."
              />
            ) : (
              <div className="max-h-[320px] overflow-y-auto divide-y">
                {markers.map((m: any) => (
                  <button
                    key={m.evidence_id}
                    onClick={() => setSelected(m)}
                    className={`w-full text-left px-3.5 py-2.5 text-xs hover:bg-forensic-surfaceHover flex items-center justify-between gap-2 transition-colors ${
                      selected?.evidence_id === m.evidence_id ? 'bg-blue-50/70 dark:bg-sky-950/35' : ''
                    }`}
                  >
                    <div className="min-w-0">
                      <p className="truncate font-medium flex items-center gap-1.5 text-forensic-text">
                        <MapPin className="h-3.5 w-3.5 shrink-0" style={{ color: OUTCOME_COLOR[m.outcome] || '#64748B' }} />
                        {m.location_name}
                      </p>
                      <p className="font-mono text-[10px] text-forensic-muted mt-0.5 tabular">{m.evidence_id}</p>
                    </div>
                    <span className="font-mono text-[10px] text-forensic-muted shrink-0 tabular">±{m.accuracy_m ?? '—'}m</span>
                  </button>
                ))}
              </div>
            )}
          </div>
        </div>
      </div>
    </PageMotion>
  );
};
