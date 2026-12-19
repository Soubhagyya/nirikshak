import React, { useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { motion } from 'framer-motion';
import {
  ArrowLeft,
  ArrowRight,
  CheckCircle2,
  Eye,
  EyeOff,
  Lock,
  ShieldAlert,
  ShieldCheck,
  UserCheck,
} from 'lucide-react';
import { toast } from 'sonner';
import { NirikshakLogo } from '@/components/common/NirikshakLogo';
import { useAuthStore } from '@/store/useAuthStore';

const DEMO_ACCOUNTS = [
  { label: 'Field Officer', id: 'NCB-OFF-101', name: 'Insp. Arjun Mehta · Delhi', dot: 'bg-[#16865B]' },
  { label: 'Supervisor', id: 'NCB-SUP-201', name: 'Zonal Dir. Vikram Rao', dot: 'bg-[#244B75]' },
  { label: 'Forensic Reviewer', id: 'NCB-REV-301', name: 'Dr. Ananya Iyer · CFSL', dot: 'bg-[#D99A28]' },
  { label: 'Administrator', id: 'NCB-ADM-001', name: 'Karan Malhotra · HQ', dot: 'bg-[#142C49] dark:bg-sky-300' },
];

export const LoginPage: React.FC = () => {
  const { login } = useAuthStore();
  const navigate = useNavigate();
  const [identifier, setIdentifier] = useState('');
  const [password, setPassword] = useState('');
  const [showPw, setShowPw] = useState(false);
  const [remember, setRemember] = useState(true);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    if (!identifier.trim() || !password) {
      setError('Please enter both operator ID/email and password.');
      return;
    }
    setLoading(true);
    try {
      const user = await login(identifier.trim(), password, remember);
      toast.success(`Authenticated as ${user.full_name} (${user.role.name})`);
      if (user.role.code === 'FIELD_OFFICER') navigate('/dashboard');
      else if (user.role.code === 'FORENSIC_REVIEWER') navigate('/reviewer');
      else if (user.role.code === 'SYSTEM_ADMINISTRATOR') navigate('/admin');
      else navigate('/command');
    } catch (err: any) {
      setError(err?.message || 'Sign-in failed. Please verify your credentials.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen flex flex-col lg:flex-row bg-forensic-bg">
      {/* Left Institutional Brand Panel */}
      <div className="lg:w-[46%] bg-[#142C49] text-white p-8 lg:p-12 xl:p-14 flex flex-col justify-between relative overflow-hidden border-b lg:border-b-0 lg:border-r border-white/10">
        {/* Subtle technical grid */}
        <div
          className="pointer-events-none absolute inset-0 opacity-[0.055]"
          style={{
            backgroundImage:
              'linear-gradient(to right, rgba(255,255,255,0.6) 1px, transparent 1px), linear-gradient(to bottom, rgba(255,255,255,0.6) 1px, transparent 1px)',
            backgroundSize: '42px 42px',
          }}
        />
        {/* Corner optical crosshair motif */}
        <svg
          className="pointer-events-none absolute -right-24 -bottom-24 w-96 h-96 opacity-[0.07] text-sky-200"
          viewBox="0 0 200 200"
          fill="none"
          aria-hidden="true"
        >
          <circle cx="100" cy="100" r="78" stroke="currentColor" strokeWidth="1" strokeDasharray="4 4" />
          <circle cx="100" cy="100" r="52" stroke="currentColor" strokeWidth="1" />
          <line x1="100" y1="0" x2="100" y2="200" stroke="currentColor" strokeWidth="0.7" />
          <line x1="0" y1="100" x2="200" y2="100" stroke="currentColor" strokeWidth="0.7" />
        </svg>

        <motion.div
          initial={{ opacity: 0, y: 10 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.32, ease: [0.22, 1, 0.36, 1] }}
          className="relative z-10"
        >
          <NirikshakLogo light />

          <div className="mt-12 lg:mt-16 max-w-lg">
            <span className="inline-flex items-center gap-1.5 rounded-full border border-sky-300/30 bg-white/[0.06] px-3 py-1 text-[10.5px] font-semibold tracking-wider uppercase text-sky-200">
              <ShieldCheck className="h-3.5 w-3.5" /> MHA · NCB Problem Statement ID: 26231
            </span>
            <h1 className="mt-5 text-3xl lg:text-[34px] font-bold leading-[1.18] tracking-tight">
              Digital Field Drug Testing &amp; Forensic Evidence Platform
            </h1>
            <p className="mt-4 text-[13.5px] leading-relaxed text-slate-300">
              Works alongside existing colorimetric field-testing kits to deliver objective reference colour-card calibration, perceptual CIELAB analysis, offline-capable evidence capture, and cryptographically verifiable chains of custody.
            </p>

            <div className="mt-8 grid grid-cols-2 gap-3 text-xs">
              {[
                ['CIEDE2000', 'Reference Colour Calibration'],
                ['Ed25519', 'Signed Evidence Manifests'],
                ['SHA-256', 'Hash-Chained Audit Trail'],
                ['Offline-First', 'IndexedDB Sync Queue'],
              ].map(([k, v]) => (
                <div
                  key={k}
                  className="rounded-lg border border-white/12 bg-white/[0.05] px-3.5 py-3 backdrop-blur-[2px]"
                >
                  <p className="font-mono text-xs font-bold tracking-wide text-sky-300">{k}</p>
                  <p className="mt-0.5 text-[11px] text-slate-300">{v}</p>
                </div>
              ))}
            </div>
          </div>
        </motion.div>

        <div className="relative z-10 mt-10 flex flex-wrap items-center justify-between gap-2 text-[11px] text-slate-400 border-t border-white/12 pt-4">
          <span>Presumptive screening aid — not laboratory confirmation</span>
          <Link to="/verify" className="text-sky-300 hover:text-white inline-flex items-center gap-1 font-semibold transition-colors">
            Public Verification Portal <ArrowRight className="h-3 w-3" />
          </Link>
        </div>
      </div>

      {/* Right Sign-In Form */}
      <div className="flex-1 flex items-center justify-center p-6 lg:p-12">
        <motion.div
          initial={{ opacity: 0, y: 12 }}
          animate={{ opacity: 1, y: 0 }}
          transition={{ duration: 0.3, delay: 0.06, ease: [0.22, 1, 0.36, 1] }}
          className="w-full max-w-[430px] space-y-5"
        >
          <div className="forensic-card p-7 lg:p-8 shadow-elevated">
            <div className="flex items-center gap-2.5">
              <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-[#142C49]/[0.08] text-[#142C49] dark:bg-sky-400/15 dark:text-sky-300">
                <Lock className="h-4 w-4" />
              </div>
              <div>
                <h2 className="text-lg font-bold tracking-tight text-forensic-text">Operator Sign In</h2>
                <p className="text-[11px] text-forensic-muted">Secure role-based authentication</p>
              </div>
            </div>

            {error && (
              <div className="mt-4 rounded-lg border border-red-200 bg-red-50 px-3 py-2.5 text-xs font-medium text-[#B83232] dark:border-red-800/80 dark:bg-red-950/40 dark:text-red-300">
                {error}
              </div>
            )}

            <form onSubmit={handleSubmit} className="mt-6 space-y-4">
              <div>
                <label className="block text-xs font-semibold text-forensic-text mb-1.5">
                  Operator ID or Email
                </label>
                <input
                  type="text"
                  autoComplete="username"
                  value={identifier}
                  onChange={(e) => setIdentifier(e.target.value)}
                  className="forensic-input"
                  placeholder="e.g., NCB-OFF-101 or name@ncb-demo.gov.in"
                  required
                />
              </div>

              <div>
                <div className="flex items-center justify-between mb-1.5">
                  <label className="block text-xs font-semibold text-forensic-text">Password</label>
                  <Link to="/forgot-password" className="text-[11px] font-semibold text-[#244B75] hover:underline dark:text-sky-300">
                    Forgot password?
                  </Link>
                </div>
                <div className="relative">
                  <input
                    type={showPw ? 'text' : 'password'}
                    autoComplete="current-password"
                    value={password}
                    onChange={(e) => setPassword(e.target.value)}
                    className="forensic-input pr-10"
                    placeholder="Enter password"
                    required
                  />
                  <button
                    type="button"
                    onClick={() => setShowPw(!showPw)}
                    className="absolute right-2.5 top-1/2 -translate-y-1/2 text-forensic-muted hover:text-forensic-text"
                    aria-label={showPw ? 'Hide password' : 'Show password'}
                  >
                    {showPw ? <EyeOff className="h-4 w-4" /> : <Eye className="h-4 w-4" />}
                  </button>
                </div>
              </div>

              <label className="flex items-center gap-2 text-xs text-forensic-muted cursor-pointer select-none">
                <input
                  type="checkbox"
                  checked={remember}
                  onChange={(e) => setRemember(e.target.checked)}
                  className="rounded border-slate-300 text-[#142C49]"
                />
                Remember session on this registered device
              </label>

              <button type="submit" disabled={loading} className="btn-primary w-full py-2.5 text-sm">
                {loading ? 'Authenticating…' : 'Sign In Securely'}
              </button>
            </form>
          </div>

          {/* Local Demo Account Switcher */}
          <div className="forensic-card p-4 border-dashed">
            <div className="flex items-center justify-between mb-2.5">
              <span className="flex items-center gap-1.5 text-[10.5px] font-bold uppercase tracking-[0.07em] text-forensic-muted">
                <UserCheck className="h-3.5 w-3.5 text-[#D99A28]" /> Local Demo Accounts
              </span>
              <span className="rounded bg-amber-100 dark:bg-amber-950/60 px-1.5 py-0.5 text-[9.5px] font-bold text-[#A87212] dark:text-amber-300">
                DEMO_MODE
              </span>
            </div>
            <div className="grid grid-cols-2 gap-2">
              {DEMO_ACCOUNTS.map((acc) => {
                const active = identifier.toUpperCase() === acc.id;
                return (
                  <button
                    key={acc.id}
                    type="button"
                    onClick={() => {
                      setIdentifier(acc.id);
                      setPassword('Nirikshak@2026');
                    }}
                    className={`text-left rounded-lg border px-2.5 py-2 transition-all ${
                      active
                        ? 'border-[#244B75] bg-blue-50/70 dark:bg-sky-950/40 dark:border-sky-500/60'
                        : 'bg-forensic-surfaceAlt hover:border-[#244B75]/60'
                    }`}
                  >
                    <p className="flex items-center gap-1.5 text-[11px] font-semibold text-forensic-text">
                      <span className={`h-2 w-2 rounded-full ${acc.dot}`} />
                      {acc.label}
                    </p>
                    <p className="font-mono text-[10px] text-forensic-muted mt-0.5">{acc.id}</p>
                  </button>
                );
              })}
            </div>
            <p className="mt-2.5 text-[10.5px] text-forensic-muted">
              Shared demo password: <code className="font-mono font-semibold text-forensic-text">Nirikshak@2026</code> (local prototype only).
            </p>
          </div>
        </motion.div>
      </div>
    </div>
  );
};

export const ForgotPasswordPage: React.FC = () => {
  const [identifier, setIdentifier] = useState('');
  const [result, setResult] = useState<any>(null);
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    try {
      const { api } = await import('@/services/api');
      const data = await api.post('/auth/forgot-password', { identifier });
      setResult(data);
    } catch (err: any) {
      toast.error(err?.message || 'Unable to process request.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center p-6 bg-forensic-bg">
      <motion.div
        initial={{ opacity: 0, y: 10 }}
        animate={{ opacity: 1, y: 0 }}
        className="w-full max-w-md forensic-card p-7 shadow-elevated space-y-5"
      >
        <NirikshakLogo />
        <div className="border-t pt-4">
          <h1 className="text-lg font-bold tracking-tight">Password Recovery</h1>
          <p className="text-xs text-forensic-muted mt-1 leading-relaxed">
            Enter your Operator ID or official email to request a time-limited single-use reset token.
          </p>
        </div>
        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-xs font-semibold mb-1.5">Operator ID or Email</label>
            <input
              type="text"
              className="forensic-input"
              placeholder="NCB-OFF-101 or name@ncb-demo.gov.in"
              value={identifier}
              onChange={(e) => setIdentifier(e.target.value)}
              required
            />
          </div>
          <button type="submit" disabled={loading} className="btn-primary w-full py-2.5">
            {loading ? 'Issuing token…' : 'Request Reset Instructions'}
          </button>
        </form>
        {result && (
          <div className="rounded-lg border border-emerald-200 bg-emerald-50/90 p-3.5 text-xs text-emerald-950 dark:border-emerald-800 dark:bg-emerald-950/40 dark:text-emerald-200 space-y-2">
            <p className="flex items-start gap-2">
              <CheckCircle2 className="h-4 w-4 shrink-0 text-[#16865B] mt-0.5" />
              <span>{result.message}</span>
            </p>
            {result.demo_reset_token && (
              <div className="pt-1">
                <p className="font-semibold text-[11px] uppercase tracking-wide">Demo Reset Token:</p>
                <code className="block break-all rounded border bg-white/90 dark:bg-slate-900 p-2 font-mono text-[10.5px] mt-1">
                  {result.demo_reset_token}
                </code>
                <Link
                  to={`/reset-password?token=${encodeURIComponent(result.demo_reset_token)}`}
                  className="btn-primary mt-2.5 w-full text-xs"
                >
                  Continue to Reset Password
                </Link>
              </div>
            )}
          </div>
        )}
        <Link to="/login" className="flex items-center justify-center gap-1.5 text-xs font-semibold text-[#244B75] hover:underline dark:text-sky-300">
          <ArrowLeft className="h-3.5 w-3.5" /> Back to Sign In
        </Link>
      </motion.div>
    </div>
  );
};

export const ResetPasswordPage: React.FC = () => {
  const params = new URLSearchParams(window.location.search);
  const navigate = useNavigate();
  const [token, setToken] = useState(params.get('token') || '');
  const [newPassword, setNewPassword] = useState('');
  const [loading, setLoading] = useState(false);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setLoading(true);
    try {
      const { api } = await import('@/services/api');
      await api.post('/auth/reset-password', { token, new_password: newPassword });
      toast.success('Password updated successfully. Please sign in.');
      navigate('/login');
    } catch (err: any) {
      toast.error(err?.message || 'Reset failed.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <div className="min-h-screen flex items-center justify-center p-6 bg-forensic-bg">
      <motion.div
        initial={{ opacity: 0, y: 10 }}
        animate={{ opacity: 1, y: 0 }}
        className="w-full max-w-md forensic-card p-7 shadow-elevated space-y-5"
      >
        <NirikshakLogo />
        <div className="border-t pt-4">
          <h1 className="text-lg font-bold tracking-tight">Set New Password</h1>
          <p className="text-xs text-forensic-muted mt-1">All active sessions will be revoked upon update.</p>
        </div>
        <form onSubmit={handleSubmit} className="space-y-4">
          <div>
            <label className="block text-xs font-semibold mb-1.5">Reset Token</label>
            <input className="forensic-input font-mono text-xs" value={token} onChange={(e) => setToken(e.target.value)} required />
          </div>
          <div>
            <label className="block text-xs font-semibold mb-1.5">New Password (min 8 characters)</label>
            <input type="password" minLength={8} className="forensic-input" value={newPassword} onChange={(e) => setNewPassword(e.target.value)} required />
          </div>
          <button type="submit" disabled={loading} className="btn-primary w-full py-2.5">
            {loading ? 'Updating…' : 'Update Password'}
          </button>
        </form>
        <Link to="/login" className="flex items-center justify-center gap-1.5 text-xs font-semibold text-[#244B75] hover:underline dark:text-sky-300">
          <ArrowLeft className="h-3.5 w-3.5" /> Back to Sign In
        </Link>
      </motion.div>
    </div>
  );
};

export const AccessDeniedPage: React.FC = () => (
  <div className="min-h-[60vh] flex items-center justify-center p-6">
    <div className="forensic-card max-w-md p-8 text-center">
      <div className="mx-auto flex h-12 w-12 items-center justify-center rounded-xl bg-red-50 text-[#C74747] dark:bg-red-950/50">
        <ShieldAlert className="h-6 w-6" />
      </div>
      <h1 className="mt-4 text-lg font-bold tracking-tight">Access Denied</h1>
      <p className="mt-2 text-xs text-forensic-muted leading-relaxed">
        Your assigned role does not have authorisation to view this module. Access control is enforced strictly by server-side RBAC.
      </p>
      <Link to="/" className="btn-primary mt-5">Return to Dashboard</Link>
    </div>
  </div>
);
