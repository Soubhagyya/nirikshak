import React, { useEffect, useState } from 'react';
import { Link, NavLink, Outlet, useLocation, useNavigate } from 'react-router-dom';
import { AnimatePresence, motion } from 'framer-motion';
import {
  Activity,
  BarChart3,
  Bell,
  Building2,
  ChevronRight,
  ClipboardCheck,
  Clock,
  Database,
  FileSearch,
  FlaskConical,
  History,
  KeyRound,
  LayoutDashboard,
  LogOut,
  MapPin,
  Menu,
  Moon,
  Package,
  PlusCircle,
  RefreshCw,
  ScrollText,
  Settings,
  ShieldCheck,
  Smartphone,
  Sun,
  Users,
  Wifi,
  WifiOff,
  X,
} from 'lucide-react';
import { useQuery } from '@tanstack/react-query';
import { NirikshakLogo } from '@/components/common/NirikshakLogo';
import { DemoModeBanner } from '@/components/common/Badges';
import { useAuthStore } from '@/store/useAuthStore';
import { api } from '@/services/api';
import { toast } from 'sonner';
import type { RoleCode } from '@/types';

interface NavItem {
  to: string;
  label: string;
  icon: React.ReactNode;
  roles: RoleCode[];
  highlight?: boolean;
}

const NAV_GROUPS: Array<{ title: string; items: NavItem[] }> = [
  {
    title: 'Field Operations',
    items: [
      { to: '/dashboard', label: 'Officer Dashboard', icon: <LayoutDashboard className="h-4 w-4 shrink-0" />, roles: ['FIELD_OFFICER'] },
      { to: '/field-test/new', label: 'Start New Field Test', icon: <PlusCircle className="h-4 w-4 shrink-0" />, roles: ['FIELD_OFFICER', 'SUPERVISOR', 'SYSTEM_ADMINISTRATOR'], highlight: true },
      { to: '/my-tests', label: 'My Test History', icon: <History className="h-4 w-4 shrink-0" />, roles: ['FIELD_OFFICER', 'SUPERVISOR'] },
      { to: '/offline-records', label: 'Offline Queue', icon: <Database className="h-4 w-4 shrink-0" />, roles: ['FIELD_OFFICER', 'SUPERVISOR', 'SYSTEM_ADMINISTRATOR'] },
      { to: '/device-health', label: 'Device Health', icon: <Smartphone className="h-4 w-4 shrink-0" />, roles: ['FIELD_OFFICER', 'SUPERVISOR', 'FORENSIC_REVIEWER', 'SYSTEM_ADMINISTRATOR'] },
    ],
  },
  {
    title: 'Command & Forensics',
    items: [
      { to: '/command', label: 'Command Dashboard', icon: <LayoutDashboard className="h-4 w-4 shrink-0" />, roles: ['SUPERVISOR', 'SYSTEM_ADMINISTRATOR'] },
      { to: '/reviewer', label: 'Reviewer Dashboard', icon: <FlaskConical className="h-4 w-4 shrink-0" />, roles: ['FORENSIC_REVIEWER'] },
      { to: '/records', label: 'All Evidence Records', icon: <FileSearch className="h-4 w-4 shrink-0" />, roles: ['SUPERVISOR', 'FORENSIC_REVIEWER', 'SYSTEM_ADMINISTRATOR'] },
      { to: '/reviews', label: 'Review Queue', icon: <ClipboardCheck className="h-4 w-4 shrink-0" />, roles: ['SUPERVISOR', 'FORENSIC_REVIEWER', 'SYSTEM_ADMINISTRATOR'] },
      { to: '/analytics', label: 'Analytics & Reports', icon: <BarChart3 className="h-4 w-4 shrink-0" />, roles: ['SUPERVISOR', 'FORENSIC_REVIEWER', 'SYSTEM_ADMINISTRATOR'] },
      { to: '/geo-overview', label: 'Geographic Overview', icon: <MapPin className="h-4 w-4 shrink-0" />, roles: ['SUPERVISOR', 'FORENSIC_REVIEWER', 'SYSTEM_ADMINISTRATOR'] },
    ],
  },
  {
    title: 'Integrity & Verification',
    items: [
      { to: '/verify', label: 'Verify Digital Evidence', icon: <ShieldCheck className="h-4 w-4 shrink-0" />, roles: ['FIELD_OFFICER', 'SUPERVISOR', 'FORENSIC_REVIEWER', 'SYSTEM_ADMINISTRATOR'] },
      { to: '/audit', label: 'Audit Hash Chain', icon: <ScrollText className="h-4 w-4 shrink-0" />, roles: ['SUPERVISOR', 'FORENSIC_REVIEWER', 'SYSTEM_ADMINISTRATOR'] },
    ],
  },
  {
    title: 'Administration',
    items: [
      { to: '/admin', label: 'Admin Console', icon: <Settings className="h-4 w-4 shrink-0" />, roles: ['SYSTEM_ADMINISTRATOR'] },
      { to: '/admin/users', label: 'Users & Roles', icon: <Users className="h-4 w-4 shrink-0" />, roles: ['SYSTEM_ADMINISTRATOR'] },
      { to: '/admin/units', label: 'Org Units', icon: <Building2 className="h-4 w-4 shrink-0" />, roles: ['SYSTEM_ADMINISTRATOR'] },
      { to: '/admin/kits', label: 'Kits & Profiles', icon: <Package className="h-4 w-4 shrink-0" />, roles: ['SYSTEM_ADMINISTRATOR'] },
      { to: '/admin/keys', label: 'Trusted Signing Keys', icon: <KeyRound className="h-4 w-4 shrink-0" />, roles: ['SYSTEM_ADMINISTRATOR'] },
    ],
  },
];

const ROUTE_TITLES: Record<string, string> = {
  '/dashboard': 'Officer Dashboard',
  '/field-test/new': 'New Field Test',
  '/my-tests': 'My Test History',
  '/offline-records': 'Offline Queue',
  '/device-health': 'Device Health',
  '/command': 'Command Dashboard',
  '/reviewer': 'Reviewer Dashboard',
  '/records': 'Evidence Records',
  '/reviews': 'Review Queue',
  '/analytics': 'Analytics & Reports',
  '/geo-overview': 'Geographic Overview',
  '/verify': 'Verify Evidence',
  '/audit': 'Audit Hash Chain',
  '/notifications': 'Notifications',
  '/profile': 'Operator Profile',
  '/admin': 'Admin Console',
  '/admin/users': 'Users & Roles',
  '/admin/units': 'Organisational Units',
  '/admin/kits': 'Kits & Profiles',
  '/admin/keys': 'Trusted Signing Keys',
};

export const AppLayout: React.FC = () => {
  const {
    user,
    demoMode,
    darkMode,
    isOnline,
    isSyncing,
    pendingOfflineCount,
    toggleDarkMode,
    logout,
    setOnline,
    syncPendingDrafts,
  } = useAuthStore();
  const navigate = useNavigate();
  const location = useLocation();
  const [sidebarOpen, setSidebarOpen] = useState(false);
  const [clock, setClock] = useState(() => new Date());

  useEffect(() => {
    const timer = setInterval(() => setClock(new Date()), 30000);
    return () => clearInterval(timer);
  }, []);

  useEffect(() => {
    const onOnline = () => {
      setOnline(true);
      toast.success('Connectivity restored — checking pending offline evidence queue.');
    };
    const onOffline = () => {
      setOnline(false);
      toast.warning('Offline mode active — drafts will be preserved locally in IndexedDB.');
    };
    window.addEventListener('online', onOnline);
    window.addEventListener('offline', onOffline);
    return () => {
      window.removeEventListener('online', onOnline);
      window.removeEventListener('offline', onOffline);
    };
  }, [setOnline]);

  const { data: notifData } = useQuery({
    queryKey: ['notifications-count'],
    queryFn: () => api.get('/notifications'),
    refetchInterval: 30000,
    enabled: Boolean(user && isOnline),
  });

  const handleLogout = async () => {
    await logout();
    navigate('/login');
  };

  const handleManualSync = async () => {
    if (!isOnline) {
      toast.error('Cannot synchronise while offline.');
      return;
    }
    const res = await syncPendingDrafts();
    if (res.synced > 0) toast.success(`Synchronised ${res.synced} offline record(s).`);
    else if (res.failed > 0) toast.error(`${res.failed} record(s) failed to sync.`);
    else toast.info('All local records are already synchronised.');
  };

  if (!user) return null;
  const roleCode = user.role.code;

  const pageLabel = location.pathname.startsWith('/evidence/')
    ? `Evidence ${location.pathname.split('/')[2]}`
    : ROUTE_TITLES[location.pathname] || 'Workspace';

  const sidebarContent = (
    <div className="flex h-full flex-col bg-[#142C49] text-slate-100 border-r border-white/[0.06]">
      <div className="flex h-16 items-center justify-between px-4 border-b border-white/[0.08] bg-[#0F233B]">
        <Link to="/" onClick={() => setSidebarOpen(false)}>
          <NirikshakLogo light />
        </Link>
        <button
          onClick={() => setSidebarOpen(false)}
          className="lg:hidden rounded-lg p-1.5 text-slate-300 hover:bg-white/10"
          aria-label="Close sidebar"
        >
          <X className="h-5 w-5" />
        </button>
      </div>

      <div className="flex-1 overflow-y-auto px-3 py-4 space-y-5">
        {NAV_GROUPS.map((group) => {
          const visible = group.items.filter((it) => it.roles.includes(roleCode));
          if (visible.length === 0) return null;
          return (
            <div key={group.title}>
              <p className="px-3 mb-1.5 text-[9.5px] font-bold uppercase tracking-[0.12em] text-slate-400/85">
                {group.title}
              </p>
              <nav className="space-y-0.5">
                {visible.map((item) => (
                  <NavLink
                    key={item.to}
                    to={item.to}
                    end={item.to === '/admin'}
                    onClick={() => setSidebarOpen(false)}
                    className={({ isActive }) =>
                      `group relative flex items-center gap-2.5 rounded-lg px-3 py-2 text-[12.5px] font-medium transition-all duration-150 ${
                        item.highlight
                          ? isActive
                            ? 'bg-[#16865B] text-white shadow-sm ring-1 ring-emerald-300/40'
                            : 'bg-[#16865B]/90 text-white hover:bg-[#16865B] shadow-sm'
                          : isActive
                            ? 'bg-[#244B75] text-white shadow-sm'
                            : 'text-slate-300/90 hover:bg-white/[0.08] hover:text-white'
                      }`
                    }
                  >
                    {({ isActive }) => (
                      <>
                        {isActive && !item.highlight && (
                          <span className="absolute left-0 top-1.5 bottom-1.5 w-[3px] rounded-r bg-sky-300" aria-hidden="true" />
                        )}
                        <span className={isActive || item.highlight ? 'text-white' : 'text-slate-400 group-hover:text-sky-200'}>
                          {item.icon}
                        </span>
                        <span className="truncate">{item.label}</span>
                        {item.to === '/offline-records' && pendingOfflineCount > 0 && (
                          <span className="ml-auto rounded-full bg-[#D99A28] px-1.5 py-0.5 text-[10px] font-bold text-[#142C49] tabular">
                            {pendingOfflineCount}
                          </span>
                        )}
                      </>
                    )}
                  </NavLink>
                ))}
              </nav>
            </div>
          );
        })}
      </div>

      {/* Operator Card */}
      <div className="border-t border-white/[0.08] bg-[#0F233B] p-3">
        <Link
          to="/profile"
          onClick={() => setSidebarOpen(false)}
          className="flex items-center gap-2.5 rounded-lg p-2 hover:bg-white/[0.07] transition-colors"
        >
          <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-[#244B75] text-xs font-bold text-white border border-sky-300/25">
            {user.full_name.split(' ').slice(-2).map((s) => s[0]).join('')}
          </div>
          <div className="min-w-0 flex-1">
            <p className="truncate text-xs font-semibold text-white">{user.full_name}</p>
            <p className="truncate text-[10px] font-mono text-sky-200/80">{user.operator_id} · {user.role.name}</p>
          </div>
        </Link>
        <button
          onClick={handleLogout}
          className="mt-1.5 flex w-full items-center justify-center gap-2 rounded-lg border border-white/15 bg-white/[0.03] px-3 py-1.5 text-[11.5px] font-medium text-slate-200 hover:bg-red-500/20 hover:border-red-400/40 hover:text-red-100 transition-colors"
        >
          <LogOut className="h-3.5 w-3.5" /> Sign Out
        </button>
      </div>
    </div>
  );

  return (
    <div className="min-h-screen flex flex-col bg-forensic-bg">
      {demoMode && <DemoModeBanner />}
      <div className="flex flex-1 min-h-0">
        {/* Desktop Sidebar */}
        <aside className="no-print hidden lg:flex lg:w-[258px] lg:shrink-0 lg:flex-col sticky top-0 h-screen">
          {sidebarContent}
        </aside>

        {/* Mobile Drawer */}
        <AnimatePresence>
          {sidebarOpen && (
            <div className="no-print fixed inset-0 z-50 flex lg:hidden">
              <motion.div
                initial={{ opacity: 0 }}
                animate={{ opacity: 1 }}
                exit={{ opacity: 0 }}
                transition={{ duration: 0.18 }}
                className="fixed inset-0 bg-slate-950/65 backdrop-blur-[1px]"
                onClick={() => setSidebarOpen(false)}
              />
              <motion.div
                initial={{ x: '-100%' }}
                animate={{ x: 0 }}
                exit={{ x: '-100%' }}
                transition={{ duration: 0.22, ease: [0.22, 1, 0.36, 1] }}
                className="relative z-10 w-[264px] max-w-[85vw] h-full shadow-2xl"
              >
                {sidebarContent}
              </motion.div>
            </div>
          )}
        </AnimatePresence>

        {/* Main Content */}
        <div className="flex flex-1 flex-col min-w-0">
          <header className="no-print sticky top-0 z-30 flex h-14 items-center justify-between gap-3 border-b bg-forensic-surface/95 backdrop-blur-md px-4 lg:px-6">
            <div className="flex items-center gap-2.5 min-w-0">
              <button
                onClick={() => setSidebarOpen(true)}
                className="lg:hidden rounded-lg p-1.5 text-forensic-text hover:bg-forensic-surfaceAlt"
                aria-label="Open navigation menu"
              >
                <Menu className="h-5 w-5" />
              </button>
              <nav aria-label="Breadcrumb" className="flex items-center gap-1.5 text-xs min-w-0">
                <Activity className="hidden sm:block h-3.5 w-3.5 text-[#16865B] shrink-0" />
                <span className="hidden md:inline text-forensic-muted truncate max-w-[200px]">
                  {user.unit?.code || 'NCB-HQ'}
                </span>
                <ChevronRight className="hidden md:block h-3.5 w-3.5 text-slate-300 dark:text-slate-600 shrink-0" />
                <span className="font-semibold text-forensic-text truncate">{pageLabel}</span>
              </nav>
            </div>

            <div className="flex items-center gap-2">
              {/* Live IST Timestamp */}
              <div className="hidden xl:inline-flex items-center gap-1.5 rounded-lg border bg-forensic-surfaceAlt px-2.5 py-1 text-[10.5px] font-mono text-forensic-muted tabular">
                <Clock className="h-3 w-3" />
                {clock.toLocaleTimeString([], { hour: '2-digit', minute: '2-digit' })}
                <span className="opacity-60">LOCAL</span>
              </div>

              {/* Network & Sync Pill */}
              <button
                onClick={handleManualSync}
                title="Click to synchronise pending offline records"
                className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 text-[10.5px] font-bold tracking-wide transition-colors whitespace-nowrap ${
                  isOnline
                    ? 'border-emerald-200/90 bg-emerald-50 text-[#13744F] hover:bg-emerald-100/80 dark:border-emerald-800/80 dark:bg-emerald-950/50 dark:text-emerald-300'
                    : 'border-amber-300 bg-amber-50 text-[#A87212] hover:bg-amber-100/80 dark:border-amber-700 dark:bg-amber-950/50 dark:text-amber-300'
                }`}
              >
                {isSyncing ? (
                  <RefreshCw className="h-3 w-3 animate-spin" />
                ) : isOnline ? (
                  <Wifi className="h-3 w-3" />
                ) : (
                  <WifiOff className="h-3 w-3" />
                )}
                <span className="hidden sm:inline">
                  {isSyncing ? 'SYNCING' : isOnline ? 'ONLINE' : 'OFFLINE'}
                </span>
                {pendingOfflineCount > 0 && (
                  <span className="rounded-full bg-[#D99A28] px-1.5 text-[9.5px] text-[#142C49] tabular">
                    {pendingOfflineCount}
                  </span>
                )}
              </button>

              {/* Notifications */}
              <Link
                to="/notifications"
                className="relative rounded-lg p-2 text-forensic-muted hover:bg-forensic-surfaceAlt hover:text-forensic-text transition-colors"
                aria-label="Notifications"
              >
                <Bell className="h-4 w-4" />
                {(notifData?.unread_count ?? 0) > 0 && (
                  <span className="absolute right-1 top-1 flex h-4 min-w-[16px] items-center justify-center rounded-full bg-[#C74747] px-1 text-[9px] font-bold text-white tabular">
                    {notifData.unread_count > 9 ? '9+' : notifData.unread_count}
                  </span>
                )}
              </Link>

              {/* Theme Toggle */}
              <button
                onClick={toggleDarkMode}
                className="rounded-lg p-2 text-forensic-muted hover:bg-forensic-surfaceAlt hover:text-forensic-text transition-colors"
                aria-label="Toggle light or dark theme"
              >
                {darkMode ? <Sun className="h-4 w-4" /> : <Moon className="h-4 w-4" />}
              </button>
            </div>
          </header>

          <main className="flex-1 p-4 lg:p-6 max-w-[1440px] w-full mx-auto">
            <Outlet key={location.pathname} />
          </main>

          <footer className="no-print border-t bg-forensic-surface px-4 lg:px-6 py-2.5 text-[11px] text-forensic-muted flex flex-wrap items-center justify-between gap-2">
            <span className="font-medium">NIRIKSHAK v1.0 · Ministry of Home Affairs · Narcotics Control Bureau (SIH PS 26231)</span>
            <span>Presumptive field-test companion only — laboratory confirmation required.</span>
          </footer>
        </div>
      </div>
    </div>
  );
};
