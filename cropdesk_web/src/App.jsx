import React, { useEffect, useRef, useState } from 'react';
import {
  Sprout, ShieldCheck, BookOpen, Activity, Landmark, UserCheck,
  ClipboardList, Camera, Mic, Square, AlertTriangle, CheckCircle2, Send, FileText, Volume2, Video, HelpCircle,
  Sun, Moon, LogIn, LogOut, UserPlus, X,
} from 'lucide-react';
import { LANGUAGES, t, translateStatus } from './i18n.js';
import { apiRequest, demoLogin, fetchAuthRoles, mediaUrl, registerAccount } from './api.js';

const REVIEWER_ROLES = new Set(['officer', 'agronomist', 'scientist', 'admin']);

export default function App() {
  const [lang, setLang] = useState('en');
  const [theme, setTheme] = useState(() => localStorage.getItem('cropdesk_theme') || 'light');
  const [user, setUser] = useState(null);
  const [token, setToken] = useState(() => localStorage.getItem('cropdesk_token') || null);
  const [authModalOpen, setAuthModalOpen] = useState(false);
  const [authTab, setAuthTab] = useState('login');
  const [authRoles, setAuthRoles] = useState([]);
  const [authBusy, setAuthBusy] = useState(false);
  const [authError, setAuthError] = useState('');
  const [loginForm, setLoginForm] = useState({ username: '', password: '' });
  const [regForm, setRegForm] = useState({
    name: '',
    username: '',
    password: '',
    role: 'farmer',
    district: 'Kolar, Karnataka',
    preferred_lang: 'en',
  });
  const [tab, setTab] = useState('intake');
  const [health, setHealth] = useState(null);
  const [cases, setCases] = useState([]);

  // Crop Advisor state
  const [cropForm, setCropForm] = useState({
    nitrogen: 90, phosphorus: 42, potassium: 43,
    temperature: 24, humidity: 80, ph: 6.5, rainfall: 180,
  });
  const [cropResult, setCropResult] = useState(null);

  // Sensors & Govt Hub state
  const [sensorData, setSensorData] = useState(null);
  const [govtDash, setGovtDash] = useState(null);
  const [mandiPrices, setMandiPrices] = useState([]);

  // References state
  const [refQueryEdited, setRefQueryEdited] = useState(false);
  const [refQuery, setRefQuery] = useState(t('en', 'defaultRefQuery'));
  const [refCrop, setRefCrop] = useState('All');
  const [refs, setRefs] = useState([]);
  const [refSearchInfo, setRefSearchInfo] = useState(null);

  // Multimodal Intake & Case Detail state
  const [intakeImage, setIntakeImage] = useState(null);
  const [intakeImagePreview, setIntakeImagePreview] = useState(null);
  const [intakeVideo, setIntakeVideo] = useState(null);
  const [intakeAudio, setIntakeAudio] = useState(null);
  const [recording, setRecording] = useState(false);
  const mediaRecRef = useRef(null);
  const audioChunksRef = useRef([]);
  const [weatherEdited, setWeatherEdited] = useState(false);
  const [districtEdited, setDistrictEdited] = useState(false);
  const [notesEdited, setNotesEdited] = useState(false);
  const [intakeForm, setIntakeForm] = useState({
    crop_type: 'Auto',
    crop_age_days: '45',
    growth_stage: '',
    observed_weather: '',
    district: t('en', 'defaultDistrict'),
    farmer_notes: '',
  });
  const [submittingCase, setSubmittingCase] = useState(false);
  const [intakeError, setIntakeError] = useState('');
  const [activeCase, setActiveCase] = useState(null);
  const [localizedView, setLocalizedView] = useState(null);
  const [summaryAudioUrl, setSummaryAudioUrl] = useState(null);
  const [clarifyText, setClarifyText] = useState('');
  const [askText, setAskText] = useState('');
  const [askResult, setAskResult] = useState(null);

  // Officer Workbench & Follow-up state
  const [officerCase, setOfficerCase] = useState(null);
  const [officerDraft, setOfficerDraft] = useState('');
  const [officerNotes, setOfficerNotes] = useState('');
  const [officerTargetLang, setOfficerTargetLang] = useState('kn');
  const [officerBusy, setOfficerBusy] = useState(false);
  const [followupFile, setFollowupFile] = useState(null);
  const [followupEdited, setFollowupEdited] = useState(false);
  const [followupNotes, setFollowupNotes] = useState(t('en', 'followupDefault'));

  const loginAsRole = async (username, password, currentLang = lang) => {
    const res = await demoLogin(username, password, currentLang);
    localStorage.setItem('cropdesk_token', res.access_token);
    setToken(res.access_token);
    setUser(res.user);
    setActiveCase(null);
    setOfficerCase(null);
    setAuthError('');
    setAuthModalOpen(false);
    if (REVIEWER_ROLES.has(res.user.role)) {
      setTab('officer');
    } else {
      setTab('intake');
    }
  };

  useEffect(() => {
    document.documentElement.setAttribute('data-theme', theme);
    localStorage.setItem('cropdesk_theme', theme);
  }, [theme]);

  useEffect(() => {
    apiRequest('/health').then(setHealth).catch(() => setHealth({ status: 'offline' }));
    fetchAuthRoles('en').then((r) => setAuthRoles(r.roles || [])).catch(() => {});
    const saved = localStorage.getItem('cropdesk_token');
    if (saved) {
      apiRequest('/api/v1/auth/me?lang=en', {}, saved)
        .then((u) => {
          setUser(u);
          setToken(saved);
        })
        .catch(() => {
          localStorage.removeItem('cropdesk_token');
          loginAsRole('farmer', 'farmer123', 'en').catch(() => {});
        });
    } else {
      loginAsRole('farmer', 'farmer123', 'en').catch(() => {});
    }
  }, []);

  // Re-localize default form values & live backend entities whenever `lang` switches
  useEffect(() => {
    setIntakeForm((prev) => ({
      ...prev,
      district: districtEdited ? prev.district : t(lang, 'defaultDistrict'),
    }));
    if (!followupEdited) setFollowupNotes(t(lang, 'followupDefault'));
    if (!refQueryEdited) setRefQuery(t(lang, 'defaultRefQuery'));
    setSummaryAudioUrl(null);
    setAskResult(null);
    fetchAuthRoles(lang).then((r) => setAuthRoles(r.roles || [])).catch(() => {});
    setAskResult(null);

    if (token) {
      apiRequest(`/api/v1/auth/me?lang=${encodeURIComponent(lang)}`, {}, token)
        .then(setUser)
        .catch(() => {});
      apiRequest(`/api/v1/cases?lang=${encodeURIComponent(lang)}`, {}, token)
        .then((res) => setCases(res.cases || []))
        .catch(() => {});
      if (activeCase?.id) {
        apiRequest(`/api/v1/cases/${activeCase.id}?lang=${encodeURIComponent(lang)}`, {}, token)
          .then(setActiveCase)
          .catch(() => {});
      }
      if (officerCase?.id) {
        apiRequest(`/api/v1/cases/${officerCase.id}?lang=${encodeURIComponent(lang)}`, {}, token)
          .then((detail) => {
            setOfficerCase(detail);
            setOfficerDraft(
              (lang !== 'en'
                ? (detail.approved_advisory_localized || detail.draft_advisory_localized)
                : (detail.approved_advisory_en || detail.draft_advisory_en)) || ''
            );
          })
          .catch(() => {});
      }
    }
  }, [lang]);

  // Dynamically localize APPROVED advisory text + voice audio whenever activeCase or selected lang changes
  useEffect(() => {
    if (!token || !activeCase || activeCase.status !== 'APPROVED') {
      setLocalizedView(null);
      return;
    }
    apiRequest(`/api/v1/cases/${activeCase.id}/localize?lang=${encodeURIComponent(lang)}`, {}, token)
      .then(setLocalizedView)
      .catch(() => setLocalizedView(null));
  }, [activeCase?.id, activeCase?.status, lang, token]);

  useEffect(() => {
    if (!token) return;
    apiRequest(`/api/v1/cases?lang=${encodeURIComponent(lang)}`, {}, token)
      .then((res) => setCases(res.cases || []))
      .catch(() => setCases([]));
  }, [token, tab]);

  useEffect(() => {
    if (tab === 'sensors') {
      apiRequest('/api/sensor_data').then(setSensorData).catch(() => {});
    } else if (tab === 'govt') {
      apiRequest(`/api/govt/dashboard?state=Karnataka&lang=${encodeURIComponent(lang)}`).then(setGovtDash).catch(() => {});
      apiRequest(`/api/govt/mandi/prices?state=Karnataka&limit=6&lang=${encodeURIComponent(lang)}`)
        .then((r) => setMandiPrices(r.data || []))
        .catch(() => {});
    } else if (tab === 'refs') {
      apiRequest(`/api/v1/references?crop=${encodeURIComponent(refCrop)}&lang=${encodeURIComponent(lang)}`)
        .then((r) => {
          setRefs(r.references || []);
          setRefSearchInfo(null);
        })
        .catch(() => {});
    }
  }, [tab, refCrop, lang]);

  const handleRefSearch = async (e) => {
    e.preventDefault();
    if (!refQuery.trim()) {
      const r = await apiRequest(`/api/v1/references?crop=${encodeURIComponent(refCrop)}&lang=${encodeURIComponent(lang)}`);
      setRefs(r.references || []);
      setRefSearchInfo(null);
      return;
    }
    const r = await apiRequest(
      `/api/v1/references/search?q=${encodeURIComponent(refQuery)}&crop=${encodeURIComponent(refCrop)}&top_k=5&lang=${encodeURIComponent(lang)}`
    );
    setRefs((r.results || []).map((hit) => ({ ...hit.doc, _rrf_score: hit.rrf_score })));
    setRefSearchInfo(`${t(lang, 'matchedRefsPrefix')}: ${r.count}`);
  };

  const handleCropSubmit = async (e) => {
    e.preventDefault();
    const res = await apiRequest(`/api/predict_crop?lang=${encodeURIComponent(lang)}`, {
      method: 'POST',
      body: JSON.stringify(cropForm),
    });
    setCropResult(res);
  };

  const handleLoginSubmit = async (e) => {
    e.preventDefault();
    setAuthBusy(true);
    setAuthError('');
    try {
      await loginAsRole(loginForm.username, loginForm.password, lang);
    } catch (err) {
      setAuthError(err.message);
    } finally {
      setAuthBusy(false);
    }
  };

  const handleRegisterSubmit = async (e) => {
    e.preventDefault();
    setAuthBusy(true);
    setAuthError('');
    try {
      const res = await registerAccount({ ...regForm, preferred_lang: regForm.preferred_lang || lang }, lang);
      localStorage.setItem('cropdesk_token', res.access_token);
      setToken(res.access_token);
      setUser(res.user);
      setActiveCase(null);
      setOfficerCase(null);
      setAuthModalOpen(false);
      setTab(REVIEWER_ROLES.has(res.user.role) ? 'officer' : 'intake');
    } catch (err) {
      setAuthError(err.message);
    } finally {
      setAuthBusy(false);
    }
  };

  const handleLogout = () => {
    localStorage.removeItem('cropdesk_token');
    setToken(null);
    setUser(null);
    setCases([]);
    setActiveCase(null);
    setOfficerCase(null);
    setTab('intake');
    setAuthTab('login');
    setAuthModalOpen(true);
  };

  const handleImageSelect = (e) => {
    const file = e.target.files?.[0];
    if (!file) return;
    setIntakeImage(file);
    setIntakeImagePreview(URL.createObjectURL(file));
  };

  const toggleRecording = async () => {
    if (recording && mediaRecRef.current) {
      mediaRecRef.current.stop();
      setRecording(false);
      return;
    }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const rec = new MediaRecorder(stream);
      audioChunksRef.current = [];
      rec.ondataavailable = (ev) => {
        if (ev.data.size > 0) audioChunksRef.current.push(ev.data);
      };
      rec.onstop = () => {
        const blob = new Blob(audioChunksRef.current, { type: 'audio/webm' });
        const file = new File([blob], 'voice_note.webm', { type: 'audio/webm' });
        setIntakeAudio(file);
        stream.getTracks().forEach((tr) => tr.stop());
      };
      mediaRecRef.current = rec;
      rec.start();
      setRecording(true);
    } catch (err) {
      setIntakeError(`Microphone unavailable (${err.message}).`);
    }
  };

  const handleSubmitCase = async (e) => {
    e.preventDefault();
    setIntakeError('');
    setAskResult(null);
    setSummaryAudioUrl(null);
    if (!intakeImage && !intakeVideo) {
      setIntakeError(t(lang, 'selectPhotoFirst'));
      return;
    }
    setSubmittingCase(true);
    try {
      const fd = new FormData();
      if (intakeImage) fd.append('image', intakeImage);
      if (intakeVideo) fd.append('video', intakeVideo);
      if (intakeAudio) fd.append('audio', intakeAudio);
      fd.append('crop_type', intakeForm.crop_type);
      if (intakeForm.crop_age_days) fd.append('crop_age_days', intakeForm.crop_age_days);
      if (intakeForm.growth_stage) fd.append('growth_stage', intakeForm.growth_stage);
      fd.append('observed_weather', intakeForm.observed_weather);
      fd.append('district', intakeForm.district);
      fd.append('farmer_notes', intakeForm.farmer_notes);
      fd.append('language', lang);

      const created = await apiRequest('/api/v1/cases', { method: 'POST', body: fd }, token);
      setActiveCase(created);
      setIntakeAudio(null);
      setIntakeVideo(null);
      setAskText('');
      setTab('cases');
    } catch (err) {
      setIntakeError(err.message);
    } finally {
      setSubmittingCase(false);
    }
  };

  const openCaseDetail = async (caseId) => {
    const detail = await apiRequest(`/api/v1/cases/${caseId}?lang=${encodeURIComponent(lang)}`, {}, token);
    setActiveCase(detail);
    setAskResult(null);
    setSummaryAudioUrl(null);
  };

  const handleClarifyCase = async (e) => {
    e.preventDefault();
    if (!activeCase || !clarifyText.trim()) return;
    const updated = await apiRequest(
      `/api/v1/cases/${activeCase.id}/clarify`,
      { method: 'POST', body: JSON.stringify({ answer_notes: clarifyText, language: lang }) },
      token
    );
    setActiveCase(updated);
    setClarifyText('');
  };

  const handleAskCase = async (e) => {
    e.preventDefault();
    if (!activeCase || !askText.trim()) return;
    const res = await apiRequest(
      `/api/v1/cases/${activeCase.id}/ask`,
      { method: 'POST', body: JSON.stringify({ question: askText, language: lang }) },
      token
    );
    setAskResult(res);
  };

  const handleListenSummary = async () => {
    if (!activeCase) return;
    const parts = [
      `${t(lang, 'caseCardTitle')}: ${activeCase.crop_type}, ${activeCase.growth_stage}.`,
      ...(activeCase.visible_symptoms?.symptom_descriptions || []).slice(0, 2),
      ...(activeCase.possible_causes || []).slice(0, 2).map((c) => `${c.cause_name}.`),
      ...(activeCase.assistant_questions || []).slice(0, 2),
    ];
    const spoken = parts.join(' ');
    const res = await apiRequest('/api/v1/tts/speak', {
      method: 'POST',
      body: JSON.stringify({ text: spoken, lang }),
    });
    setSummaryAudioUrl(res.audio_url);
  };

  const openOfficerCase = async (caseId) => {
    const detail = await apiRequest(`/api/v1/cases/${caseId}?lang=${encodeURIComponent(lang)}`, {}, token);
    setOfficerCase(detail);
    setOfficerDraft(
      (lang !== 'en'
        ? (detail.approved_advisory_localized || detail.draft_advisory_localized)
        : (detail.approved_advisory_en || detail.draft_advisory_en)) || ''
    );
    setOfficerNotes(detail.officer_notes || '');
    setOfficerTargetLang(lang || detail.language || 'kn');
  };

  const handleApproveCase = async () => {
    if (!officerCase) return;
    setOfficerBusy(true);
    try {
      const updated = await apiRequest(
        `/api/v1/cases/${officerCase.id}/approve`,
        {
          method: 'POST',
          body: JSON.stringify({
            approved_advisory_en: officerDraft,
            officer_notes: officerNotes,
            target_language: officerTargetLang,
          }),
        },
        token
      );
      setOfficerCase(updated);
      setActiveCase(updated);
      const listRes = await apiRequest(`/api/v1/cases?lang=${encodeURIComponent(lang)}`, {}, token);
      setCases(listRes.cases || []);
    } finally {
      setOfficerBusy(false);
    }
  };

  const handleRequestReupload = async () => {
    if (!officerCase) return;
    setOfficerBusy(true);
    try {
      const updated = await apiRequest(
        `/api/v1/cases/${officerCase.id}/request-reupload?lang=${encodeURIComponent(lang)}`,
        {
          method: 'POST',
          body: JSON.stringify({
            reason: officerNotes || t(lang, 'reuploadPromptTitle'),
          }),
        },
        token
      );
      setOfficerCase(updated);
      const listRes = await apiRequest(`/api/v1/cases?lang=${encodeURIComponent(lang)}`, {}, token);
      setCases(listRes.cases || []);
    } finally {
      setOfficerBusy(false);
    }
  };

  const handleSubmitFollowup = async (e) => {
    e.preventDefault();
    if (!activeCase || !followupFile) return;
    const fd = new FormData();
    fd.append('image', followupFile);
    fd.append('farmer_notes', followupNotes);
    fd.append('language', lang);
    const created = await apiRequest(`/api/v1/cases/${activeCase.id}/followup`, { method: 'POST', body: fd }, token);
    setActiveCase(created);
    setFollowupFile(null);
    const listRes = await apiRequest(`/api/v1/cases?lang=${encodeURIComponent(lang)}`, {}, token);
    setCases(listRes.cases || []);
  };

  const statusBadgeClass = (s) => {
    if (s === 'APPROVED') return 'badge badge-green';
    if (s === 'ESCALATED' || s === 'REUPLOAD_REQUESTED') return 'badge badge-red';
    return 'badge badge-amber';
  };

  const sensorLabel = (k) => {
    const map = {
      nitrogen: t(lang, 'nitrogen'),
      phosphorus: t(lang, 'phosphorus'),
      potassium: t(lang, 'potassium'),
      temperature: t(lang, 'temperature'),
      humidity: t(lang, 'humidity'),
      ph: t(lang, 'ph'),
      rainfall: t(lang, 'rainfall'),
      soil_moisture: t(lang, 'soil_moisture'),
      light_intensity: t(lang, 'light_intensity'),
    };
    return map[k] || k;
  };

  const displayedAdvisoryText = localizedView?.localized_text || activeCase?.approved_advisory_localized;
  const displayedAudioUrl = localizedView?.advisory_audio_url || activeCase?.advisory_audio_url;

  const isReviewer = REVIEWER_ROLES.has(user?.role);

  return (
    <div>
      <header className="topbar">
        <div className="brand">
          <div className="brand-badge">🌾</div>
          <div>
            <h1>{t(lang, 'appName')}</h1>
            <p>{t(lang, 'tagline')}</p>
          </div>
        </div>

        <div className="topbar-controls">
          {health?.status === 'healthy' && (
            <span className="badge badge-green" data-testid="health-badge">
              ● {t(lang, 'healthOnline')}
            </span>
          )}

          <button
            type="button"
            className="btn btn-light"
            data-testid="theme-toggle-btn"
            onClick={() => setTheme((prev) => (prev === 'dark' ? 'light' : 'dark'))}
          >
            {theme === 'dark' ? <Sun size={15} /> : <Moon size={15} />}
            {t(lang, theme === 'dark' ? 'themeLight' : 'themeDark')}
          </button>

          <select
            aria-label="Language"
            data-testid="lang-select"
            value={lang}
            onChange={(e) => setLang(e.target.value)}
          >
            {LANGUAGES.map((l) => (
              <option key={l.code} value={l.code}>
                {l.native}
              </option>
            ))}
          </select>

          <button
            type="button"
            className="btn btn-light"
            data-testid="auth-modal-btn"
            onClick={() => {
              setAuthError('');
              setRegForm((prev) => ({
                ...prev,
                district: prev.district === 'Kolar, Karnataka' ? t(lang, 'defaultDistrict') : prev.district,
                preferred_lang: lang,
              }));
              setAuthModalOpen(true);
            }}
          >
            {user ? <UserCheck size={16} /> : <LogIn size={16} />}
            {user ? `${t(lang, `role_${user.role}`)} · ${t(lang, 'accountBtn')}` : t(lang, 'accountBtn')}
          </button>
        </div>
      </header>

      <nav className="nav-tabs">
        <button className={`tab-btn ${tab === 'intake' ? 'active' : ''}`} onClick={() => setTab('intake')}>
          <Camera size={15} /> {t(lang, 'navIntake')}
        </button>
        <button className={`tab-btn ${tab === 'cases' ? 'active' : ''}`} onClick={() => setTab('cases')}>
          <ClipboardList size={15} /> {t(lang, 'navCases')} ({cases.length})
        </button>
        {isReviewer && (
          <button className={`tab-btn ${tab === 'officer' ? 'active' : ''}`} onClick={() => setTab('officer')}>
            <ShieldCheck size={15} /> {t(lang, 'navOfficer')}
          </button>
        )}
        <button className={`tab-btn ${tab === 'refs' ? 'active' : ''}`} onClick={() => setTab('refs')}>
          <BookOpen size={15} /> {t(lang, 'navRefs')}
        </button>
        <button className={`tab-btn ${tab === 'crop' ? 'active' : ''}`} onClick={() => setTab('crop')}>
          <Sprout size={15} /> {t(lang, 'navCrop')}
        </button>
        <button className={`tab-btn ${tab === 'sensors' ? 'active' : ''}`} onClick={() => setTab('sensors')}>
          <Activity size={15} /> {t(lang, 'navSensors')}
        </button>
        <button className={`tab-btn ${tab === 'govt' ? 'active' : ''}`} onClick={() => setTab('govt')}>
          <Landmark size={15} /> {t(lang, 'navGovt')}
        </button>
      </nav>

      <main className="container">
        <div className="card" style={{ borderLeft: '4px solid var(--primary)', display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 10 }}>
          <div>
            <h2 style={{ fontSize: '1.15rem', marginBottom: 4 }}>{t(lang, 'welcomeTitle')}</h2>
            <p style={{ color: 'var(--muted)', fontSize: '0.9rem' }}>
              {t(lang, 'welcomeSub')}{' '}
              {user ? `— ${t(lang, 'signedInAs')}: ${user.name} (${user.district})` : `— ${t(lang, 'signedOutNotice')}`}
            </p>
          </div>
          {user && (
            <button type="button" className="btn btn-outline" data-testid="logout-btn" onClick={handleLogout}>
              <LogOut size={15} /> {t(lang, 'logoutBtn')}
            </button>
          )}
        </div>

        {tab === 'intake' && (
          <form className="grid-2" onSubmit={handleSubmitCase}>
            <div className="card">
              <h3 style={{ marginBottom: 12 }}>{t(lang, 'intakeStep1')}</h3>
              <div className="form-group">
                <label className="field-label">{t(lang, 'photoLabel')}</label>
                <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
                  <label className="btn btn-outline" style={{ cursor: 'pointer', position: 'relative' }}>
                    {t(lang, 'choosePhotoFile')}
                    <input
                      type="file"
                      accept="image/*"
                      data-testid="intake-image-input"
                      onChange={handleImageSelect}
                      style={{ position: 'absolute', opacity: 0, width: 1, height: 1, left: 0, top: 0 }}
                    />
                  </label>
                  <span style={{ fontSize: '0.82rem', color: 'var(--muted)' }}>
                    {intakeImage ? intakeImage.name : t(lang, 'noFileChosen')}
                  </span>
                </div>
              </div>
              {intakeImagePreview && (
                <img
                  src={intakeImagePreview}
                  alt={t(lang, 'photoLabel')}
                  style={{ width: '100%', maxHeight: 200, objectFit: 'cover', borderRadius: 10, marginBottom: 12, border: '1px solid var(--border)' }}
                />
              )}

              <div className="form-group">
                <label className="field-label"><Video size={14} style={{ verticalAlign: 'middle' }} /> {t(lang, 'videoLabel')}</label>
                <div style={{ display: 'flex', alignItems: 'center', gap: 10, flexWrap: 'wrap' }}>
                  <label className="btn btn-outline" style={{ cursor: 'pointer', position: 'relative' }}>
                    {t(lang, 'chooseVideoFile')}
                    <input
                      type="file"
                      accept="video/*"
                      data-testid="intake-video-input"
                      onChange={(e) => setIntakeVideo(e.target.files?.[0] || null)}
                      style={{ position: 'absolute', opacity: 0, width: 1, height: 1, left: 0, top: 0 }}
                    />
                  </label>
                  <span style={{ fontSize: '0.82rem', color: 'var(--muted)' }}>
                    {intakeVideo ? intakeVideo.name : t(lang, 'noFileChosen')}
                  </span>
                </div>
              </div>

              <div className="form-group">
                <label className="field-label">
                  {t(lang, 'voiceLabel')} — {t(lang, 'voiceSub')}
                </label>
                <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, alignItems: 'center' }}>
                  <button
                    type="button"
                    className={`btn ${recording ? 'btn-danger' : 'btn-outline'}`}
                    onClick={toggleRecording}
                  >
                    {recording ? <><Square size={15} /> {t(lang, 'stopRecording')}</> : <><Mic size={15} /> {t(lang, 'recordVoice')}</>}
                  </button>
                  <label className="btn btn-outline" style={{ cursor: 'pointer', position: 'relative' }}>
                    {t(lang, 'chooseAudioFile')}
                    <input
                      type="file"
                      accept="audio/*"
                      data-testid="intake-audio-input"
                      onChange={(e) => setIntakeAudio(e.target.files?.[0] || null)}
                      style={{ position: 'absolute', opacity: 0, width: 1, height: 1, left: 0, top: 0 }}
                    />
                  </label>
                  <span style={{ fontSize: '0.82rem', color: 'var(--muted)' }}>
                    {intakeAudio ? `${intakeAudio.name} (${Math.round(intakeAudio.size / 1024)} KB)` : t(lang, 'noFileChosen')}
                  </span>
                </div>
              </div>
            </div>

            <div className="card">
              <h3 style={{ marginBottom: 12 }}>{t(lang, 'intakeStep2')}</h3>
              <div className="grid-2">
                <div className="form-group">
                  <label className="field-label">{t(lang, 'cropType')}</label>
                  <select
                    data-testid="intake-crop-select"
                    value={intakeForm.crop_type}
                    onChange={(e) => setIntakeForm({ ...intakeForm, crop_type: e.target.value })}
                  >
                    <option value="Auto">{t(lang, 'cropAuto')}</option>
                    <option value="Tomato">{t(lang, 'cropTomato')}</option>
                    <option value="Potato">{t(lang, 'cropPotato')}</option>
                    <option value="Rice">{t(lang, 'cropRice')}</option>
                    <option value="Wheat">{t(lang, 'cropWheat')}</option>
                    <option value="Maize">{t(lang, 'cropMaize')}</option>
                    <option value="Chilli">{t(lang, 'cropChilli')}</option>
                    <option value="Grape">{t(lang, 'cropGrape')}</option>
                    <option value="Other">{t(lang, 'cropOther')}</option>
                  </select>
                </div>
                <div className="form-group">
                  <label className="field-label">{t(lang, 'daysPlanted')}</label>
                  <input
                    type="number"
                    data-testid="intake-age-input"
                    value={intakeForm.crop_age_days}
                    onChange={(e) => setIntakeForm({ ...intakeForm, crop_age_days: e.target.value })}
                  />
                </div>
              </div>
              <div className="form-group">
                <label className="field-label">{t(lang, 'recentWeather')}</label>
                <input
                  data-testid="intake-weather-input"
                  placeholder={t(lang, 'weatherPlaceholder')}
                  value={intakeForm.observed_weather}
                  onChange={(e) => {
                    setWeatherEdited(true);
                    setIntakeForm({ ...intakeForm, observed_weather: e.target.value });
                  }}
                />
              </div>
              <div className="form-group">
                <label className="field-label">{t(lang, 'districtLabel')}</label>
                <input
                  value={intakeForm.district}
                  onChange={(e) => {
                    setDistrictEdited(true);
                    setIntakeForm({ ...intakeForm, district: e.target.value });
                  }}
                />
              </div>
              <div className="form-group">
                <label className="field-label">{t(lang, 'farmerObs')}</label>
                <textarea
                  rows={2}
                  data-testid="intake-notes-input"
                  placeholder={t(lang, 'notesPlaceholder')}
                  value={intakeForm.farmer_notes}
                  onChange={(e) => {
                    setNotesEdited(true);
                    setIntakeForm({ ...intakeForm, farmer_notes: e.target.value });
                  }}
                />
              </div>
              {intakeError && (
                <div className="card alert-red" style={{ padding: 10 }}>
                  {intakeError}
                </div>
              )}
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10, alignItems: 'center' }}>
                <button className="btn btn-primary" type="submit" disabled={submittingCase} data-testid="submit-case-btn">
                  {submittingCase ? t(lang, 'analyzingBtn') : t(lang, 'generateCaseBtn')}
                </button>
                <button
                  className="btn btn-outline"
                  type="button"
                  data-testid="fill-demo-btn"
                  onClick={() => {
                    setWeatherEdited(false);
                    setNotesEdited(false);
                    setIntakeForm((prev) => ({
                      ...prev,
                      crop_type: 'Tomato',
                      observed_weather: t(lang, 'defaultWeather'),
                      farmer_notes: t(lang, 'defaultNotes'),
                    }));
                  }}
                >
                  {t(lang, 'fillDemoBtn')}
                </button>
              </div>
            </div>
          </form>
        )}

        {tab === 'cases' && (
          <div className="grid-2" style={{ gridTemplateColumns: activeCase ? '1fr 2fr' : '1fr' }}>
            <div className="card">
              <h3 style={{ marginBottom: 10 }}>{t(lang, 'navCases')}</h3>
              {cases.length === 0 ? (
                <p style={{ color: 'var(--muted)' }}>{t(lang, 'noCases')}</p>
              ) : (
                cases.map((c) => (
                  <div
                    key={c.id}
                    className="card"
                    style={{
                      cursor: 'pointer',
                      borderColor: activeCase?.id === c.id ? 'var(--primary)' : 'var(--border)',
                      padding: 12,
                    }}
                    onClick={() => openCaseDetail(c.id)}
                  >
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                      <strong>{c.id} · {c.crop_type}</strong>
                      <span className={statusBadgeClass(c.status)}>{translateStatus(lang, c.status)}</span>
                    </div>
                    <div style={{ fontSize: '0.8rem', color: 'var(--muted)', marginTop: 4 }}>
                      {t(lang, 'stageLabel')}: {c.growth_stage || '—'} · {t(lang, 'confidenceLabel')}: {Math.round((c.confidence_score || 0) * 100)}%
                    </div>
                  </div>
                ))
              )}
            </div>

            {activeCase && (
              <div data-testid="case-card-detail">
                <div className="card">
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: 8 }}>
                    <h3>{t(lang, 'caseCardTitle')} {activeCase.id} — {activeCase.crop_type}</h3>
                    <div style={{ display: 'flex', gap: 8, alignItems: 'center' }}>
                      <button type="button" className="btn btn-outline" style={{ padding: '5px 10px', fontSize: '0.78rem' }} onClick={handleListenSummary} data-testid="listen-summary-btn">
                        <Volume2 size={14} /> {t(lang, 'listenSummaryBtn')}
                      </button>
                      <span className={statusBadgeClass(activeCase.status)} data-testid="case-status-badge">
                        {translateStatus(lang, activeCase.status)}
                      </span>
                    </div>
                  </div>

                  {summaryAudioUrl && (
                    <div style={{ marginTop: 8 }}>
                      <audio key={summaryAudioUrl} controls autoPlay src={mediaUrl(summaryAudioUrl)} data-testid="summary-audio-player" style={{ width: '100%' }} />
                    </div>
                  )}

                  {activeCase.escalation_reasons?.length > 0 && (
                    <div className="card alert-red" style={{ marginTop: 12 }} data-testid="escalation-banner">
                      <strong style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                        <AlertTriangle size={16} /> {t(lang, 'escalatedBanner')}
                      </strong>
                      <div style={{ fontSize: '0.85rem', marginTop: 4 }}>
                        {t(lang, 'reasonsLabel')}: {activeCase.escalation_reasons.join('; ')}
                      </div>
                    </div>
                  )}

                  <div className="grid-2" style={{ marginTop: 12 }}>
                    <div>
                      <img
                        src={mediaUrl(activeCase.image_url)}
                        alt={activeCase.crop_type}
                        style={{ width: '100%', maxHeight: 220, objectFit: 'cover', borderRadius: 10 }}
                      />
                      <div style={{ fontSize: '0.8rem', color: 'var(--muted)', marginTop: 6 }}>
                        {t(lang, 'qualityScore')}: <strong>{activeCase.image_quality?.quality_score}</strong> · {t(lang, 'sharpnessLabel')}:{' '}
                        <strong>{activeCase.image_quality?.laplacian_variance}</strong> · {t(lang, 'foliageLabel')}:{' '}
                        <strong>{activeCase.image_quality?.leaf_coverage_pct}%</strong>
                      </div>
                    </div>
                    <div style={{ fontSize: '0.86rem' }}>
                      <p><strong>{t(lang, 'growthStage')}:</strong> {activeCase.growth_stage} ({activeCase.crop_age_days ?? '?'} {t(lang, 'daysUnit')})</p>
                      <p><strong>{t(lang, 'districtLabel')}:</strong> {activeCase.district}</p>
                      <p><strong>{t(lang, 'weatherContext')}:</strong> {(activeCase.weather_context?.weather_events || []).join(', ') || '—'}</p>
                      {activeCase.transcript_native && (
                        <p style={{ marginTop: 6 }}>
                          <strong>{t(lang, 'voiceTranscript')}:</strong> “{activeCase.transcript_native}”
                        </p>
                      )}
                      <p style={{ marginTop: 6 }}><strong>{t(lang, 'visibleSymptoms')}:</strong></p>
                      <ul style={{ paddingLeft: 18 }}>
                        {(activeCase.visible_symptoms?.symptom_descriptions || []).map((s, idx) => (
                          <li key={idx}>{s}</li>
                        ))}
                      </ul>
                      <p className="ppe-text" style={{ marginTop: 6, fontSize: '0.8rem' }}>
                        {activeCase.visible_symptoms?.uncertainty_note}
                      </p>
                    </div>
                  </div>
                </div>

                {activeCase.assistant_questions?.length > 0 && (
                  <div className="card alert-blue" data-testid="assistant-questions-panel">
                    <h4 style={{ display: 'flex', alignItems: 'center', gap: 6, marginBottom: 8 }}>
                      <HelpCircle size={17} /> {t(lang, 'assistantQuestionsTitle')}
                    </h4>
                    <ul style={{ paddingLeft: 18, marginBottom: 10, fontSize: '0.86rem' }}>
                      {activeCase.assistant_questions.map((q, idx) => (
                        <li key={idx}>{q}</li>
                      ))}
                    </ul>
                    <form onSubmit={handleClarifyCase} style={{ display: 'flex', gap: 8 }}>
                      <input
                        style={{ flex: 1 }}
                        data-testid="clarify-input"
                        value={clarifyText}
                        onChange={(e) => setClarifyText(e.target.value)}
                        placeholder={t(lang, 'clarifyPlaceholder')}
                      />
                      <button className="btn btn-primary" type="submit" data-testid="clarify-submit-btn">
                        {t(lang, 'clarifySubmitBtn')}
                      </button>
                    </form>
                  </div>
                )}

                {displayedAdvisoryText && activeCase.status === 'APPROVED' && (
                  <div className="card alert-green" data-testid="approved-advisory-panel">
                    <h4 style={{ display: 'flex', alignItems: 'center', gap: 6, marginBottom: 8 }}>
                      <CheckCircle2 size={18} /> {t(lang, 'approvedAdvisoryTitle')}
                    </h4>
                    <pre style={{ whiteSpace: 'pre-wrap', fontFamily: 'inherit', fontSize: '0.88rem' }}>
                      {displayedAdvisoryText}
                    </pre>
                    {displayedAudioUrl && (
                      <div style={{ marginTop: 10 }}>
                        <strong style={{ fontSize: '0.82rem', display: 'block', marginBottom: 4 }}>
                          {t(lang, 'spokenAudioLabel')}:
                        </strong>
                        <audio key={displayedAudioUrl} controls src={mediaUrl(displayedAudioUrl)} data-testid="advisory-audio-player" style={{ width: '100%' }} />
                      </div>
                    )}
                    {activeCase.officer_notes && (
                      <p style={{ fontSize: '0.8rem', marginTop: 6 }}>
                        <strong>{t(lang, 'officerNoteLabel')}:</strong> {activeCase.officer_notes}
                      </p>
                    )}
                  </div>
                )}

                {activeCase.status === 'REUPLOAD_REQUESTED' && (
                  <div className="card alert-amber">
                    <strong>{t(lang, 'reuploadPromptTitle')}:</strong>
                    <p style={{ fontSize: '0.86rem', marginTop: 4 }}>{activeCase.officer_notes}</p>
                  </div>
                )}

                {activeCase.possible_causes?.length > 0 && (
                  <div className="card" data-testid="possible-causes-panel">
                    <h4 style={{ marginBottom: 10 }}>
                      {t(lang, 'possibleCausesTitle')} ({activeCase.possible_causes.length})
                    </h4>
                    {activeCase.possible_causes.map((c, i) => (
                      <div key={i} className="card" style={{ background: 'var(--bg)' }}>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                          <strong>#{c.likelihood_rank} {c.cause_name} ({c.pathogen_or_factor})</strong>
                          <span className="badge badge-blue">{Math.round(c.confidence * 100)}%</span>
                        </div>
                        <div style={{ fontSize: '0.82rem', marginTop: 6 }}>
                          <strong>{t(lang, 'visualEvidence')}:</strong> {c.supporting_visual_evidence.join('; ')}
                        </div>
                        <div style={{ fontSize: '0.82rem', marginTop: 2 }}>
                          <strong>{t(lang, 'contextEvidence')}:</strong> {c.supporting_context_evidence.join('; ')}
                        </div>
                        {c.citations?.[0] && (
                          <div className="citation-text" style={{ fontSize: '0.8rem', marginTop: 6 }}>
                            <FileText size={13} style={{ verticalAlign: 'middle' }} />{' '}
                            <strong>{t(lang, 'citationLabel')}:</strong> {c.citations[0].source_org} — {c.citations[0].section_or_page}
                          </div>
                        )}
                        <div className="ppe-text" style={{ fontSize: '0.8rem', marginTop: 4 }}>
                          <strong>{t(lang, 'ppeLabel')}:</strong> {c.ppe_instructions}
                        </div>
                        <div className="phi-text" style={{ fontSize: '0.8rem', marginTop: 2 }}>
                          <strong>{t(lang, 'phiLabel')}:</strong> {c.waiting_period_phi}
                        </div>
                      </div>
                    ))}
                  </div>
                )}

                <div className="card">
                  <h4 style={{ marginBottom: 8 }}>{t(lang, 'askTitle')}</h4>
                  <form onSubmit={handleAskCase} style={{ display: 'flex', gap: 8 }}>
                    <input
                      style={{ flex: 1 }}
                      data-testid="case-ask-input"
                      value={askText}
                      onChange={(e) => setAskText(e.target.value)}
                      placeholder={t(lang, 'askPlaceholder')}
                    />
                    <button className="btn btn-primary" type="submit" data-testid="case-ask-btn">
                      <Send size={15} /> {t(lang, 'askBtn')}
                    </button>
                  </form>
                  {askResult && (
                    <div
                      className={`card ${askResult.refused ? 'alert-amber' : 'alert-green'}`}
                      data-testid="case-ask-result"
                      style={{ marginTop: 10, marginBottom: 0 }}
                    >
                      <strong>{askResult.refused ? t(lang, 'guardrailActive') : t(lang, 'groundedAnswer')}</strong>
                      <p style={{ marginTop: 4, fontSize: '0.88rem', whiteSpace: 'pre-wrap' }}>{askResult.answer}</p>
                    </div>
                  )}
                </div>

                {activeCase.status === 'APPROVED' && (
                  <form className="card" onSubmit={handleSubmitFollowup}>
                    <h4 style={{ marginBottom: 8 }}>{t(lang, 'followupTitle')}</h4>
                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: 8, alignItems: 'center' }}>
                      <label className="btn btn-outline" style={{ cursor: 'pointer', position: 'relative' }}>
                        {t(lang, 'choosePhotoFile')}
                        <input
                          type="file"
                          accept="image/*"
                          data-testid="followup-image-input"
                          onChange={(e) => setFollowupFile(e.target.files?.[0] || null)}
                          style={{ position: 'absolute', opacity: 0, width: 1, height: 1, left: 0, top: 0 }}
                        />
                      </label>
                      <span style={{ fontSize: '0.8rem', color: 'var(--muted)' }}>
                        {followupFile ? followupFile.name : t(lang, 'noFileChosen')}
                      </span>
                      <input
                        style={{ flex: 1 }}
                        value={followupNotes}
                        onChange={(e) => {
                          setFollowupEdited(true);
                          setFollowupNotes(e.target.value);
                        }}
                      />
                      <button className="btn btn-outline" type="submit" data-testid="followup-submit-btn">
                        {t(lang, 'submitRecoveryBtn')}
                      </button>
                    </div>
                  </form>
                )}
              </div>
            )}
          </div>
        )}

        {tab === 'officer' && (
          <div className="grid-2" style={{ gridTemplateColumns: officerCase ? '1fr 2fr' : '1fr' }}>
            <div className="card">
              <h3 style={{ marginBottom: 10 }}>{t(lang, 'triageQueueTitle')}</h3>
              {cases.length === 0 ? (
                <p style={{ color: 'var(--muted)' }}>{t(lang, 'noCases')}</p>
              ) : (
                cases.map((c) => (
                  <div
                    key={c.id}
                    className="card"
                    data-testid={`officer-queue-item-${c.id}`}
                    style={{
                      cursor: 'pointer',
                      padding: 12,
                      borderColor: officerCase?.id === c.id ? 'var(--primary)' : 'var(--border)',
                    }}
                    onClick={() => openOfficerCase(c.id)}
                  >
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                      <strong>{c.id} · {c.crop_type}</strong>
                      <span className={statusBadgeClass(c.status)}>{translateStatus(lang, c.status)}</span>
                    </div>
                    <div style={{ fontSize: '0.78rem', color: 'var(--muted)', marginTop: 4 }}>
                      {c.farmer_name} · {c.district} · {t(lang, 'confidenceLabel')}: {Math.round((c.confidence_score || 0) * 100)}%
                    </div>
                  </div>
                ))
              )}
            </div>

            {officerCase && (
              <div data-testid="officer-review-panel">
                <div className="card">
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                    <h3>{t(lang, 'reviewCaseTitle')} {officerCase.id} ({officerCase.crop_type})</h3>
                    <span className={statusBadgeClass(officerCase.status)}>{translateStatus(lang, officerCase.status)}</span>
                  </div>
                  <div className="grid-2" style={{ marginTop: 12 }}>
                    <div>
                      <img
                        src={mediaUrl(officerCase.image_url)}
                        alt={officerCase.crop_type}
                        style={{ width: '100%', maxHeight: 200, objectFit: 'cover', borderRadius: 10 }}
                      />
                      {officerCase.audio_url && (
                        <div style={{ marginTop: 8 }}>
                          <span style={{ fontSize: '0.78rem', fontWeight: 600 }}>{t(lang, 'farmerVoiceNote')}:</span>
                          <audio controls src={mediaUrl(officerCase.audio_url)} style={{ width: '100%', marginTop: 4 }} />
                        </div>
                      )}
                    </div>
                    <div style={{ fontSize: '0.84rem' }}>
                      <p><strong>{t(lang, 'qualityScore')}:</strong> {officerCase.image_quality?.quality_score} ({t(lang, 'sharpnessLabel')}: {officerCase.image_quality?.laplacian_variance})</p>
                      <p><strong>{t(lang, 'escalationsLabel')}:</strong> {(officerCase.escalation_reasons || []).join('; ') || '—'}</p>
                      <p><strong>{t(lang, 'transcriptLabel')}:</strong> {officerCase.transcript_native || '—'}</p>
                      <p><strong>{t(lang, 'citationsLabel')}:</strong></p>
                      <ul style={{ paddingLeft: 18 }}>
                        {officerCase.possible_causes.map((c, idx) => (
                          <li key={idx}>
                            {c.cause_name} ({Math.round(c.confidence * 100)}%) — {c.citations?.[0]?.source_org} ({c.citations?.[0]?.section_or_page})
                          </li>
                        ))}
                      </ul>
                    </div>
                  </div>
                </div>

                <div className="card">
                  <h4 style={{ marginBottom: 8 }}>{t(lang, 'verifyEditTitle')}</h4>
                  <div className="form-group">
                    <label className="field-label">{t(lang, 'approvedEnLabel')}</label>
                    <textarea
                      rows={6}
                      data-testid="officer-advisory-textarea"
                      value={officerDraft}
                      onChange={(e) => setOfficerDraft(e.target.value)}
                    />
                  </div>
                  <div className="grid-2">
                    <div className="form-group">
                      <label className="field-label">{t(lang, 'deliveryLangLabel')}</label>
                      <select
                        data-testid="officer-lang-select"
                        value={officerTargetLang}
                        onChange={(e) => setOfficerTargetLang(e.target.value)}
                      >
                        {LANGUAGES.map((l) => (
                          <option key={l.code} value={l.code}>{l.native}</option>
                        ))}
                      </select>
                    </div>
                    <div className="form-group">
                      <label className="field-label">{t(lang, 'officerNotesLabel')}</label>
                      <input
                        data-testid="officer-notes-input"
                        value={officerNotes}
                        onChange={(e) => setOfficerNotes(e.target.value)}
                        placeholder={t(lang, 'officerNotesPlaceholder')}
                      />
                    </div>
                  </div>
                  <div style={{ display: 'flex', gap: 10, flexWrap: 'wrap' }}>
                    <button
                      className="btn btn-primary"
                      type="button"
                      disabled={officerBusy}
                      data-testid="officer-approve-btn"
                      onClick={handleApproveCase}
                    >
                      <CheckCircle2 size={16} /> {officerBusy ? t(lang, 'generatingAudioBtn') : t(lang, 'approvePublishBtn')}
                    </button>
                    <button
                      className="btn btn-amber"
                      type="button"
                      disabled={officerBusy}
                      data-testid="officer-reupload-btn"
                      onClick={handleRequestReupload}
                    >
                      <AlertTriangle size={16} /> {t(lang, 'requestPhotoBtn')}
                    </button>
                  </div>
                </div>
              </div>
            )}
          </div>
        )}

        {tab === 'refs' && (
          <div>
            <form className="card" onSubmit={handleRefSearch}>
              <h3 style={{ marginBottom: 10 }}>{t(lang, 'navRefs')} — {t(lang, 'refsTitle')}</h3>
              <div style={{ display: 'flex', flexWrap: 'wrap', gap: 10, alignItems: 'center' }}>
                <input
                  style={{ flex: '1 1 280px' }}
                  data-testid="ref-search-input"
                  value={refQuery}
                  onChange={(e) => {
                    setRefQueryEdited(true);
                    setRefQuery(e.target.value);
                  }}
                  placeholder={t(lang, 'refPlaceholder')}
                />
                <select
                  data-testid="ref-crop-select"
                  value={refCrop}
                  onChange={(e) => setRefCrop(e.target.value)}
                >
                  <option value="All">{t(lang, 'allCrops')}</option>
                  <option value="Tomato">{t(lang, 'cropTomato')}</option>
                  <option value="Potato">{t(lang, 'cropPotato')}</option>
                  <option value="Rice">{t(lang, 'cropRice')}</option>
                  <option value="Wheat">{t(lang, 'cropWheat')}</option>
                  <option value="Maize">{t(lang, 'cropMaize')}</option>
                  <option value="Chilli">{t(lang, 'cropChilli')}</option>
                  <option value="Grape">{t(lang, 'cropGrape')}</option>
                </select>
                <button className="btn btn-primary" type="submit" data-testid="ref-search-btn">
                  {t(lang, 'hybridSearchBtn')}
                </button>
              </div>
              {refSearchInfo && (
                <p style={{ marginTop: 8, fontSize: '0.84rem', color: 'var(--primary)', fontWeight: 600 }} data-testid="ref-search-info">
                  {refSearchInfo}
                </p>
              )}
            </form>

            <div className="grid-2" data-testid="ref-list">
              {refs.map((r) => (
                <div className="card" key={r.doc_id} style={{ marginBottom: 0 }}>
                  <div style={{ display: 'flex', justifyContent: 'space-between', gap: 8, marginBottom: 6 }}>
                    <span className="badge badge-green">{r.crop}</span>
                    {r._rrf_score != null && (
                      <span className="badge badge-blue">{t(lang, 'scoreLabel')} {r._rrf_score}</span>
                    )}
                  </div>
                  <h4 style={{ marginBottom: 4 }}>{r.disease_or_issue} ({r.pathogen_or_factor})</h4>
                  <p style={{ fontSize: '0.82rem', color: 'var(--muted)', marginBottom: 8 }}>
                    <strong>{t(lang, 'sourceLabel')}:</strong> {r.source_org} — {r.section_or_page}
                  </p>
                  <p style={{ fontSize: '0.85rem', marginBottom: 8, fontStyle: 'italic', background: 'var(--bg)', padding: 8, borderRadius: 8 }}>
                    “{r.verbatim_quote}”
                  </p>
                  <div style={{ fontSize: '0.82rem' }}>
                    <strong>{t(lang, 'approvedInterventions')}:</strong> {(r.approved_chemicals_and_doses || []).join(' | ')}
                  </div>
                  <div className="ppe-text" style={{ fontSize: '0.82rem', marginTop: 6 }}>
                    <strong>{t(lang, 'ppeLabel')}:</strong> {r.ppe_instructions}
                  </div>
                  <div className="phi-text" style={{ fontSize: '0.82rem', marginTop: 4 }}>
                    <strong>{t(lang, 'phiLabel')}:</strong> {r.waiting_period_phi}
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {tab === 'crop' && (
          <div className="grid-2">
            <form className="card" onSubmit={handleCropSubmit}>
              <h3 style={{ marginBottom: 12 }}>{t(lang, 'cropAdvisorTitle')}</h3>
              <div className="grid-3">
                {Object.keys(cropForm).map((key) => (
                  <div className="form-group" key={key}>
                    <label className="field-label">{sensorLabel(key)}</label>
                    <input
                      type="number"
                      step="0.1"
                      value={cropForm[key]}
                      onChange={(e) => setCropForm({ ...cropForm, [key]: parseFloat(e.target.value) || 0 })}
                    />
                  </div>
                ))}
              </div>
              <button className="btn btn-primary" type="submit" data-testid="predict-crop-btn">
                {t(lang, 'predictCropBtn')}
              </button>
            </form>
            <div className="card">
              <h3>{t(lang, 'recOutputTitle')}</h3>
              {cropResult ? (
                <div style={{ marginTop: 12 }} data-testid="crop-result">
                  <div className="kpi-val">{cropResult.crop}</div>
                  <p style={{ color: 'var(--muted)' }}>
                    {t(lang, 'confidenceLabel')}: {(cropResult.confidence * 100).toFixed(1)}%
                  </p>
                </div>
              ) : (
                <p style={{ color: 'var(--muted)', marginTop: 12 }}>{t(lang, 'recPlaceholder')}</p>
              )}
            </div>
          </div>
        )}

        {tab === 'sensors' && (
          <div className="card">
            <h3 style={{ marginBottom: 12 }}>{t(lang, 'sensorsTitle')}</h3>
            {sensorData?.current_data ? (
              <div className="grid-3" data-testid="sensor-grid">
                {Object.entries(sensorData.current_data)
                  .filter(([k]) => typeof sensorData.current_data[k] === 'number')
                  .map(([k, v]) => (
                    <div className="card" key={k} style={{ marginBottom: 0 }}>
                      <div className="kpi-lbl">{sensorLabel(k)}</div>
                      <div className="kpi-val">{v}</div>
                    </div>
                  ))}
              </div>
            ) : (
              <p>{t(lang, 'loadingSensors')}</p>
            )}
          </div>
        )}

        {tab === 'govt' && (
          <div className="card">
            <h3 style={{ marginBottom: 12 }}>{t(lang, 'govtTitle')}</h3>
            {govtDash?.dashboard && (
              <div className="grid-3" style={{ marginBottom: 16 }}>
                <div className="card" style={{ marginBottom: 0 }}>
                  <div className="kpi-lbl">{t(lang, 'mandiPricesKpi')} ({govtDash.dashboard.state})</div>
                  <div className="kpi-val">{govtDash.dashboard.mandi_prices_available}</div>
                </div>
                <div className="card" style={{ marginBottom: 0 }}>
                  <div className="kpi-lbl">{t(lang, 'activeAdvisoriesKpi')}</div>
                  <div className="kpi-val">{govtDash.dashboard.active_advisories}</div>
                </div>
                <div className="card" style={{ marginBottom: 0 }}>
                  <div className="kpi-lbl">{t(lang, 'eligibleSchemesKpi')}</div>
                  <div className="kpi-val">{govtDash.dashboard.total_schemes}</div>
                </div>
              </div>
            )}
            <div className="grid-2">
              {mandiPrices.map((m, i) => (
                <div className="card" key={i} style={{ marginBottom: 0 }}>
                  <strong>{m.commodity}</strong> — {m.mandi}, {m.state}
                  <div style={{ color: 'var(--primary)', fontWeight: 700, marginTop: 4 }}>
                    ₹{m.modal_price} / {t(lang, 'quintalUnit')}
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}
      </main>

      {authModalOpen && (
        <div className="modal-backdrop" data-testid="auth-modal">
          <div className="modal-card">
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: 14 }}>
              <h3 style={{ fontSize: '1.1rem' }}>{t(lang, 'authModalTitle')}</h3>
              <button
                type="button"
                className="btn btn-outline"
                style={{ padding: '5px 10px' }}
                data-testid="auth-close-btn"
                onClick={() => setAuthModalOpen(false)}
              >
                <X size={16} /> {t(lang, 'closeBtn')}
              </button>
            </div>

            <div style={{ display: 'flex', gap: 8, marginBottom: 14 }}>
              <button
                type="button"
                className={`tab-btn ${authTab === 'login' ? 'active' : ''}`}
                data-testid="auth-tab-login"
                onClick={() => { setAuthTab('login'); setAuthError(''); }}
              >
                <LogIn size={14} /> {t(lang, 'signInTab')}
              </button>
              <button
                type="button"
                className={`tab-btn ${authTab === 'register' ? 'active' : ''}`}
                data-testid="auth-tab-register"
                onClick={() => { setAuthTab('register'); setAuthError(''); }}
              >
                <UserPlus size={14} /> {t(lang, 'registerTab')}
              </button>
            </div>

            {authError && (
              <div className="card alert-red" style={{ padding: 10, marginBottom: 12 }} data-testid="auth-error">
                {authError}
              </div>
            )}

            {authTab === 'login' ? (
              <form onSubmit={handleLoginSubmit}>
                <div className="grid-2">
                  <div className="form-group">
                    <label className="field-label">{t(lang, 'usernameLabel')}</label>
                    <input
                      required
                      data-testid="login-username-input"
                      value={loginForm.username}
                      onChange={(e) => setLoginForm({ ...loginForm, username: e.target.value })}
                    />
                  </div>
                  <div className="form-group">
                    <label className="field-label">{t(lang, 'passwordLabel')}</label>
                    <input
                      required
                      type="password"
                      data-testid="login-password-input"
                      value={loginForm.password}
                      onChange={(e) => setLoginForm({ ...loginForm, password: e.target.value })}
                    />
                  </div>
                </div>
                <button className="btn btn-primary" type="submit" disabled={authBusy} data-testid="login-submit-btn">
                  <LogIn size={15} /> {t(lang, 'loginSubmitBtn')}
                </button>
              </form>
            ) : (
              <form onSubmit={handleRegisterSubmit}>
                <div className="grid-2">
                  <div className="form-group">
                    <label className="field-label">{t(lang, 'fullNameLabel')}</label>
                    <input
                      required
                      data-testid="reg-name-input"
                      value={regForm.name}
                      onChange={(e) => setRegForm({ ...regForm, name: e.target.value })}
                    />
                  </div>
                  <div className="form-group">
                    <label className="field-label">{t(lang, 'selectRoleLabel')}</label>
                    <select
                      data-testid="reg-role-select"
                      value={regForm.role}
                      onChange={(e) => setRegForm({ ...regForm, role: e.target.value })}
                    >
                      {['farmer', 'field_coordinator', 'officer', 'agronomist', 'scientist', 'admin'].map((r) => (
                        <option key={r} value={r}>{t(lang, `role_${r}`)}</option>
                      ))}
                    </select>
                  </div>
                  <div className="form-group">
                    <label className="field-label">{t(lang, 'usernameLabel')}</label>
                    <input
                      required
                      data-testid="reg-username-input"
                      value={regForm.username}
                      onChange={(e) => setRegForm({ ...regForm, username: e.target.value })}
                    />
                  </div>
                  <div className="form-group">
                    <label className="field-label">{t(lang, 'passwordLabel')}</label>
                    <input
                      required
                      type="password"
                      minLength={4}
                      data-testid="reg-password-input"
                      value={regForm.password}
                      onChange={(e) => setRegForm({ ...regForm, password: e.target.value })}
                    />
                  </div>
                  <div className="form-group">
                    <label className="field-label">{t(lang, 'districtLabel')}</label>
                    <input
                      data-testid="reg-district-input"
                      value={regForm.district}
                      onChange={(e) => setRegForm({ ...regForm, district: e.target.value })}
                    />
                  </div>
                  <div className="form-group">
                    <label className="field-label">{t(lang, 'preferredLangLabel')}</label>
                    <select
                      data-testid="reg-lang-select"
                      value={regForm.preferred_lang}
                      onChange={(e) => setRegForm({ ...regForm, preferred_lang: e.target.value })}
                    >
                      {LANGUAGES.map((l) => (
                        <option key={l.code} value={l.code}>{l.native}</option>
                      ))}
                    </select>
                  </div>
                </div>
                <button className="btn btn-primary" type="submit" disabled={authBusy} data-testid="reg-submit-btn">
                  <UserPlus size={15} /> {t(lang, 'registerSubmitBtn')}
                </button>
              </form>
            )}

            <hr style={{ border: 'none', borderTop: '1px solid var(--border)', margin: '18px 0' }} />
            <h4 style={{ fontSize: '0.92rem', marginBottom: 10 }}>{t(lang, 'quickDemoTitle')}</h4>
            <div className="role-chip-grid" data-testid="demo-roles-grid">
              {authRoles.map((r) => (
                <button
                  key={r.id}
                  type="button"
                  className={`role-chip ${user?.role === r.id ? 'active' : ''}`}
                  data-testid={`quick-role-${r.id}`}
                  onClick={() => loginAsRole(r.demo_username, r.demo_password, lang)}
                >
                  <div style={{ fontWeight: 700, fontSize: '0.86rem' }}>{r.label}</div>
                  <div style={{ fontSize: '0.75rem', color: 'var(--muted)', marginTop: 2 }}>
                    {r.demo_name}
                  </div>
                  <div style={{ marginTop: 4 }}>
                    <span className={`badge ${r.can_review ? 'badge-blue' : 'badge-green'}`}>
                      {r.can_review ? t(lang, 'roleReviewerTag') : t(lang, 'roleFieldTag')}
                    </span>
                  </div>
                </button>
              ))}
            </div>
          </div>
        </div>
      )}
    </div>
  );
}
