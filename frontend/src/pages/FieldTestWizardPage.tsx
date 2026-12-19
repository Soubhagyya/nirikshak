import React, { useEffect, useRef, useState } from 'react';
import { Link } from 'react-router-dom';
import { useQuery } from '@tanstack/react-query';
import { AnimatePresence, motion } from 'framer-motion';
import { QRCodeSVG } from 'qrcode.react';
import {
  ResponsiveContainer,
  ScatterChart,
  Scatter,
  XAxis,
  YAxis,
  CartesianGrid,
  Tooltip,
  ReferenceLine,
  ZAxis,
} from 'recharts';
import {
  AlertTriangle,
  Camera,
  Check,
  ChevronLeft,
  ChevronRight,
  Copy,
  Crosshair,
  Download,
  FileText,
  LocateFixed,
  RefreshCw,
  Save,
  ShieldCheck,
  Sparkles,
  Upload,
  WifiOff,
} from 'lucide-react';
import { toast } from 'sonner';
import { api, authenticatedImageUrl } from '@/services/api';
import { saveOfflineDraft } from '@/services/offlineStore';
import { useAuthStore } from '@/store/useAuthStore';
import { IntegrityBadge, OutcomeBadge, ScientificDisclaimer } from '@/components/common/Badges';
import { ForensicChartTooltip, PageHeader, PageMotion } from '@/components/common/EnterpriseUI';
import type {
  AnalysisReport,
  CalibrationReport,
  ImageRecord,
  ROIBox,
  ReactionRegionReport,
  TestingKit,
} from '@/types';

const STEPS = [
  { id: 1, title: 'Case Info' },
  { id: 2, title: 'Test Kit' },
  { id: 3, title: 'Capture' },
  { id: 4, title: 'Calibration' },
  { id: 5, title: 'ROI Zone' },
  { id: 6, title: 'Analysis' },
  { id: 7, title: 'Review & Seal' },
];

const SYNTHETIC_SCENARIOS = [
  { id: 'demo_positive', label: 'Positive (Demo Violet)', note: 'Normal lighting, clear card' },
  { id: 'demo_negative', label: 'Negative (Demo Amber)', note: 'Baseline straw-amber sample' },
  { id: 'demo_warm_cast', label: 'Warm Tungsten Cast', note: 'Linear-light colour compensation' },
  { id: 'demo_cool_cast', label: 'Cool Fluorescent Cast', note: 'Blue-green shade compensation' },
  { id: 'demo_perspective_tilt', label: 'Perspective Tilt (3D)', note: 'Tests homography rectification' },
  { id: 'demo_rotated_card', label: 'Rotated Card (180°)', note: 'Tests auto-orientation matching' },
  { id: 'demo_glare_spot', label: 'Specular Glare on ROI', note: 'Tests outlier glare rejection' },
  { id: 'demo_uneven_lighting', label: 'Uneven Shadow Gradient', note: 'Triggers gradient warning' },
  { id: 'demo_low_contrast', label: 'Low Contrast / Haze', note: 'Tests adaptive edge detection' },
  { id: 'demo_inconclusive', label: 'Out-of-Bounds (Inconclusive)', note: 'Teal-slate outside thresholds' },
  { id: 'demo_ambiguous', label: 'Ambiguous Boundary', note: 'Triggers MANUAL REVIEW REQUIRED' },
  { id: 'demo_blurry', label: 'Blurry Photo', note: 'Triggers blur quality block' },
  { id: 'demo_overexposed', label: 'Overexposed Photo', note: 'Triggers exposure quality block' },
  { id: 'demo_missing_card', label: 'Missing Reference Card', note: 'Demonstrates safe INCONCLUSIVE' },
];

const rgbCss = (rgb?: { r: number; g: number; b: number } | null) =>
  rgb ? `rgb(${Math.round(rgb.r)}, ${Math.round(rgb.g)}, ${Math.round(rgb.b)})` : '#94a3b8';

export const FieldTestWizardPage: React.FC = () => {
  const { user, isOnline, refreshOfflineCount } = useAuthStore();
  const [step, setStep] = useState(1);
  const [busy, setBusy] = useState(false);

  // Step 1: Case & GPS
  const [refNumber, setRefNumber] = useState('');
  const [locationName, setLocationName] = useState('New Delhi Transit Screening Point');
  const [locationSource, setLocationSource] = useState<'GPS' | 'MANUAL_ANNOTATED'>('MANUAL_ANNOTATED');
  const [gps, setGps] = useState<{ lat: number; lon: number; acc: number; time: string } | null>(null);
  const [gpsStatus, setGpsStatus] = useState<string>('Not captured');
  const [sampleRef, setSampleRef] = useState(`SMP-${new Date().getFullYear()}-${Math.floor(1000 + Math.random() * 9000)}`);
  const [sampleDesc, setSampleDesc] = useState('Field colorimetric screening test (synthetic demo)');
  const [physicalForm, setPhysicalForm] = useState('Powder (Synthetic)');
  const [caseNotes, setCaseNotes] = useState('');
  const [caseRecord, setCaseRecord] = useState<any>(null);

  // Step 2: Kit
  const { data: kitsData } = useQuery({
    queryKey: ['kits-catalogue'],
    queryFn: () => api.get<{ items: TestingKit[] }>('/kits'),
    enabled: isOnline,
  });
  const kits = kitsData?.items || [];
  const [selectedKitId, setSelectedKitId] = useState('');
  const [batchNumber, setBatchNumber] = useState('');
  const [expiryDate, setExpiryDate] = useState('2027-06-30');
  const [testRecord, setTestRecord] = useState<any>(null);

  useEffect(() => {
    if (kits.length > 0 && !selectedKitId) {
      setSelectedKitId(kits[0].id);
      setBatchNumber(kits[0].default_batch_number || '');
    }
  }, [kits, selectedKitId]);

  const selectedKit = kits.find((k) => k.id === selectedKitId);
  const activeProfile = selectedKit?.profiles?.[0];
  const activeVersion = activeProfile?.active_version;

  // Step 3: Camera & Image Capture
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const canvasRef = useRef<HTMLCanvasElement | null>(null);
  const fileInputRef = useRef<HTMLInputElement | null>(null);
  const [stream, setStream] = useState<MediaStream | null>(null);
  const [camActive, setCamActive] = useState(false);
  const [camError, setCamError] = useState('');
  const [localPreviewUrl, setLocalPreviewUrl] = useState('');
  const [capturedFile, setCapturedFile] = useState<File | null>(null);
  const [capturedSource, setCapturedSource] = useState<'CAMERA' | 'GALLERY' | 'SYNTHETIC_DEMO'>('CAMERA');
  const [uploadedImage, setUploadedImage] = useState<ImageRecord | null>(null);

  // Step 4: Calibration
  const [calibration, setCalibration] = useState<CalibrationReport | null>(null);
  const [manualCorners, setManualCorners] = useState<number[][]>([
    [0.09, 0.17], [0.37, 0.17], [0.37, 0.78], [0.09, 0.78],
  ]);
  const [draggingCorner, setDraggingCorner] = useState<number | null>(null);
  const calImgContainerRef = useRef<HTMLDivElement | null>(null);

  // Step 5: ROI
  const [roi, setRoi] = useState<ROIBox>({ x: 0.56, y: 0.34, w: 0.18, h: 0.24 });
  const [roiMode, setRoiMode] = useState<'AUTO' | 'MANUAL'>('AUTO');
  const [region, setRegion] = useState<ReactionRegionReport | null>(null);
  const roiImgRef = useRef<HTMLDivElement | null>(null);

  // Step 6: Analysis
  const [analysis, setAnalysis] = useState<AnalysisReport | null>(null);

  // Step 7: Review & Seal
  const [observations, setObservations] = useState('');
  const [disagreed, setDisagreed] = useState(false);
  const [requestManual, setRequestManual] = useState(false);
  const [submittedRecord, setSubmittedRecord] = useState<any>(null);

  useEffect(() => {
    return () => {
      if (stream) stream.getTracks().forEach((t) => t.stop());
    };
  }, [stream]);

  const acquireGPS = () => {
    if (!navigator.geolocation) {
      setGpsStatus('Geolocation unavailable on this device — manual location required.');
      return;
    }
    setGpsStatus('Acquiring GPS fix…');
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setGps({
          lat: Number(pos.coords.latitude.toFixed(6)),
          lon: Number(pos.coords.longitude.toFixed(6)),
          acc: Number(pos.coords.accuracy.toFixed(1)),
          time: new Date(pos.timestamp).toISOString(),
        });
        setLocationSource('GPS');
        setGpsStatus(`GPS acquired (±${pos.coords.accuracy.toFixed(1)} m)`);
        toast.success('Device GPS coordinates captured.');
      },
      (err) => {
        setLocationSource('MANUAL_ANNOTATED');
        setGpsStatus(`GPS denied/unavailable (${err.message}). Labelled as manually supplied.`);
        toast.warning('GPS unavailable — location will be marked as manually supplied.');
      },
      { enableHighAccuracy: true, timeout: 10000 }
    );
  };

  const startCamera = async () => {
    setCamError('');
    try {
      const media = await navigator.mediaDevices.getUserMedia({
        video: { facingMode: { ideal: 'environment' }, width: { ideal: 1280 }, height: { ideal: 720 } },
        audio: false,
      });
      setStream(media);
      setCamActive(true);
      setTimeout(() => {
        if (videoRef.current) {
          videoRef.current.srcObject = media;
          videoRef.current.play().catch(() => {});
        }
      }, 60);
    } catch (err: any) {
      setCamError(`Camera unavailable (${err?.message || 'permission denied'}). You can upload a photo or load a synthetic fixture below.`);
    }
  };

  const stopCamera = () => {
    if (stream) {
      stream.getTracks().forEach((t) => t.stop());
      setStream(null);
    }
    setCamActive(false);
  };

  const captureFromCamera = () => {
    if (!videoRef.current || !canvasRef.current) return;
    const video = videoRef.current;
    const canvas = canvasRef.current;
    canvas.width = video.videoWidth || 960;
    canvas.height = video.videoHeight || 640;
    const ctx = canvas.getContext('2d');
    if (!ctx) return;
    ctx.drawImage(video, 0, 0, canvas.width, canvas.height);
    canvas.toBlob((blob) => {
      if (!blob) return;
      const f = new File([blob], `nirikshak_capture_${Date.now()}.jpg`, { type: 'image/jpeg' });
      setCapturedFile(f);
      setCapturedSource('CAMERA');
      setLocalPreviewUrl(URL.createObjectURL(f));
      stopCamera();
      toast.success('Photograph captured. Ready to assess quality & hash SHA-256.');
    }, 'image/jpeg', 0.94);
  };

  const loadSyntheticFixture = async (scenario: string) => {
    setBusy(true);
    try {
      const apiBase = import.meta.env.VITE_API_BASE_URL || '/api';
      const resp = await fetch(`${apiBase}/fixtures/${scenario}`);
      if (!resp.ok) throw new Error('Failed to load fixture');
      const blob = await resp.blob();
      const f = new File([blob], `${scenario}.jpg`, { type: 'image/jpeg' });
      setCapturedFile(f);
      setCapturedSource('SYNTHETIC_DEMO');
      setLocalPreviewUrl(URL.createObjectURL(f));
      stopCamera();
      toast.info(`Loaded synthetic demo fixture: ${scenario}`);
    } catch (err: any) {
      toast.error(err?.message || 'Could not load synthetic fixture.');
    } finally {
      setBusy(false);
    }
  };

  const handleFileUpload = (e: React.ChangeEvent<HTMLInputElement>) => {
    const f = e.target.files?.[0];
    if (!f) return;
    setCapturedFile(f);
    setCapturedSource('GALLERY');
    setLocalPreviewUrl(URL.createObjectURL(f));
    stopCamera();
  };

  const fileToBase64 = (file: File): Promise<string> =>
    new Promise((resolve, reject) => {
      const reader = new FileReader();
      reader.onload = () => resolve(String(reader.result));
      reader.onerror = () => reject(reader.error);
      reader.readAsDataURL(file);
    });

  const saveOfflineQueueDraft = async () => {
    if (!capturedFile && !locationName) {
      toast.error('Please enter case details first.');
      return;
    }
    setBusy(true);
    try {
      const b64 = capturedFile ? await fileToBase64(capturedFile) : undefined;
      await saveOfflineDraft({
        id: `offline-${Date.now()}-${Math.random().toString(36).slice(2, 8)}`,
        created_at: new Date().toISOString(),
        sync_status: 'PENDING',
        attempts: 0,
        case_data: {
          reference_number: refNumber || undefined,
          location_name: locationName,
          location_source: gps ? 'GPS' : 'MANUAL_ANNOTATED',
          latitude: gps?.lat ?? null,
          longitude: gps?.lon ?? null,
          gps_accuracy_m: gps?.acc ?? null,
          sample_reference_id: sampleRef,
          sample_description: sampleDesc,
          notes: caseNotes,
        },
        kit_id: selectedKitId || kits[0]?.id || '',
        kit_name: selectedKit?.name || 'Offline Selected Kit',
        kit_batch_number: batchNumber,
        image_base64: b64,
        image_mime_type: capturedFile?.type || 'image/jpeg',
        image_filename: capturedFile?.name || 'offline_capture.jpg',
        officer_observations: observations,
        request_manual_review: requestManual,
      });
      await refreshOfflineCount();
      toast.success('Draft preserved in local IndexedDB queue. Not yet server-signed until synced.');
    } catch (err: any) {
      toast.error(err?.message || 'Failed to save offline draft.');
    } finally {
      setBusy(false);
    }
  };

  const proceedStep1 = async () => {
    if (!locationName.trim() || !sampleRef.trim()) {
      toast.error('Testing location and sample reference ID are required.');
      return;
    }
    if (!isOnline) {
      setStep(2);
      return;
    }
    setBusy(true);
    try {
      if (!caseRecord) {
        const c = await api.post('/cases', {
          reference_number: refNumber || undefined,
          location_name: locationName,
          location_source: gps ? 'GPS' : 'MANUAL_ANNOTATED',
          latitude: gps?.lat ?? null,
          longitude: gps?.lon ?? null,
          gps_accuracy_m: gps?.acc ?? null,
          gps_permission_status: gps ? 'GRANTED' : 'UNAVAILABLE',
          location_acquired_at: gps?.time ?? null,
          sample_reference_id: sampleRef,
          sample_description: sampleDesc,
          physical_form: physicalForm,
          notes: caseNotes,
        });
        setCaseRecord(c);
        toast.success(`Case registered: ${c.case_number}`);
      }
      setStep(2);
    } catch (err: any) {
      toast.error(err?.message || 'Case registration failed.');
    } finally {
      setBusy(false);
    }
  };

  const proceedStep2 = async () => {
    if (!selectedKitId) {
      toast.error('Please select a testing kit.');
      return;
    }
    if (!isOnline) {
      setStep(3);
      return;
    }
    setBusy(true);
    try {
      if (!testRecord && caseRecord) {
        const t = await api.post('/tests', {
          case_id: caseRecord.id,
          kit_id: selectedKitId,
          profile_version_id: activeVersion?.id || null,
          kit_batch_number: batchNumber || undefined,
          kit_expiry_date: expiryDate || undefined,
          client_timezone: Intl.DateTimeFormat().resolvedOptions().timeZone,
          device_metadata: {
            platform: navigator.platform || 'Unknown',
            userAgent: navigator.userAgent.slice(0, 120),
          },
        });
        setTestRecord(t);
        toast.success(`Evidence ID allocated: ${t.evidence_id}`);
      }
      setStep(3);
    } catch (err: any) {
      toast.error(err?.message || 'Failed to create test record.');
    } finally {
      setBusy(false);
    }
  };

  const uploadAndAssessImage = async () => {
    if (!capturedFile || !testRecord) {
      toast.error('Capture or select an image first.');
      return;
    }
    setBusy(true);
    try {
      const fd = new FormData();
      fd.append('file', capturedFile);
      fd.append('capture_source', capturedSource);
      fd.append('client_captured_at', new Date().toISOString());
      const res = await api.post(`/tests/${testRecord.id}/capture`, fd);
      setUploadedImage(res.image);
      setCalibration(null);
      setAnalysis(null);
      toast.success(`SHA-256 locked & quality assessed: ${res.quality.status} (${res.quality.quality_score}/100)`);
    } catch (err: any) {
      toast.error(err?.message || 'Image upload failed.');
    } finally {
      setBusy(false);
    }
  };

  const runServerCalibration = async (useManualCorners = false) => {
    if (!testRecord || !uploadedImage) return;
    setBusy(true);
    try {
      const res = await api.post(`/tests/${testRecord.id}/calibrate`, {
        manual_corners: useManualCorners ? manualCorners : null,
      });
      setCalibration(res.calibration);
      if (res.calibration.card_corners?.length === 4) {
        setManualCorners(res.calibration.card_corners);
      }
      if (res.suggested_roi) {
        setRoi(res.suggested_roi);
        setRoiMode('AUTO');
      }
      toast.info(`Calibration quality: ${res.calibration.calibration_quality}`);
    } catch (err: any) {
      toast.error(err?.message || 'Calibration failed.');
    } finally {
      setBusy(false);
    }
  };

  const runAnalysis = async () => {
    if (!testRecord) return;
    setBusy(true);
    try {
      const res = await api.post(`/tests/${testRecord.id}/analyse`, {
        bbox: roi,
        selection_mode: roiMode,
      });
      setCalibration(res.calibration);
      setRegion(res.region);
      setAnalysis(res.analysis);
      setStep(6);
      toast.success(`Analysis complete: ${res.analysis.outcome}`);
    } catch (err: any) {
      toast.error(err?.message || 'Analysis failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleFinalSubmit = async (saveAsDraft = false) => {
    if (!testRecord) return;
    setBusy(true);
    try {
      const res = await api.post(`/tests/${testRecord.id}/submit`, {
        officer_observations: observations,
        officer_disagreed: disagreed,
        request_manual_review: requestManual,
        save_as_draft: saveAsDraft,
      });
      setSubmittedRecord(res);
      toast.success(saveAsDraft ? 'Saved as draft.' : `Evidence cryptographically signed: ${res.evidence_id}`);
    } catch (err: any) {
      toast.error(err?.message || 'Submission failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleCornerPointerMove = (e: React.PointerEvent) => {
    if (draggingCorner === null || !calImgContainerRef.current) return;
    const rect = calImgContainerRef.current.getBoundingClientRect();
    const x = Math.max(0.01, Math.min(0.99, (e.clientX - rect.left) / rect.width));
    const y = Math.max(0.01, Math.min(0.99, (e.clientY - rect.top) / rect.height));
    setManualCorners((prev) => prev.map((pt, i) => (i === draggingCorner ? [Number(x.toFixed(4)), Number(y.toFixed(4))] : pt)));
  };

  const handleRoiClick = (e: React.MouseEvent) => {
    if (!roiImgRef.current) return;
    const rect = roiImgRef.current.getBoundingClientRect();
    const cx = (e.clientX - rect.left) / rect.width;
    const cy = (e.clientY - rect.top) / rect.height;
    setRoi((prev) => ({
      ...prev,
      x: Number(Math.max(0, Math.min(1 - prev.w, cx - prev.w / 2)).toFixed(4)),
      y: Number(Math.max(0, Math.min(1 - prev.h, cy - prev.h / 2)).toFixed(4)),
    }));
    setRoiMode('MANUAL');
  };

  const copyText = (val: string) => {
    navigator.clipboard.writeText(val);
    toast.success('Copied SHA-256 hash to clipboard.');
  };

  if (submittedRecord && submittedRecord.status === 'SUBMITTED') {
    const manifest = submittedRecord.manifest;
    const origImg = (submittedRecord.images || []).find((i: ImageRecord) => i.image_role === 'ORIGINAL');
    return (
      <PageMotion className="max-w-3xl mx-auto">
        <div className="forensic-card border-emerald-300/90 dark:border-emerald-700/70 p-6 lg:p-8 text-center shadow-elevated">
          <div className="mx-auto flex h-14 w-14 items-center justify-center rounded-2xl bg-emerald-50 text-[#16865B] border border-emerald-200 dark:bg-emerald-950/60 dark:border-emerald-800">
            <ShieldCheck className="h-8 w-8" />
          </div>
          <p className="section-kicker mt-4 text-[#16865B] dark:text-emerald-400">Cryptographic Seal Applied</p>
          <h1 className="mt-1 text-2xl font-bold tracking-tight text-forensic-text">Digital Evidence Generated &amp; Signed</h1>
          <p className="mt-1.5 text-xs text-forensic-muted max-w-lg mx-auto">
            Canonical evidence manifest signed with server-side Ed25519 key and appended to the SHA-256 hash-chained audit trail.
          </p>

          <div className="mt-6 grid grid-cols-1 md:grid-cols-3 gap-4 items-center text-left bg-forensic-surfaceAlt rounded-xl border p-4">
            <div className="md:col-span-2 space-y-2.5 text-xs">
              <div>
                <span className="text-[10px] uppercase tracking-wider text-forensic-muted">Evidence ID</span>
                <p className="font-mono text-sm font-bold text-[#142C49] dark:text-sky-300">{submittedRecord.evidence_id}</p>
              </div>
              <div>
                <span className="text-[10px] uppercase tracking-wider text-forensic-muted">Case Number</span>
                <p className="font-mono font-semibold">{submittedRecord.case_number}</p>
              </div>
              <div className="flex flex-wrap gap-2 pt-0.5">
                <OutcomeBadge outcome={submittedRecord.machine_outcome} size="md" />
                <IntegrityBadge status="SIGNED" />
              </div>
              {origImg && (
                <div className="pt-1">
                  <span className="text-[10px] uppercase tracking-wider text-forensic-muted">Original Image SHA-256</span>
                  <div className="mt-1 flex items-center gap-2">
                    <code className="truncate font-mono text-[10px] bg-forensic-surface px-2.5 py-1.5 rounded-lg border flex-1">
                      {origImg.sha256_hash}
                    </code>
                    <button onClick={() => copyText(origImg.sha256_hash)} className="btn-secondary p-1.5" title="Copy SHA-256">
                      <Copy className="h-3.5 w-3.5" />
                    </button>
                  </div>
                </div>
              )}
              {manifest?.signature && (
                <p className="text-[11px] text-forensic-muted">
                  Signing Key: <code className="font-mono font-semibold text-forensic-text">{manifest.signature.signing_key_id}</code> ({manifest.signature.algorithm})
                </p>
              )}
            </div>
            <div className="flex flex-col items-center justify-center bg-white p-3.5 rounded-xl border shadow-sm">
              <QRCodeSVG value={`${window.location.origin}/verify?evidence_id=${submittedRecord.evidence_id}`} size={120} fgColor="#142C49" />
              <p className="mt-2 text-[10px] text-slate-600 font-semibold uppercase tracking-wide">Scan to Verify</p>
            </div>
          </div>

          <div className="mt-5 text-left">
            <ScientificDisclaimer compact />
          </div>

          <div className="mt-6 flex flex-wrap items-center justify-center gap-2.5">
            <Link to={`/evidence/${submittedRecord.evidence_id}`} className="btn-primary">
              <FileText className="h-4 w-4" /> Open Evidence Detail
            </Link>
            <Link to={`/verify?evidence_id=${submittedRecord.evidence_id}`} className="btn-secondary">
              <ShieldCheck className="h-4 w-4" /> Independent Verification
            </Link>
            <button
              onClick={() => api.download(`/evidence/${submittedRecord.evidence_id}/report-pdf`, `NIRIKSHAK_${submittedRecord.evidence_id}.pdf`)}
              className="btn-secondary"
            >
              <Download className="h-4 w-4" /> Download PDF
            </button>
            <button onClick={() => window.location.reload()} className="btn-secondary">
              Start Another Test
            </button>
          </div>
        </div>
      </PageMotion>
    );
  }

  const progressPct = ((step - 1) / (STEPS.length - 1)) * 100;

  return (
    <PageMotion>
      <PageHeader
        kicker="Guided Acquisition Protocol"
        title="Field Drug Test Workflow"
        description={
          caseRecord
            ? `Active Case ${caseRecord.case_number}${testRecord ? ` · Evidence ${testRecord.evidence_id}` : ''}`
            : 'Complete all 7 validated steps to produce a tamper-evident presumptive field-test record.'
        }
        actions={
          <>
            {!isOnline && (
              <span className="inline-flex items-center gap-1 rounded-full border border-amber-300 bg-amber-50 px-2.5 py-1 text-[11px] font-bold text-[#A87212]">
                <WifiOff className="h-3.5 w-3.5" /> Offline Mode
              </span>
            )}
            <button onClick={saveOfflineQueueDraft} disabled={busy} className="btn-secondary text-xs">
              <Save className="h-3.5 w-3.5" /> Save Offline Draft
            </button>
          </>
        }
      />

      {/* Animated Progress Stepper */}
      <div className="forensic-card px-4 py-4 lg:px-6">
        <div className="relative">
          {/* Connecting track */}
          <div className="hidden sm:block absolute left-6 right-6 top-3.5 h-[2px] bg-slate-200 dark:bg-slate-700" aria-hidden="true">
            <motion.div
              className="h-full bg-[#16865B]"
              initial={false}
              animate={{ width: `${progressPct}%` }}
              transition={{ duration: 0.3, ease: [0.22, 1, 0.36, 1] }}
            />
          </div>
          <ol className="relative z-10 grid grid-cols-7 gap-1">
            {STEPS.map((s) => {
              const done = step > s.id;
              const active = step === s.id;
              return (
                <li key={s.id} className="flex flex-col items-center">
                  <button
                    type="button"
                    onClick={() => s.id < step && setStep(s.id)}
                    disabled={s.id > step}
                    className={`flex h-7 w-7 items-center justify-center rounded-full text-[11px] font-bold border-2 transition-all tabular ${
                      done
                        ? 'bg-[#16865B] border-[#16865B] text-white cursor-pointer'
                        : active
                          ? 'bg-[#142C49] border-[#142C49] text-white ring-4 ring-[#244B75]/20 dark:bg-[#244B75] dark:border-sky-300'
                          : 'bg-forensic-surface border-slate-300 dark:border-slate-600 text-forensic-muted cursor-not-allowed'
                    }`}
                  >
                    {done ? <Check className="h-3.5 w-3.5" /> : s.id}
                  </button>
                  <span
                    className={`mt-1.5 text-[10px] truncate max-w-full ${
                      active
                        ? 'text-[#142C49] dark:text-sky-300 font-bold'
                        : done
                          ? 'text-[#16865B] dark:text-emerald-400 font-semibold'
                          : 'text-forensic-muted font-medium'
                    }`}
                  >
                    {s.title}
                  </span>
                </li>
              );
            })}
          </ol>
        </div>
      </div>

      {/* Animated Step Panel */}
      <AnimatePresence mode="wait">
        <motion.div
          key={step}
          initial={{ opacity: 0, y: 6 }}
          animate={{ opacity: 1, y: 0 }}
          exit={{ opacity: 0, y: -4 }}
          transition={{ duration: 0.18, ease: [0.22, 1, 0.36, 1] }}
        >
          {/* STEP 1 — CASE REGISTRATION */}
          {step === 1 && (
            <div className="forensic-card p-5 lg:p-6 space-y-5">
              <div className="border-b pb-3">
                <h2 className="text-base font-bold">Step 1 — Case Registration</h2>
                <p className="text-xs text-forensic-muted mt-0.5">Officer identity and unit are populated automatically from your authenticated session.</p>
              </div>
              <div className="grid grid-cols-1 md:grid-cols-3 gap-3 rounded-xl bg-forensic-surfaceAlt border p-4 text-xs">
                <div><span className="text-[10px] uppercase tracking-wider text-forensic-muted">Officer ID</span><p className="font-mono font-bold mt-0.5">{user?.operator_id}</p></div>
                <div><span className="text-[10px] uppercase tracking-wider text-forensic-muted">Officer Name</span><p className="font-semibold mt-0.5">{user?.full_name}</p></div>
                <div><span className="text-[10px] uppercase tracking-wider text-forensic-muted">Assigned Unit</span><p className="font-semibold mt-0.5">{user?.unit?.name || 'Central HQ'}</p></div>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
                <div>
                  <label className="block text-xs font-semibold mb-1.5">Reference Number (Optional)</label>
                  <input className="forensic-input" value={refNumber} onChange={(e) => setRefNumber(e.target.value)} placeholder="e.g., NCB-OPS-2026-44" />
                </div>
                <div>
                  <label className="block text-xs font-semibold mb-1.5">Sample Reference ID *</label>
                  <input className="forensic-input font-mono" value={sampleRef} onChange={(e) => setSampleRef(e.target.value)} required />
                </div>
                <div className="md:col-span-2">
                  <label className="block text-xs font-semibold mb-1.5">Testing Location *</label>
                  <div className="flex flex-col sm:flex-row gap-2">
                    <input className="forensic-input flex-1" value={locationName} onChange={(e) => setLocationName(e.target.value)} required />
                    <button type="button" onClick={acquireGPS} className="btn-secondary whitespace-nowrap text-xs">
                      <LocateFixed className="h-4 w-4 text-[#244B75] dark:text-sky-300" /> Capture GPS
                    </button>
                  </div>
                  <div className="mt-2 flex flex-wrap items-center gap-2 text-[11px]">
                    <span className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${locationSource === 'GPS' ? 'bg-emerald-100 text-[#13744F] dark:bg-emerald-950/60 dark:text-emerald-300' : 'bg-amber-100 text-[#A87212] dark:bg-amber-950/60 dark:text-amber-300'}`}>
                      {locationSource === 'GPS' ? 'GPS CAPTURED' : 'MANUALLY SUPPLIED'}
                    </span>
                    <span className="text-forensic-muted">{gpsStatus}</span>
                    {gps && <span className="font-mono text-forensic-text tabular">{gps.lat}, {gps.lon} (±{gps.acc}m)</span>}
                  </div>
                  <p className="mt-1 text-[10.5px] text-forensic-muted">
                    Device clocks and GPS readings are client-supplied metadata and are not independently trusted proof of physical presence or exact time.
                  </p>
                </div>
                <div>
                  <label className="block text-xs font-semibold mb-1.5">Sample Physical Form</label>
                  <select className="forensic-input" value={physicalForm} onChange={(e) => setPhysicalForm(e.target.value)}>
                    <option>Powder (Synthetic)</option>
                    <option>Crystalline (Synthetic)</option>
                    <option>Tablet / Capsule (Synthetic)</option>
                    <option>Liquid Vial (Synthetic)</option>
                    <option>Plant Material (Synthetic)</option>
                  </select>
                </div>
                <div>
                  <label className="block text-xs font-semibold mb-1.5">Sample Description</label>
                  <input className="forensic-input" value={sampleDesc} onChange={(e) => setSampleDesc(e.target.value)} />
                </div>
                <div className="md:col-span-2">
                  <label className="block text-xs font-semibold mb-1.5">Officer Case Notes</label>
                  <textarea rows={2} className="forensic-input" value={caseNotes} onChange={(e) => setCaseNotes(e.target.value)} placeholder="Environmental lighting, chain-of-custody remarks…" />
                </div>
              </div>

              <div className="flex justify-end pt-3 border-t">
                <button onClick={proceedStep1} disabled={busy} className="btn-primary">
                  {busy ? 'Registering Case…' : 'Register & Continue'} <ChevronRight className="h-4 w-4" />
                </button>
              </div>
            </div>
          )}

          {/* STEP 2 — TEST KIT SELECTION */}
          {step === 2 && (
            <div className="forensic-card p-5 lg:p-6 space-y-5">
              <div className="border-b pb-3">
                <h2 className="text-base font-bold">Step 2 — Existing Field Test Kit Selection</h2>
                <p className="text-xs text-forensic-muted mt-0.5">
                  Select the existing colorimetric kit being documented. Cross-kit profile substitution is strictly prohibited.
                </p>
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                {kits.map((kit) => {
                  const pv = kit.profiles?.[0]?.active_version;
                  const selected = kit.id === selectedKitId;
                  return (
                    <button
                      key={kit.id}
                      type="button"
                      onClick={() => {
                        setSelectedKitId(kit.id);
                        setBatchNumber(kit.default_batch_number || '');
                      }}
                      className={`text-left rounded-xl border p-4 transition-all ${
                        selected
                          ? 'border-[#142C49] ring-2 ring-[#244B75]/20 bg-blue-50/45 dark:bg-sky-950/35 dark:border-sky-400/70'
                          : 'hover:border-slate-400 bg-forensic-surface'
                      }`}
                    >
                      <div className="flex items-start justify-between gap-2">
                        <div>
                          <p className="font-mono text-[11px] font-bold text-[#244B75] dark:text-sky-300">{kit.kit_code}</p>
                          <p className="text-sm font-bold text-forensic-text mt-0.5">{kit.name}</p>
                        </div>
                        <span className={`rounded-full px-2 py-0.5 text-[10px] font-bold whitespace-nowrap ${
                          !pv ? 'bg-slate-200 text-slate-700 dark:bg-slate-800 dark:text-slate-300' : pv.validation_status === 'VALIDATED_APPROVED'
                            ? 'bg-emerald-100 text-[#13744F]' : 'bg-amber-100 text-[#A87212] dark:bg-amber-950/60 dark:text-amber-300'
                        }`}>
                          {!pv ? 'NO PROFILE' : pv.validation_status === 'VALIDATED_APPROVED' ? 'VALIDATED' : 'DEMO SYNTHETIC'}
                        </span>
                      </div>
                      <p className="mt-1.5 text-xs text-forensic-muted">{kit.reagent_family}</p>
                      {pv ? (
                        <p className="mt-2.5 text-[11px] text-forensic-muted border-t pt-2">
                          Profile: <strong className="font-mono text-forensic-text">{pv.version_label}</strong> · {pv.supported_outcomes.join(', ')}
                        </p>
                      ) : (
                        <p className="mt-2.5 text-[11px] font-semibold text-[#C74747] border-t pt-2">
                          Automated classification unavailable — captures require manual forensic review.
                        </p>
                      )}
                    </button>
                  );
                })}
              </div>

              <div className="grid grid-cols-1 sm:grid-cols-2 gap-4 pt-1">
                <div>
                  <label className="block text-xs font-semibold mb-1.5">Kit Batch / Lot Number</label>
                  <input className="forensic-input font-mono" value={batchNumber} onChange={(e) => setBatchNumber(e.target.value)} />
                </div>
                <div>
                  <label className="block text-xs font-semibold mb-1.5">Kit Expiry Date</label>
                  <input type="date" className="forensic-input" value={expiryDate} onChange={(e) => setExpiryDate(e.target.value)} />
                </div>
              </div>

              <div className="flex justify-between pt-3 border-t">
                <button onClick={() => setStep(1)} className="btn-secondary"><ChevronLeft className="h-4 w-4" /> Back</button>
                <button onClick={proceedStep2} disabled={busy || !selectedKitId} className="btn-primary">
                  {busy ? 'Creating Record…' : 'Confirm Kit & Continue'} <ChevronRight className="h-4 w-4" />
                </button>
              </div>
            </div>
          )}

          {/* STEP 3 — CAMERA & IMAGE CAPTURE */}
          {step === 3 && (
            <div className="forensic-card p-5 lg:p-6 space-y-5">
              <div className="border-b pb-3">
                <h2 className="text-base font-bold">Step 3 — Camera &amp; Immutable Image Capture</h2>
                <p className="text-xs text-forensic-muted mt-0.5">
                  Frame BOTH the <strong>reference colour card</strong> (left) and the <strong>reaction zone</strong> (right) inside the alignment guide. Original bytes are SHA-256 hashed immediately and never altered.
                </p>
              </div>

              <div className="grid grid-cols-1 lg:grid-cols-5 gap-5">
                <div className="lg:col-span-3 space-y-3">
                  <div className="relative aspect-[3/2] w-full overflow-hidden rounded-xl border-2 border-[#142C49]/40 bg-[#0A1422] flex items-center justify-center shadow-inner">
                    {camActive ? (
                      <>
                        <video ref={videoRef} playsInline muted className="h-full w-full object-cover" />
                        <div className="pointer-events-none absolute inset-4 flex gap-3">
                          <div className="w-[34%] rounded-lg border-2 border-dashed border-sky-300/90 flex items-end justify-center p-2 bg-sky-500/[0.06]">
                            <span className="rounded bg-slate-950/85 px-2 py-0.5 text-[10px] font-semibold text-sky-200 tracking-wide">
                              Reference Colour Card
                            </span>
                          </div>
                          <div className="flex-1 rounded-lg border-2 border-dashed border-emerald-300/90 flex items-end justify-center p-2 bg-emerald-500/[0.06]">
                            <span className="rounded bg-slate-950/85 px-2 py-0.5 text-[10px] font-semibold text-emerald-200 tracking-wide">
                              Reaction Area &amp; Kit ID
                            </span>
                          </div>
                        </div>
                      </>
                    ) : localPreviewUrl ? (
                      <img src={localPreviewUrl} alt="Captured field test" className="h-full w-full object-contain bg-[#0A1422]" />
                    ) : (
                      <div className="text-center p-6 text-slate-400">
                        <div className="mx-auto mb-3 flex h-12 w-12 items-center justify-center rounded-xl border border-dashed border-slate-600 bg-white/5">
                          <Camera className="h-6 w-6 opacity-70" />
                        </div>
                        <p className="text-xs font-semibold text-slate-200">Camera Standby</p>
                        <p className="text-[11px] mt-1">Open rear camera, import a photo, or load a synthetic fixture.</p>
                      </div>
                    )}
                    <canvas ref={canvasRef} className="hidden" />
                  </div>

                  {camError && (
                    <div className="rounded-lg border border-amber-300 bg-amber-50 p-2.5 text-xs text-amber-900">
                      {camError}
                    </div>
                  )}

                  <div className="flex flex-wrap gap-2">
                    {!camActive ? (
                      <button type="button" onClick={startCamera} className="btn-primary text-xs">
                        <Camera className="h-4 w-4" /> Open Rear Camera
                      </button>
                    ) : (
                      <>
                        <button type="button" onClick={captureFromCamera} className="btn-success text-xs">
                          <Camera className="h-4 w-4" /> Capture Photo
                        </button>
                        <button type="button" onClick={stopCamera} className="btn-secondary text-xs">Cancel</button>
                      </>
                    )}
                    <button type="button" onClick={() => fileInputRef.current?.click()} className="btn-secondary text-xs">
                      <Upload className="h-4 w-4" /> Import Image
                    </button>
                    <input ref={fileInputRef} type="file" accept="image/jpeg,image/png,image/webp" className="hidden" onChange={handleFileUpload} />

                    {capturedFile && isOnline && !uploadedImage && (
                      <button type="button" onClick={uploadAndAssessImage} disabled={busy} className="btn-primary ml-auto text-xs">
                        {busy ? 'Hashing & Checking…' : 'Hash SHA-256 & Assess Quality'}
                      </button>
                    )}
                    {uploadedImage && (
                      <button type="button" onClick={() => { setUploadedImage(null); setLocalPreviewUrl(''); setCapturedFile(null); }} className="btn-secondary ml-auto text-xs">
                        <RefreshCw className="h-3.5 w-3.5" /> Retake
                      </button>
                    )}
                  </div>
                </div>

                {/* Right: Quality Report OR Synthetic Demo Fixtures */}
                <div className="lg:col-span-2 space-y-4">
                  {uploadedImage?.quality_report ? (
                    <div className="rounded-xl border bg-forensic-surfaceAlt p-4 space-y-3">
                      <div className="flex items-center justify-between">
                        <h3 className="text-[11px] font-bold uppercase tracking-wider text-forensic-muted">Image Quality Report</h3>
                        <span className={`rounded-full px-2.5 py-0.5 text-[10.5px] font-bold tabular ${
                          uploadedImage.quality_status === 'PASS' ? 'bg-emerald-100 text-[#13744F] dark:bg-emerald-950/60 dark:text-emerald-300'
                          : uploadedImage.quality_status === 'WARNING' ? 'bg-amber-100 text-[#A87212] dark:bg-amber-950/60 dark:text-amber-300'
                          : 'bg-red-100 text-[#B83232] dark:bg-red-950/60 dark:text-red-300'
                        }`}>
                          {uploadedImage.quality_status} · {uploadedImage.quality_score}/100
                        </span>
                      </div>
                      <div className="text-[11px] space-y-1.5">
                        <p className="text-forensic-muted text-[10px] uppercase tracking-wide">SHA-256 (exact original bytes)</p>
                        <div className="flex items-center gap-1.5">
                          <code className="flex-1 break-all rounded-lg bg-forensic-surface border p-2 font-mono text-[10px]">
                            {uploadedImage.sha256_hash}
                          </code>
                          <button type="button" onClick={() => copyText(uploadedImage.sha256_hash)} className="btn-secondary p-2 shrink-0" title="Copy SHA-256">
                            <Copy className="h-3.5 w-3.5" />
                          </button>
                        </div>
                        <div className="grid grid-cols-2 gap-2 pt-1 font-mono text-[10.5px] tabular">
                          <div className="rounded-lg bg-forensic-surface border p-2">
                            <span className="block text-[9.5px] text-forensic-muted font-sans">Sharpness</span>
                            <strong>{uploadedImage.quality_report.metrics.sharpness_laplacian_var}</strong>
                          </div>
                          <div className="rounded-lg bg-forensic-surface border p-2">
                            <span className="block text-[9.5px] text-forensic-muted font-sans">Brightness</span>
                            <strong>{uploadedImage.quality_report.metrics.mean_brightness}</strong>
                          </div>
                          <div className="rounded-lg bg-forensic-surface border p-2">
                            <span className="block text-[9.5px] text-forensic-muted font-sans">Glare Ratio</span>
                            <strong>{(uploadedImage.quality_report.metrics.glare_ratio * 100).toFixed(1)}%</strong>
                          </div>
                          <div className="rounded-lg bg-forensic-surface border p-2">
                            <span className="block text-[9.5px] text-forensic-muted font-sans">File Size</span>
                            <strong>{(uploadedImage.file_size_bytes / 1024).toFixed(1)} KB</strong>
                          </div>
                        </div>
                      </div>
                      {(uploadedImage.quality_report.warnings || []).map((w, idx) => (
                        <div key={idx} className={`rounded-lg border p-2.5 text-[11px] ${
                          w.severity === 'CRITICAL' ? 'border-red-200 bg-red-50 text-[#B83232] dark:border-red-800/80 dark:bg-red-950/40 dark:text-red-300' : 'border-amber-200 bg-amber-50 text-amber-950 dark:border-amber-800/80 dark:bg-amber-950/40 dark:text-amber-200'
                        }`}>
                          <p className="font-semibold">{w.message}</p>
                          {w.remediation && <p className="mt-0.5 opacity-85">{w.remediation}</p>}
                        </div>
                      ))}
                    </div>
                  ) : (
                    <div className="rounded-xl border border-dashed bg-forensic-surfaceAlt p-4 space-y-2.5">
                      <div className="flex items-center gap-1.5 text-xs font-bold text-[#142C49] dark:text-sky-300">
                        <Sparkles className="h-4 w-4 text-[#D99A28]" /> Synthetic Demo Test Fixtures
                      </div>
                      <p className="text-[11px] text-forensic-muted leading-snug">
                        Test the real OpenCV calibration &amp; quality checks using watermarked synthetic photos:
                      </p>
                      <div className="grid grid-cols-1 gap-1.5 max-h-[265px] overflow-y-auto pr-1">
                        {SYNTHETIC_SCENARIOS.map((sc) => (
                          <button
                            key={sc.id}
                            type="button"
                            onClick={() => loadSyntheticFixture(sc.id)}
                            disabled={busy}
                            className="text-left rounded-lg border bg-forensic-surface px-3 py-2 hover:border-[#244B75] hover:bg-forensic-surfaceAlt transition-colors"
                          >
                            <p className="text-[11.5px] font-semibold text-forensic-text">{sc.label}</p>
                            <p className="text-[10px] text-forensic-muted">{sc.note}</p>
                          </button>
                        ))}
                      </div>
                    </div>
                  )}
                </div>
              </div>

              <div className="flex justify-between pt-3 border-t">
                <button onClick={() => setStep(2)} className="btn-secondary"><ChevronLeft className="h-4 w-4" /> Back</button>
                <button
                  onClick={async () => {
                    if (!isOnline) {
                      await saveOfflineQueueDraft();
                      return;
                    }
                    if (!uploadedImage) {
                      toast.error('Please upload & hash the captured image first.');
                      return;
                    }
                    setStep(4);
                    await runServerCalibration(false);
                  }}
                  disabled={busy || (!uploadedImage && isOnline)}
                  className={uploadedImage?.quality_report?.is_blocking ? 'btn-danger' : 'btn-primary'}
                >
                  {!isOnline
                    ? 'Save Offline Draft'
                    : busy
                      ? 'Running Calibration…'
                      : uploadedImage?.quality_report?.is_blocking
                        ? 'Continue (Blocked as INVALID IMAGE)'
                        : 'Proceed to Calibration'}{' '}
                  <ChevronRight className="h-4 w-4" />
                </button>
              </div>
            </div>
          )}

          {/* STEP 4 — REFERENCE COLOUR CARD CALIBRATION */}
          {step === 4 && (
            <div className="forensic-card p-5 lg:p-6 space-y-5">
              <div className="flex flex-wrap items-center justify-between gap-2 border-b pb-3">
                <div>
                  <h2 className="text-base font-bold">Step 4 — Reference Colour Card Calibration</h2>
                  <p className="text-xs text-forensic-muted mt-0.5">
                    Homography perspective rectification &amp; CIELAB illumination compensation. Original image remains untouched.
                  </p>
                </div>
                {calibration && (
                  <span className={`rounded-full px-3 py-1 text-[11px] font-bold border ${
                    calibration.calibration_quality === 'GOOD' ? 'bg-emerald-50 text-[#13744F] border-emerald-200 dark:bg-emerald-950/50 dark:text-emerald-300 dark:border-emerald-800'
                    : calibration.calibration_quality === 'ACCEPTABLE' ? 'bg-amber-50 text-[#A87212] border-amber-200 dark:bg-amber-950/50 dark:text-amber-300 dark:border-amber-800'
                    : 'bg-red-50 text-[#B83232] border-red-200 dark:bg-red-950/50 dark:text-red-300 dark:border-red-800'
                  }`}>
                    Calibration: {calibration.calibration_quality}
                  </span>
                )}
              </div>

              <div className="grid grid-cols-1 md:grid-cols-2 gap-5">
                <div>
                  <p className="text-[11px] font-bold uppercase tracking-wider text-forensic-muted mb-2">
                    Original Immutable Image (drag 4 corners if needed)
                  </p>
                  <div
                    ref={calImgContainerRef}
                    onPointerMove={handleCornerPointerMove}
                    onPointerUp={() => setDraggingCorner(null)}
                    onPointerLeave={() => setDraggingCorner(null)}
                    className="relative aspect-[3/2] w-full overflow-hidden rounded-xl border bg-[#0A1422] select-none touch-none"
                  >
                    {uploadedImage && (
                      <img src={authenticatedImageUrl(uploadedImage.url)} alt="Original" draggable={false} className="h-full w-full object-fill" />
                    )}
                    <svg className="pointer-events-none absolute inset-0 h-full w-full" viewBox="0 0 100 100" preserveAspectRatio="none">
                      <polygon
                        points={manualCorners.map((c) => `${c[0] * 100},${c[1] * 100}`).join(' ')}
                        fill="rgba(56, 189, 248, 0.14)"
                        stroke="#38BDF8"
                        strokeWidth="0.6"
                        strokeDasharray="2 1"
                      />
                    </svg>
                    {manualCorners.map((c, idx) => (
                      <button
                        key={idx}
                        type="button"
                        onPointerDown={() => setDraggingCorner(idx)}
                        style={{ left: `${c[0] * 100}%`, top: `${c[1] * 100}%` }}
                        className="absolute -translate-x-1/2 -translate-y-1/2 h-5 w-5 rounded-full bg-sky-400 border-2 border-[#142C49] shadow cursor-move flex items-center justify-center text-[9px] font-bold text-[#142C49]"
                        title={`Corner ${idx + 1}`}
                      >
                        {idx + 1}
                      </button>
                    ))}
                  </div>
                  <div className="mt-2.5 flex flex-wrap gap-2">
                    <button onClick={() => runServerCalibration(false)} disabled={busy} className="btn-secondary text-xs">
                      <RefreshCw className="h-3.5 w-3.5" /> Auto-Detect Card
                    </button>
                    <button onClick={() => runServerCalibration(true)} disabled={busy} className="btn-primary text-xs">
                      Apply Manual Corners
                    </button>
                  </div>
                </div>

                <div>
                  <p className="text-[11px] font-bold uppercase tracking-wider text-forensic-muted mb-2">
                    Calibrated Analysis Copy (Stored Separately)
                  </p>
                  <div className="relative aspect-[3/2] w-full overflow-hidden rounded-xl border bg-[#0A1422] flex items-center justify-center">
                    {calibration?.calibrated_image_url ? (
                      <img src={authenticatedImageUrl(calibration.calibrated_image_url)} alt="Calibrated copy" className="h-full w-full object-contain" />
                    ) : (
                      <div className="text-center p-6 text-slate-400 text-xs">
                        <AlertTriangle className="mx-auto h-8 w-8 mb-2 text-[#D99A28]" />
                        <p className="font-semibold text-slate-200">No calibrated image generated</p>
                        <p className="text-[11px] mt-1">Align corners manually over the reference card or proceed to record as INCONCLUSIVE.</p>
                      </div>
                    )}
                  </div>
                  {calibration && (
                    <div className="mt-2.5 grid grid-cols-3 gap-2 text-center text-xs tabular">
                      <div className="rounded-lg border bg-forensic-surfaceAlt p-2.5">
                        <p className="text-[10px] uppercase tracking-wide text-forensic-muted">Patches</p>
                        <p className="font-mono font-bold text-sm mt-0.5">{calibration.patches_detected_count}/{calibration.patches_expected_count}</p>
                      </div>
                      <div className="rounded-lg border bg-forensic-surfaceAlt p-2.5">
                        <p className="text-[10px] uppercase tracking-wide text-forensic-muted">ΔE00 Before</p>
                        <p className="font-mono font-bold text-sm text-[#D99A28] mt-0.5">{calibration.mean_delta_e_before ?? '—'}</p>
                      </div>
                      <div className="rounded-lg border bg-forensic-surfaceAlt p-2.5">
                        <p className="text-[10px] uppercase tracking-wide text-forensic-muted">ΔE00 After</p>
                        <p className="font-mono font-bold text-sm text-[#16865B] mt-0.5">{calibration.mean_delta_e_after ?? '—'}</p>
                      </div>
                    </div>
                  )}
                </div>
              </div>

              {calibration?.observed_patches && calibration.observed_patches.length > 0 && (
                <div className="overflow-x-auto rounded-lg border">
                  <table className="forensic-table">
                    <thead>
                      <tr>
                        <th>Patch</th>
                        <th>Reference</th>
                        <th>Observed (Raw)</th>
                        <th>Calibrated</th>
                        <th>ΔE00 Before</th>
                        <th>ΔE00 After</th>
                      </tr>
                    </thead>
                    <tbody className="font-mono text-[11px] tabular">
                      {calibration.observed_patches.map((p) => (
                        <tr key={p.patch_code}>
                          <td className="font-sans font-semibold text-forensic-text">{p.label}</td>
                          <td><span className="inline-block h-4 w-9 rounded border align-middle" style={{ background: rgbCss(p.expected_rgb) }} /></td>
                          <td><span className="inline-block h-4 w-9 rounded border align-middle" style={{ background: rgbCss(p.observed_rgb_before) }} /></td>
                          <td><span className="inline-block h-4 w-9 rounded border align-middle" style={{ background: rgbCss(p.observed_rgb_after) }} /></td>
                          <td className="text-[#D99A28]">{p.delta_e_before.toFixed(2)}</td>
                          <td className="font-bold text-[#16865B]">{p.delta_e_after.toFixed(2)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              <div className="flex justify-between pt-3 border-t">
                <button onClick={() => setStep(3)} className="btn-secondary"><ChevronLeft className="h-4 w-4" /> Back</button>
                <button onClick={() => setStep(5)} className="btn-primary">
                  Select Reaction Region <ChevronRight className="h-4 w-4" />
                </button>
              </div>
            </div>
          )}

          {/* STEP 5 — REACTION REGION (ROI) SELECTION */}
          {step === 5 && (
            <div className="forensic-card p-5 lg:p-6 space-y-5">
              <div className="border-b pb-3">
                <h2 className="text-base font-bold">Step 5 — Test Reaction Region (ROI) Selection</h2>
                <p className="text-xs text-forensic-muted mt-0.5">
                  Click anywhere on the image to reposition the sampling box over the reaction liquid well. Background &amp; specular glare outliers are automatically filtered in CIELAB space.
                </p>
              </div>

              <div className="grid grid-cols-1 lg:grid-cols-3 gap-5">
                <div className="lg:col-span-2">
                  <div
                    ref={roiImgRef}
                    onClick={handleRoiClick}
                    className="relative aspect-[3/2] w-full overflow-hidden rounded-xl border bg-[#0A1422] cursor-crosshair select-none"
                  >
                    <img
                      src={authenticatedImageUrl(calibration?.calibrated_image_url || uploadedImage?.url)}
                      alt="ROI selection surface"
                      draggable={false}
                      className="h-full w-full object-fill"
                    />
                    <div
                      style={{
                        left: `${roi.x * 100}%`,
                        top: `${roi.y * 100}%`,
                        width: `${roi.w * 100}%`,
                        height: `${roi.h * 100}%`,
                      }}
                      className="pointer-events-none absolute border-2 border-emerald-400 bg-emerald-400/15 shadow-[0_0_0_9999px_rgba(10,20,34,0.42)]"
                    >
                      <span className="absolute -top-5 left-0 rounded bg-[#16865B] px-1.5 py-0.5 text-[9.5px] font-bold text-white whitespace-nowrap">
                        ROI ({roiMode})
                      </span>
                    </div>
                  </div>
                </div>

                <div className="rounded-xl border bg-forensic-surfaceAlt p-4 space-y-4 text-xs h-fit">
                  <div className="flex items-center gap-1.5 font-bold text-forensic-text">
                    <Crosshair className="h-4 w-4 text-[#16865B]" /> ROI Parameters
                  </div>
                  <label className="block space-y-1">
                    <span className="text-forensic-muted flex justify-between">
                      <span>Width</span><strong className="font-mono tabular">{(roi.w * 100).toFixed(0)}%</strong>
                    </span>
                    <input type="range" min="0.06" max="0.45" step="0.01" value={roi.w} onChange={(e) => { setRoi((r) => ({ ...r, w: Number(e.target.value) })); setRoiMode('MANUAL'); }} className="w-full" />
                  </label>
                  <label className="block space-y-1">
                    <span className="text-forensic-muted flex justify-between">
                      <span>Height</span><strong className="font-mono tabular">{(roi.h * 100).toFixed(0)}%</strong>
                    </span>
                    <input type="range" min="0.06" max="0.45" step="0.01" value={roi.h} onChange={(e) => { setRoi((r) => ({ ...r, h: Number(e.target.value) })); setRoiMode('MANUAL'); }} className="w-full" />
                  </label>
                  <div className="font-mono text-[11px] bg-forensic-surface border rounded-lg p-2.5 tabular">
                    x={roi.x.toFixed(3)}, y={roi.y.toFixed(3)}<br />
                    w={roi.w.toFixed(3)}, h={roi.h.toFixed(3)}
                  </div>
                  <p className="text-[11px] text-forensic-muted leading-relaxed">
                    Exact normalized coordinates are archived with the record for scientific reproducibility.
                  </p>
                </div>
              </div>

              <div className="flex justify-between pt-3 border-t">
                <button onClick={() => setStep(4)} className="btn-secondary"><ChevronLeft className="h-4 w-4" /> Back</button>
                <button onClick={runAnalysis} disabled={busy} className="btn-success">
                  {busy ? 'Analysing CIELAB & ΔE00…' : 'Run Automated Analysis'} <ChevronRight className="h-4 w-4" />
                </button>
              </div>
            </div>
          )}

          {/* STEP 6 — ANALYSIS RESULTS & CIELAB EXPLORER */}
          {step === 6 && analysis && (
            <div className="forensic-card p-5 lg:p-6 space-y-5">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b pb-3">
                <div>
                  <h2 className="text-base font-bold">Step 6 — Explainable Colorimetric Analysis</h2>
                  <p className="text-xs font-mono text-forensic-muted mt-0.5">
                    {analysis.algorithm_version} · Mode: {analysis.classifier_mode}
                  </p>
                </div>
                <OutcomeBadge outcome={analysis.outcome} size="md" />
              </div>

              <ScientificDisclaimer compact />

              <div className="grid grid-cols-1 lg:grid-cols-3 gap-4">
                <div className="rounded-xl border bg-forensic-surfaceAlt p-4 space-y-3">
                  <p className="text-[10.5px] font-bold uppercase tracking-wider text-forensic-muted">Sampled Reaction Zone</p>
                  <div className="flex items-center gap-3">
                    {region?.roi_crop_url && (
                      <img src={authenticatedImageUrl(region.roi_crop_url)} alt="ROI crop" className="h-16 w-16 rounded-lg border object-cover shadow-sm" />
                    )}
                    <div className="h-16 flex-1 rounded-lg border shadow-inner" style={{ background: rgbCss(analysis.measured_rgb) }} />
                  </div>
                  {analysis.measured_lab && (
                    <div className="grid grid-cols-3 gap-1.5 text-center font-mono text-xs tabular">
                      <div className="rounded-lg bg-forensic-surface border p-2"><span className="block text-[9.5px] text-forensic-muted">L*</span><strong>{analysis.measured_lab.L.toFixed(1)}</strong></div>
                      <div className="rounded-lg bg-forensic-surface border p-2"><span className="block text-[9.5px] text-forensic-muted">a*</span><strong>{analysis.measured_lab.a.toFixed(1)}</strong></div>
                      <div className="rounded-lg bg-forensic-surface border p-2"><span className="block text-[9.5px] text-forensic-muted">b*</span><strong>{analysis.measured_lab.b.toFixed(1)}</strong></div>
                    </div>
                  )}
                  <div className="text-[11px] space-y-1 text-forensic-muted pt-1 border-t tabular">
                    <p className="flex justify-between"><span>Match Score (heuristic):</span><strong className="font-mono text-forensic-text">{analysis.confidence_score != null ? `${(analysis.confidence_score * 100).toFixed(1)}%` : 'N/A'}</strong></p>
                    <p className="flex justify-between"><span>Uncertainty:</span><strong className="font-mono text-forensic-text">{analysis.uncertainty_score != null ? `${(analysis.uncertainty_score * 100).toFixed(1)}%` : 'High'}</strong></p>
                    <p className="flex justify-between"><span>Background Filtered:</span><strong className="font-mono text-forensic-text">{region?.background_removed_ratio != null ? `${(region.background_removed_ratio * 100).toFixed(1)}%` : '—'}</strong></p>
                  </div>
                </div>

                <div className="lg:col-span-2 rounded-xl border bg-forensic-surfaceAlt p-4">
                  <p className="text-[10.5px] font-bold uppercase tracking-wider text-forensic-muted mb-2">
                    Perceptual CIELAB Chromaticity Map (a* vs b*)
                  </p>
                  <div className="h-52 w-full">
                    <ResponsiveContainer width="100%" height="100%">
                      <ScatterChart margin={{ top: 10, right: 20, bottom: 10, left: 0 }}>
                        <CartesianGrid strokeDasharray="3 3" stroke="currentColor" className="text-slate-300/60 dark:text-slate-700/70" />
                        <XAxis type="number" dataKey="a" name="a* (Green↔Red)" domain={[-60, 80]} tick={{ fontSize: 10, fill: 'var(--text-muted)' }} />
                        <YAxis type="number" dataKey="b" name="b* (Blue↔Yellow)" domain={[-80, 80]} tick={{ fontSize: 10, fill: 'var(--text-muted)' }} />
                        <ZAxis range={[120, 200]} />
                        <ReferenceLine x={0} stroke="#94a3b8" />
                        <ReferenceLine y={0} stroke="#94a3b8" />
                        <Tooltip content={<ForensicChartTooltip />} cursor={{ strokeDasharray: '3 3' }} />
                        <Scatter
                          name="Reference Clusters"
                          data={analysis.reference_comparisons.map((c) => ({
                            name: c.outcome_label,
                            a: c.reference_lab.a,
                            b: c.reference_lab.b,
                          }))}
                          fill="#244B75"
                        />
                        {analysis.measured_lab && (
                          <Scatter
                            name="Observed Sample"
                            data={[{ name: 'Measured ROI', a: analysis.measured_lab.a, b: analysis.measured_lab.b }]}
                            fill="#C74747"
                          />
                        )}
                      </ScatterChart>
                    </ResponsiveContainer>
                  </div>
                  <p className="text-[10.5px] text-forensic-muted mt-1">
                    Blue markers: configured profile reference clusters (DEMO synthetic). Red marker: calibrated observed sample ROI.
                  </p>
                </div>
              </div>

              <div className="rounded-xl border bg-forensic-surfaceAlt p-4 text-xs">
                <p className="font-bold text-forensic-text mb-1">Decision Rationale</p>
                <p className="text-forensic-muted leading-relaxed">{analysis.decision_rationale}</p>
              </div>

              {analysis.reference_comparisons.length > 0 && (
                <div className="overflow-x-auto rounded-lg border">
                  <table className="forensic-table">
                    <thead>
                      <tr>
                        <th>Reference Category</th>
                        <th>Swatch</th>
                        <th>CIEDE2000 (ΔE00)</th>
                        <th>Max Threshold</th>
                        <th>Boundary</th>
                      </tr>
                    </thead>
                    <tbody className="tabular">
                      {analysis.reference_comparisons.map((c) => (
                        <tr key={c.outcome_label}>
                          <td className="font-semibold text-forensic-text">{c.outcome_label}</td>
                          <td><span className="inline-block h-4 w-9 rounded border" style={{ background: rgbCss(c.reference_rgb) }} /></td>
                          <td className="font-mono font-bold">{c.delta_e_2000.toFixed(2)}</td>
                          <td className="font-mono text-forensic-muted">≤ {c.max_delta_e_threshold.toFixed(1)}</td>
                          <td>
                            <span className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${c.within_boundary ? 'bg-emerald-100 text-[#13744F] dark:bg-emerald-950/60 dark:text-emerald-300' : 'bg-amber-100 text-[#A87212] dark:bg-amber-950/60 dark:text-amber-300'}`}>
                              {c.within_boundary ? 'WITHIN' : 'OUTSIDE'}
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}

              {analysis.warnings.length > 0 && (
                <div className="space-y-1.5">
                  {analysis.warnings.map((w, i) => (
                    <div key={i} className={`rounded-lg border p-2.5 text-xs ${
                      w.severity === 'CRITICAL' ? 'border-red-200 bg-red-50 text-[#B83232] dark:border-red-800/80 dark:bg-red-950/40 dark:text-red-300'
                      : w.severity === 'WARNING' ? 'border-amber-200 bg-amber-50 text-amber-950 dark:border-amber-800/80 dark:bg-amber-950/40 dark:text-amber-200'
                      : 'border-sky-200 bg-sky-50 text-sky-900 dark:border-sky-800/80 dark:bg-sky-950/40 dark:text-sky-200'
                    }`}>
                      <strong>{w.code}:</strong> {w.message}
                    </div>
                  ))}
                </div>
              )}

              <div className="flex justify-between pt-3 border-t">
                <button onClick={() => setStep(5)} className="btn-secondary"><ChevronLeft className="h-4 w-4" /> Adjust ROI</button>
                <button onClick={() => setStep(7)} className="btn-primary">
                  Review &amp; Sign Evidence <ChevronRight className="h-4 w-4" />
                </button>
              </div>
            </div>
          )}

          {/* STEP 7 — RESULT REVIEW & SIGNING */}
          {step === 7 && (
            <div className="forensic-card p-5 lg:p-6 space-y-5">
              <div className="border-b pb-3">
                <h2 className="text-base font-bold">Step 7 — Officer Review &amp; Cryptographic Evidence Seal</h2>
                <p className="text-xs text-forensic-muted mt-0.5">
                  Machine-generated classification is preserved immutably. Add officer observations or flag disagreement separately for forensic review.
                </p>
              </div>

              <ScientificDisclaimer />

              <div className="grid grid-cols-1 md:grid-cols-3 gap-3 text-xs">
                <div className="rounded-xl border bg-forensic-surfaceAlt p-3.5">
                  <p className="text-[10px] uppercase tracking-wider text-forensic-muted">Evidence / Case</p>
                  <p className="font-mono font-bold mt-1">{testRecord?.evidence_id}</p>
                  <p className="font-mono text-[11px] text-forensic-muted">{caseRecord?.case_number}</p>
                </div>
                <div className="rounded-xl border bg-forensic-surfaceAlt p-3.5">
                  <p className="text-[10px] uppercase tracking-wider text-forensic-muted">Machine Outcome (Preserved)</p>
                  <div className="mt-1.5"><OutcomeBadge outcome={analysis?.outcome} /></div>
                </div>
                <div className="rounded-xl border bg-forensic-surfaceAlt p-3.5">
                  <p className="text-[10px] uppercase tracking-wider text-forensic-muted">Calibration / Quality</p>
                  <p className="font-bold mt-1">{calibration?.calibration_quality || '—'} / {uploadedImage?.quality_status || '—'}</p>
                </div>
              </div>

              <div className="space-y-3">
                <div>
                  <label className="block text-xs font-semibold mb-1.5">Officer Observations &amp; Field Notes</label>
                  <textarea
                    rows={3}
                    className="forensic-input"
                    value={observations}
                    onChange={(e) => setObservations(e.target.value)}
                    placeholder="Document lighting conditions, pouch reaction timing, visual notes, or reason for requesting review…"
                  />
                </div>
                <div className="flex flex-wrap gap-5 text-xs">
                  <label className="flex items-center gap-2 cursor-pointer">
                    <input type="checkbox" checked={disagreed} onChange={(e) => setDisagreed(e.target.checked)} />
                    Officer disagrees with automated reading (escalate without overwriting machine outcome)
                  </label>
                  <label className="flex items-center gap-2 cursor-pointer">
                    <input type="checkbox" checked={requestManual} onChange={(e) => setRequestManual(e.target.checked)} />
                    Request manual forensic review
                  </label>
                </div>
              </div>

              <div className="flex flex-wrap justify-between gap-2 pt-3 border-t">
                <button onClick={() => setStep(6)} className="btn-secondary"><ChevronLeft className="h-4 w-4" /> Back</button>
                <div className="flex flex-wrap gap-2">
                  <button onClick={() => setStep(3)} className="btn-secondary">Recapture Image</button>
                  <button onClick={() => handleFinalSubmit(true)} disabled={busy} className="btn-secondary">Save as Draft</button>
                  <button onClick={() => handleFinalSubmit(false)} disabled={busy} className="btn-success">
                    <ShieldCheck className="h-4 w-4" /> {busy ? 'Signing Manifest…' : 'Submit & Sign Evidence'}
                  </button>
                </div>
              </div>
            </div>
          )}
        </motion.div>
      </AnimatePresence>
    </PageMotion>
  );
};
