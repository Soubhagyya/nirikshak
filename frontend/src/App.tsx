import React, { useEffect } from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MotionConfig } from 'framer-motion';
import { Toaster } from 'sonner';
import { useAuthStore } from '@/store/useAuthStore';
import { AppLayout } from '@/layouts/AppLayout';
import { AccessDeniedPage, ForgotPasswordPage, LoginPage, ResetPasswordPage } from '@/pages/AuthPages';
import { OfficerDashboardPage } from '@/pages/OfficerDashboardPage';
import { FieldTestWizardPage } from '@/pages/FieldTestWizardPage';
import { CommandDashboardPage } from '@/pages/CommandDashboardPage';
import { RecordsPage } from '@/pages/RecordsPage';
import { EvidenceDetailPage } from '@/pages/EvidenceDetailPage';
import { VerifyEvidencePage } from '@/pages/VerifyEvidencePage';
import { ReviewsPage } from '@/pages/ReviewsPage';
import { AnalyticsPage } from '@/pages/AnalyticsPage';
import { GeoOverviewPage } from '@/pages/GeoOverviewPage';
import { AuditLogsPage, DeviceHealthPage, NotificationsPage, OfflineRecordsPage, ProfilePage } from '@/pages/UtilityPages';
import { AdminDashboardPage, AdminKeysPage, AdminKitsPage, AdminUnitsPage, AdminUsersPage } from '@/pages/AdminPages';
import type { RoleCode } from '@/types';

const queryClient = new QueryClient({
  defaultOptions: {
    queries: { staleTime: 15_000, retry: 1 },
  },
});

const RoleHomeRedirect: React.FC = () => {
  const user = useAuthStore((s) => s.user);
  if (!user) return <Navigate to="/login" replace />;
  if (user.role.code === 'FIELD_OFFICER') return <Navigate to="/dashboard" replace />;
  if (user.role.code === 'FORENSIC_REVIEWER') return <Navigate to="/reviewer" replace />;
  if (user.role.code === 'SYSTEM_ADMINISTRATOR') return <Navigate to="/admin" replace />;
  return <Navigate to="/command" replace />;
};

const ProtectedRoute: React.FC<{ roles?: RoleCode[]; children: React.ReactNode }> = ({ roles, children }) => {
  const { user, isLoading } = useAuthStore();
  if (isLoading) {
    return (
      <div className="min-h-screen flex items-center justify-center bg-forensic-bg text-xs text-forensic-muted">
        Initialising NIRIKSHAK secure session…
      </div>
    );
  }
  if (!user) return <Navigate to="/login" replace />;
  if (roles && !roles.includes(user.role.code)) return <AccessDeniedPage />;
  return <>{children}</>;
};

export const App: React.FC = () => {
  const initialize = useAuthStore((s) => s.initialize);

  useEffect(() => {
    initialize();
  }, [initialize]);

  return (
    <MotionConfig reducedMotion="user">
    <QueryClientProvider client={queryClient}>
      <BrowserRouter>
        <Toaster position="top-right" richColors closeButton />
        <Routes>
          {/* Public Auth & Independent Verification */}
          <Route path="/login" element={<LoginPage />} />
          <Route path="/forgot-password" element={<ForgotPasswordPage />} />
          <Route path="/reset-password" element={<ResetPasswordPage />} />
          <Route path="/verify" element={<VerifyEvidencePage />} />

          {/* Authenticated App Shell */}
          <Route
            element={
              <ProtectedRoute>
                <AppLayout />
              </ProtectedRoute>
            }
          >
            <Route index element={<RoleHomeRedirect />} />
            <Route path="/dashboard" element={<OfficerDashboardPage />} />
            <Route path="/field-test/new" element={<FieldTestWizardPage />} />
            <Route path="/my-tests" element={<RecordsPage mineOnly title="My Test History" />} />
            <Route path="/offline-records" element={<OfflineRecordsPage />} />
            <Route path="/device-health" element={<DeviceHealthPage />} />
            <Route path="/notifications" element={<NotificationsPage />} />
            <Route path="/profile" element={<ProfilePage />} />
            <Route path="/evidence/:evidenceId" element={<EvidenceDetailPage />} />

            {/* Command, Supervisor & Forensic Reviewer */}
            <Route path="/command" element={<ProtectedRoute roles={['SUPERVISOR', 'SYSTEM_ADMINISTRATOR']}><CommandDashboardPage /></ProtectedRoute>} />
            <Route path="/reviewer" element={<ProtectedRoute roles={['FORENSIC_REVIEWER', 'SYSTEM_ADMINISTRATOR']}><CommandDashboardPage isReviewer /></ProtectedRoute>} />
            <Route path="/records" element={<ProtectedRoute roles={['SUPERVISOR', 'FORENSIC_REVIEWER', 'SYSTEM_ADMINISTRATOR']}><RecordsPage /></ProtectedRoute>} />
            <Route path="/reviews" element={<ProtectedRoute roles={['SUPERVISOR', 'FORENSIC_REVIEWER', 'SYSTEM_ADMINISTRATOR']}><ReviewsPage /></ProtectedRoute>} />
            <Route path="/analytics" element={<ProtectedRoute roles={['SUPERVISOR', 'FORENSIC_REVIEWER', 'SYSTEM_ADMINISTRATOR']}><AnalyticsPage /></ProtectedRoute>} />
            <Route path="/geo-overview" element={<ProtectedRoute roles={['SUPERVISOR', 'FORENSIC_REVIEWER', 'SYSTEM_ADMINISTRATOR']}><GeoOverviewPage /></ProtectedRoute>} />
            <Route path="/audit" element={<ProtectedRoute roles={['SUPERVISOR', 'FORENSIC_REVIEWER', 'SYSTEM_ADMINISTRATOR']}><AuditLogsPage /></ProtectedRoute>} />

            {/* Administrator Only */}
            <Route path="/admin" element={<ProtectedRoute roles={['SYSTEM_ADMINISTRATOR']}><AdminDashboardPage /></ProtectedRoute>} />
            <Route path="/admin/users" element={<ProtectedRoute roles={['SYSTEM_ADMINISTRATOR']}><AdminUsersPage /></ProtectedRoute>} />
            <Route path="/admin/units" element={<ProtectedRoute roles={['SYSTEM_ADMINISTRATOR']}><AdminUnitsPage /></ProtectedRoute>} />
            <Route path="/admin/kits" element={<ProtectedRoute roles={['SYSTEM_ADMINISTRATOR']}><AdminKitsPage /></ProtectedRoute>} />
            <Route path="/admin/keys" element={<ProtectedRoute roles={['SYSTEM_ADMINISTRATOR']}><AdminKeysPage /></ProtectedRoute>} />
          </Route>

          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </BrowserRouter>
    </QueryClientProvider>
    </MotionConfig>
  );
};
export default App;
