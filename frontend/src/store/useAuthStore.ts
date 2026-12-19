import { create } from 'zustand';
import { api, clearTokens, getAccessToken, getRefreshToken, storeTokens } from '@/services/api';
import { listOfflineDrafts, saveOfflineDraft } from '@/services/offlineStore';
import type { OfflineDraft, UserProfile } from '@/types';

interface AuthState {
  user: UserProfile | null;
  isLoading: boolean;
  demoMode: boolean;
  appVersion: string;
  darkMode: boolean;
  isOnline: boolean;
  pendingOfflineCount: number;
  lastSyncedAt: string | null;
  isSyncing: boolean;
  initialize: () => Promise<void>;
  login: (identifier: string, password: string, rememberMe: boolean) => Promise<UserProfile>;
  logout: () => Promise<void>;
  toggleDarkMode: () => void;
  setOnline: (online: boolean) => void;
  refreshOfflineCount: () => Promise<void>;
  syncPendingDrafts: () => Promise<{ synced: number; failed: number }>;
}

const initialDark = localStorage.getItem('nirikshak_theme') === 'dark';
if (initialDark) document.documentElement.classList.add('dark');

export const useAuthStore = create<AuthState>((set, get) => ({
  user: null,
  isLoading: true,
  demoMode: true,
  appVersion: '1.0.0',
  darkMode: initialDark,
  isOnline: typeof navigator !== 'undefined' ? navigator.onLine : true,
  pendingOfflineCount: 0,
  lastSyncedAt: localStorage.getItem('nirikshak_last_sync'),
  isSyncing: false,

  initialize: async () => {
    try {
      await get().refreshOfflineCount();
      if (!getAccessToken() && !getRefreshToken()) {
        set({ user: null, isLoading: false });
        return;
      }
      const data = await api.get('/auth/me');
      set({
        user: data.user,
        demoMode: Boolean(data.demo_mode),
        appVersion: data.app_version || '1.0.0',
        isLoading: false,
      });
    } catch {
      clearTokens();
      set({ user: null, isLoading: false });
    }
  },

  login: async (identifier, password, rememberMe) => {
    const data = await api.post('/auth/login', { identifier, password, remember_me: rememberMe });
    storeTokens(data.access_token, data.refresh_token, rememberMe);
    set({ user: data.user });
    return data.user;
  },

  logout: async () => {
    const rt = getRefreshToken();
    try {
      await api.post('/auth/logout', rt ? { refresh_token: rt } : undefined);
    } catch {
      // ignore offline logout
    }
    clearTokens();
    set({ user: null });
  },

  toggleDarkMode: () => {
    const next = !get().darkMode;
    document.documentElement.classList.toggle('dark', next);
    localStorage.setItem('nirikshak_theme', next ? 'dark' : 'light');
    set({ darkMode: next });
  },

  setOnline: (online) => {
    set({ isOnline: online });
    if (online && get().user && get().pendingOfflineCount > 0) {
      get().syncPendingDrafts().catch(() => {});
    }
  },

  refreshOfflineCount: async () => {
    try {
      const drafts = await listOfflineDrafts();
      const pending = drafts.filter((d) => d.sync_status !== 'COMPLETED').length;
      set({ pendingOfflineCount: pending });
    } catch {
      // IndexedDB unavailable
    }
  },

  syncPendingDrafts: async () => {
    if (get().isSyncing || !get().isOnline) return { synced: 0, failed: 0 };
    set({ isSyncing: true });
    let synced = 0;
    let failed = 0;
    try {
      const drafts: OfflineDraft[] = await listOfflineDrafts();
      for (const draft of drafts) {
        if (draft.sync_status === 'COMPLETED') continue;
        try {
          await saveOfflineDraft({ ...draft, sync_status: 'SYNCING', attempts: (draft.attempts || 0) + 1 });
          const res = await api.post('/sync/upload', {
            client_idempotency_key: draft.id,
            case_data: {
              ...draft.case_data,
              location_source: draft.case_data.latitude != null ? 'GPS' : 'MANUAL_ANNOTATED',
            },
            kit_id: draft.kit_id,
            kit_batch_number: draft.kit_batch_number,
            image_base64: draft.image_base64,
            image_mime_type: draft.image_mime_type || 'image/jpeg',
            image_filename: draft.image_filename || 'offline_capture.jpg',
            client_captured_at: draft.created_at,
            client_timezone: Intl.DateTimeFormat().resolvedOptions().timeZone,
            officer_observations: draft.officer_observations,
            request_manual_review: Boolean(draft.request_manual_review),
            auto_analyse_and_submit: true,
          });
          await saveOfflineDraft({
            ...draft,
            sync_status: 'COMPLETED',
            attempts: (draft.attempts || 0) + 1,
            server_evidence_id: res?.test?.evidence_id,
            last_error: undefined,
          });
          synced += 1;
        } catch (err: any) {
          failed += 1;
          await saveOfflineDraft({
            ...draft,
            sync_status: 'FAILED',
            attempts: (draft.attempts || 0) + 1,
            last_error: err?.message || 'Sync error',
          });
        }
      }
      if (synced > 0) {
        const now = new Date().toISOString();
        localStorage.setItem('nirikshak_last_sync', now);
        set({ lastSyncedAt: now });
      }
    } finally {
      set({ isSyncing: false });
      await get().refreshOfflineCount();
    }
    return { synced, failed };
  },
}));
