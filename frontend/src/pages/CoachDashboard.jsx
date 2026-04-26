import React, { useState, useRef, useEffect } from 'react';
import {
  Target, Shield, Clock, Activity, BrainCircuit,
  TrendingUp, TrendingDown, Minus, AlertTriangle,
  CheckCircle, RotateCcw, ChevronDown, ChevronUp, Users, Zap, Search
} from 'lucide-react';
import {
  LineChart, Line, XAxis, YAxis, CartesianGrid,
  Tooltip, ResponsiveContainer, ReferenceLine,
  RadarChart, Radar, PolarGrid, PolarAngleAxis, PolarRadiusAxis,
} from 'recharts';
import { useAuth } from '../hooks/useAuth';

const API = import.meta.env.VITE_API_URL || 'http://localhost:8000';

/** Returns team_name from Supabase session or localStorage fallback */
function useTeamName() {
  const { teamName: supabaseTeamName } = useAuth();
  const localUser = (() => {
    try { return JSON.parse(localStorage.getItem('pkl_user') || 'null'); } catch { return null; }
  })();
  return supabaseTeamName ?? localUser?.team_name ?? '';
}

// ─── Default state factories ──────────────────────────────────────────────────
const defaultMacroScores = () => ({ ownRaid: '', ownDef: '', oppRaid: '', oppDef: '' });
const defaultPlayerStats = () => [
  { id: 1, name: 'P. Narwal (C)', role: 'Raider',      pts: '', err: '' },
  { id: 2, name: 'S. Singh',      role: 'Defender',    pts: '', err: '' },
  { id: 3, name: 'N. Kumar',      role: 'Defender',    pts: '', err: '' },
  { id: 4, name: 'M. Chhillar',   role: 'All-Rounder', pts: '', err: '' },
  { id: 5, name: 'A. Singh',      role: 'Raider',      pts: '', err: '' },
  { id: 6, name: 'S. Nada',       role: 'Defender',    pts: '', err: '' },
  { id: 7, name: 'P. Kumar',      role: 'Raider',      pts: '', err: '' },
];

// ─── Urgency colour helpers ───────────────────────────────────────────────────
const URGENCY_BORDER = {
  low:      'border-emerald-500/30 bg-emerald-500/5',
  medium:   'border-yellow-500/30 bg-yellow-500/5',
  high:     'border-orange-500/30 bg-orange-500/5',
  critical: 'border-error/40 bg-error/5',
};
const URGENCY_TEXT = {
  low:      'text-emerald-400',
  medium:   'text-yellow-400',
  high:     'text-orange-400',
  critical: 'text-error',
};
const URGENCY_LABEL = {
  low:      'Stable',
  medium:   'Monitor',
  high:     'Act Now',
  critical: 'Critical',
};

// ─── Tactical Analysis Module ─────────────────────────────────────────────────
function TacticalAnalysisModule() {
  const [open, setOpen]           = useState(true);
  const [mode, setMode]           = useState('macro');
  const [scores, setScores]       = useState(defaultMacroScores());
  const [playerStats, setPlayerStats] = useState(defaultPlayerStats());
  const [minute, setMinute]       = useState(20);
  const [result, setResult]       = useState(null);  // { advice, secondary, win_prob, model, urgency }
  const [loading, setLoading]     = useState(false);
  const [apiError, setApiError]   = useState(null);

  // switching mode clears result and resets all inputs
  const switchMode = (newMode) => {
    if (newMode === mode) return;
    setMode(newMode);
    setResult(null);
    setApiError(null);
    setScores(defaultMacroScores());
    setPlayerStats(defaultPlayerStats());
  };

  const handleScoreChange = (field, value) => {
    setScores(prev => ({ ...prev, [field]: value }));
    setResult(null);
    setApiError(null);
  };

  const handlePlayerChange = (id, field, value) => {
    setPlayerStats(prev => prev.map(p => p.id === id ? { ...p, [field]: value } : p));
    setResult(null);
    setApiError(null);
  };

  // LSTM-powered advice via backend
  const handleSubmit = async (e) => {
    e.preventDefault();
    setLoading(true);
    setApiError(null);
    setResult(null);

    try {
      const body = { mode, minute };

      if (mode === 'macro') {
        body.own_raid = parseInt(scores.ownRaid) || 0;
        body.own_def  = parseInt(scores.ownDef)  || 0;
        body.opp_raid = parseInt(scores.oppRaid) || 0;
        body.opp_def  = parseInt(scores.oppDef)  || 0;
      } else {
        body.players = playerStats.map(p => ({
          name: p.name,
          role: p.role,
          pts:  parseInt(p.pts) || 0,
          err:  parseInt(p.err) || 0,
        }));
      }

      const res = await fetch(`${API}/api/predict/tactical-advice`, {
        method:  'POST',
        headers: { 'Content-Type': 'application/json' },
        body:    JSON.stringify(body),
      });

      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      setResult(data);
    } catch (err) {
      setApiError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const totalOwn = (parseInt(scores.ownRaid) || 0) + (parseInt(scores.ownDef) || 0);
  const totalOpp = (parseInt(scores.oppRaid) || 0) + (parseInt(scores.oppDef) || 0);

  return (
    <section className="silk-card rounded-2xl border border-white/5 overflow-hidden">
      {/* Section header / toggle */}
      <button
        onClick={() => setOpen(o => !o)}
        className="w-full flex items-center justify-between px-8 py-5 hover:bg-white/[0.02] transition-colors"
      >
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 rounded-lg bg-primary/15 border border-primary/30 flex items-center justify-center">
            <Target className="w-4 h-4 text-primary" />
          </div>
          <div className="text-left">
            <p className="font-headline font-black text-white uppercase tracking-tight text-base">
              Tactical Analysis
            </p>
            <p className="text-[10px] text-neutral-500 font-bold uppercase tracking-widest">
              LSTM · AI-Powered · Macro &amp; Micro
            </p>
          </div>
          <span className="ml-3 text-[9px] bg-primary/10 border border-primary/20 text-primary font-black uppercase tracking-widest px-2 py-0.5 rounded-full">
            AI
          </span>
        </div>
        <div className="flex items-center gap-3">
          {result && (
            <span className={`text-[10px] font-black font-headline uppercase tracking-widest ${URGENCY_TEXT[result.urgency] || 'text-emerald-400'}`}>
              {URGENCY_LABEL[result.urgency] || 'Advice Ready'}
            </span>
          )}
          {open
            ? <ChevronUp className="w-4 h-4 text-neutral-500" />
            : <ChevronDown className="w-4 h-4 text-neutral-500" />}
        </div>
      </button>

      {open && (
        <div className="border-t border-white/5 p-8 animate-fade-up">
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-8">

            {/* ── Left: Score summary widget ── */}
            <div className="lg:col-span-4 xl:col-span-3 silk-inset rounded-2xl p-6 flex flex-col justify-between border border-white/5">
              <div>
                <p className="text-[10px] font-black uppercase tracking-widest text-neutral-500 mb-4">
                  Live Score
                </p>
                <div className="flex items-center justify-between gap-4">
                  <div className="text-center flex-1">
                    <p className="font-headline text-5xl font-black text-white leading-none">{totalOwn}</p>
                    <p className="text-[9px] font-black uppercase tracking-widest text-primary mt-1">Own</p>
                  </div>
                  <div className="text-neutral-700 font-headline font-black text-2xl">vs</div>
                  <div className="text-center flex-1">
                    <p className="font-headline text-5xl font-black text-neutral-500 leading-none">{totalOpp}</p>
                    <p className="text-[9px] font-black uppercase tracking-widest text-neutral-500 mt-1">Opp</p>
                  </div>
                </div>
                {(totalOwn > 0 || totalOpp > 0) && (
                  <div className="mt-4 space-y-2">
                    <div className="flex justify-between text-[9px] font-black uppercase tracking-widest">
                      <span className="text-neutral-500">Raid Efficiency</span>
                      <span className="text-primary">
                        {totalOwn > 0
                          ? Math.round(((parseInt(scores.ownRaid) || 0) / totalOwn) * 100)
                          : 0}%
                      </span>
                    </div>
                    <div className="w-full h-1.5 silk-inset rounded-full overflow-hidden">
                      <div
                        className="bg-primary h-full rounded-full transition-all duration-700"
                        style={{
                          width: `${totalOwn > 0
                            ? Math.round(((parseInt(scores.ownRaid) || 0) / totalOwn) * 100)
                            : 0}%`
                        }}
                      />
                    </div>
                    <div className="flex justify-between text-[9px] font-black uppercase tracking-widest">
                      <span className="text-neutral-500">Score Diff</span>
                      <span className={totalOwn - totalOpp >= 0 ? 'text-emerald-400' : 'text-error'}>
                        {totalOwn - totalOpp >= 0 ? '+' : ''}{totalOwn - totalOpp}
                      </span>
                    </div>
                  </div>
                )}
              </div>

              {/* Mode indicator badge */}
              <div className="mt-6 flex items-center gap-2">
                <span className={`w-2 h-2 rounded-full ${mode === 'macro' ? 'bg-primary' : 'bg-emerald-400'} animate-pulse`} />
                <span className="text-[9px] font-black uppercase tracking-widest text-neutral-500">
                  {mode === 'macro' ? 'Macro Mode Active' : 'Micro Mode Active'}
                </span>
              </div>
            </div>

            {/* ── Right: Input form ── */}
            <div className="lg:col-span-8 xl:col-span-9 silk-inset rounded-2xl p-6 border border-white/5 flex flex-col">

              {/* Mode tab toggle */}
              <div className="flex gap-2 mb-6 bg-surface/50 p-1 rounded-xl border border-white/5">
                <button
                  type="button"
                  onClick={() => switchMode('macro')}
                  className={`flex-1 py-2.5 text-[10px] font-black uppercase tracking-widest rounded-lg transition-all flex items-center justify-center gap-2 ${
                    mode === 'macro'
                      ? 'bg-primary text-[#0e0e0e] shadow-[0_0_12px_rgba(99,102,241,0.4)]'
                      : 'bg-transparent text-neutral-500 hover:text-white'
                  }`}
                >
                  <Shield className="w-3 h-3" /> Macro — Squad Level
                </button>
                <button
                  type="button"
                  onClick={() => switchMode('micro')}
                  className={`flex-1 py-2.5 text-[10px] font-black uppercase tracking-widest rounded-lg transition-all flex items-center justify-center gap-2 ${
                    mode === 'micro'
                      ? 'bg-primary text-[#0e0e0e] shadow-[0_0_12px_rgba(99,102,241,0.4)]'
                      : 'bg-transparent text-neutral-500 hover:text-white'
                  }`}
                >
                  <Users className="w-3 h-3" /> Micro — Per Player
                </button>
              </div>

              <form onSubmit={handleSubmit} className="flex flex-col flex-1">
                {mode === 'macro' ? (
                  /* ── Macro inputs ── */
                  <div className="space-y-4 mb-6">
                    {/* Match minute */}
                    <div>
                      <label className="block text-[10px] font-black uppercase tracking-widest text-neutral-400 mb-1.5">
                        Match Minute (1–40)
                      </label>
                      <input
                        type="number" min="1" max="40"
                        value={minute}
                        onChange={e => setMinute(Math.min(40, Math.max(1, parseInt(e.target.value) || 1)))}
                        className="w-full bg-surface-container border border-white/10 rounded-xl px-4 py-3 text-white font-headline text-lg text-center focus:outline-none focus:border-primary transition-all appearance-none"
                      />
                    </div>
                    <div className="grid grid-cols-2 gap-6">
                    <div className="space-y-4">
                      <p className="text-[9px] font-black uppercase tracking-widest text-primary border-b border-primary/20 pb-2">
                        Our Squad
                      </p>
                      <div>
                        <label className="block text-[10px] font-black uppercase tracking-widest text-neutral-400 mb-1.5">
                          Raid Points
                        </label>
                        <input
                          type="number" min="0"
                          value={scores.ownRaid}
                          onChange={e => handleScoreChange('ownRaid', e.target.value)}
                          placeholder="0"
                          className="w-full bg-surface-container border border-white/10 rounded-xl px-4 py-3 text-white font-headline text-lg text-center focus:outline-none focus:border-primary transition-all appearance-none placeholder:text-neutral-700"
                        />
                      </div>
                      <div>
                        <label className="block text-[10px] font-black uppercase tracking-widest text-neutral-400 mb-1.5">
                          Defence Points
                        </label>
                        <input
                          type="number" min="0"
                          value={scores.ownDef}
                          onChange={e => handleScoreChange('ownDef', e.target.value)}
                          placeholder="0"
                          className="w-full bg-surface-container border border-white/10 rounded-xl px-4 py-3 text-white font-headline text-lg text-center focus:outline-none focus:border-primary transition-all appearance-none placeholder:text-neutral-700"
                        />
                      </div>
                    </div>
                    <div className="space-y-4">
                      <p className="text-[9px] font-black uppercase tracking-widest text-neutral-500 border-b border-white/10 pb-2">
                        Opponent
                      </p>
                      <div>
                        <label className="block text-[10px] font-black uppercase tracking-widest text-neutral-400 mb-1.5">
                          Raid Points
                        </label>
                        <input
                          type="number" min="0"
                          value={scores.oppRaid}
                          onChange={e => handleScoreChange('oppRaid', e.target.value)}
                          placeholder="0"
                          className="w-full bg-surface border border-white/5 rounded-xl px-4 py-3 text-neutral-300 font-headline text-lg text-center focus:outline-none focus:border-primary transition-all appearance-none placeholder:text-neutral-700"
                        />
                      </div>
                      <div>
                        <label className="block text-[10px] font-black uppercase tracking-widest text-neutral-400 mb-1.5">
                          Defence Points
                        </label>
                        <input
                          type="number" min="0"
                          value={scores.oppDef}
                          onChange={e => handleScoreChange('oppDef', e.target.value)}
                          placeholder="0"
                          className="w-full bg-surface border border-white/5 rounded-xl px-4 py-3 text-neutral-300 font-headline text-lg text-center focus:outline-none focus:border-primary transition-all appearance-none placeholder:text-neutral-700"
                        />
                      </div>
                    </div>
                    </div>
                  </div>
                ) : (
                  /* ── Micro inputs ── */
                  <div className="flex-1 mb-6">
                    <div className="flex justify-end gap-8 px-3 mb-2">
                      <span className="text-[9px] font-black uppercase tracking-widest text-primary">Points</span>
                      <span className="text-[9px] font-black uppercase tracking-widest text-error">Errors</span>
                    </div>
                    <div className="space-y-2 max-h-64 overflow-y-auto pr-1 custom-scrollbar">
                      {playerStats.map(p => (
                        <div
                          key={p.id}
                          className="flex items-center justify-between bg-surface border border-white/5 px-4 py-2.5 rounded-xl hover:border-white/15 transition-colors"
                        >
                          <div className="flex-1 min-w-0">
                            <p className="text-xs font-black text-white uppercase truncate font-headline">{p.name}</p>
                            <p className="text-[8px] font-bold text-neutral-500 uppercase tracking-widest">{p.role}</p>
                          </div>
                          <div className="flex gap-2 ml-4">
                            <input
                              type="number" min="0"
                              placeholder="0"
                              value={p.pts}
                              onChange={e => handlePlayerChange(p.id, 'pts', e.target.value)}
                              className="w-12 bg-surface-container-high text-center text-sm font-headline font-black text-primary border border-white/5 rounded-lg py-1.5 focus:border-primary focus:outline-none transition-all placeholder:text-primary/30"
                            />
                            <input
                              type="number" min="0"
                              placeholder="0"
                              value={p.err}
                              onChange={e => handlePlayerChange(p.id, 'err', e.target.value)}
                              className="w-12 bg-error/5 text-center text-sm font-headline font-black text-error border border-error/10 rounded-lg py-1.5 focus:border-error focus:outline-none transition-all placeholder:text-error/30"
                            />
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                )}

                {/* Result panel or submit button */}
                {apiError && (
                  <div className="flex items-center gap-2 bg-error/10 border border-error/30 rounded-xl px-4 py-3 mb-3">
                    <AlertTriangle className="w-4 h-4 text-error flex-shrink-0" />
                    <p className="text-error text-xs font-body">API error: {apiError}</p>
                  </div>
                )}
                {result ? (
                  <div className={`border rounded-xl p-4 space-y-3 animate-fade-up ${URGENCY_BORDER[result.urgency] || 'border-primary/20 bg-primary/5'}`}>
                    {/* Win probability + model badge */}
                    {result.win_prob !== null && (
                      <div className="flex items-center justify-between mb-1">
                        <span className="text-[9px] font-black uppercase tracking-widest text-neutral-500">
                          LSTM Win Probability
                        </span>
                        <div className="flex items-center gap-2">
                          <span className={`text-lg font-black font-headline ${URGENCY_TEXT[result.urgency] || 'text-primary'}`}>
                            {result.win_prob}%
                          </span>
                          <span className="text-[8px] bg-primary/10 border border-primary/20 text-primary font-black uppercase tracking-widest px-1.5 py-0.5 rounded-full">
                            {result.model === 'lstm' ? 'LSTM' : 'Fallback'}
                          </span>
                        </div>
                      </div>
                    )}
                    {/* Urgency badge */}
                    <div className="flex items-center gap-2">
                      <span className={`text-[9px] font-black uppercase tracking-widest ${URGENCY_TEXT[result.urgency]}`}>
                        {URGENCY_LABEL[result.urgency]}
                      </span>
                      <span className="text-[9px] font-black uppercase tracking-widest text-neutral-500">
                        Tactical Recommendation
                      </span>
                    </div>
                    {/* Primary advice */}
                    <p className="font-body text-sm leading-relaxed text-white border-l-2 border-current pl-3 py-1">
                      {result.advice}
                    </p>
                    {/* Secondary observation */}
                    {result.secondary && (
                      <p className="font-body text-xs leading-relaxed text-neutral-400 pl-3 border-l border-white/10">
                        {result.secondary}
                      </p>
                    )}
                    <button
                      type="button"
                      onClick={() => setResult(null)}
                      className="text-[9px] font-black uppercase tracking-widest text-neutral-500 hover:text-white transition-colors flex items-center gap-1 pt-1"
                    >
                      <RotateCcw className="w-3 h-3" /> Clear
                    </button>
                  </div>
                ) : (
                  <button
                    type="submit"
                    className="w-full py-4 bg-gradient-to-br from-primary to-indigo-600 text-[#0e0e0e] font-black font-headline text-xs uppercase tracking-widest rounded-xl flex items-center justify-center gap-3 shadow-[0_8px_20px_rgba(99,102,241,0.3)] hover:shadow-[0_12px_30px_rgba(99,102,241,0.5)] hover:scale-[1.02] transition-all duration-300 border-t border-white/20"
                  >
                    {loading
                      ? <Activity className="w-4 h-4 animate-spin" />
                      : <BrainCircuit className="w-4 h-4" />}
                    {loading ? 'Analysing with LSTM...' : 'Run AI Tactical Analysis'}
                  </button>
                )}
              </form>
            </div>
          </div>
        </div>
      )}
    </section>
  );
}

// ─── Live Match Module (existing logic, preserved) ────────────────────────────
function LiveMatchModule() {
  const matchSequenceRef = useRef([]);
  const [liveMinute, setLiveMinute]       = useState(1);
  const [liveOwnScore, setLiveOwnScore]   = useState('');
  const [liveOppScore, setLiveOppScore]   = useState('');
  const [liveRaidRate, setLiveRaidRate]   = useState('');
  const [probHistory, setProbHistory]     = useState([]);
  const [snapshotLog, setSnapshotLog]     = useState([]);
  const [timeoutAdvice, setTimeoutAdvice] = useState(null);
  const [momentum, setMomentum]           = useState(null);
  const [lstmProb, setLstmProb]           = useState(null);
  const [lstmModel, setLstmModel]         = useState('');
  const [open, setOpen]                   = useState(false);
  const [lstmError, setLstmError]         = useState(false);

  const handleRecordSnapshot = async () => {
    const own  = parseInt(liveOwnScore) || 0;
    const opp  = parseInt(liveOppScore) || 0;
    const raid = parseFloat(liveRaidRate) || 50;
    const diff = own - opp;
    const minsLeft = Math.max(1, 40 - liveMinute);

    const snapshot = { score_diff: diff, minutes_remaining: minsLeft, raid_success_rate: raid };
    const newSeq = [...matchSequenceRef.current, snapshot].slice(-40);
    matchSequenceRef.current = newSeq;

    let prob = null;
    let modelUsed = '';
    setLstmError(false);
    try {
      const res = await fetch(`${API}/api/predict/win-probability`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ sequence: newSeq }),
      });
      if (res.ok) {
        const d = await res.json();
        prob = Math.round(d.home_win_prob * 100);
        modelUsed = d.model;
        setLstmProb(prob);
        setLstmModel(modelUsed);
      } else {
        setLstmError(true);
      }
    } catch { setLstmError(true); }

    try {
      const res2 = await fetch(`${API}/api/predict/timeout`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ score_diff: diff, minutes_remaining: minsLeft, raid_success_rate: raid }),
      });
      if (res2.ok) setTimeoutAdvice(await res2.json());
    } catch { /* non-critical */ }

    const newEntry = { minute: liveMinute, prob, scoreDiff: diff, own, opp, raid };
    setProbHistory(prev => {
      const updated = [...prev, newEntry];
      if (updated.length >= 2) {
        const last = updated[updated.length - 1].prob;
        const prev2 = updated[updated.length - 2].prob;
        if (last !== null && prev2 !== null) {
          if (last > prev2 + 2) setMomentum('up');
          else if (last < prev2 - 2) setMomentum('down');
          else setMomentum('neutral');
        }
      }
      return updated;
    });
    setSnapshotLog(prev => [...prev, { minute: liveMinute, own, opp, diff, raid, prob, model: modelUsed }]);
    setLiveMinute(m => Math.min(m + 1, 40));
    setLiveOwnScore('');
    setLiveOppScore('');
    setLiveRaidRate('');
  };

  const handleReset = () => {
    matchSequenceRef.current = [];
    setLiveMinute(1);
    setProbHistory([]);
    setSnapshotLog([]);
    setTimeoutAdvice(null);
    setMomentum(null);
    setLstmProb(null);
    setLstmModel('');
    setLiveOwnScore('');
    setLiveOppScore('');
    setLiveRaidRate('');
    setLstmError(false);
  };

  return (
    <section className="silk-card rounded-2xl border border-white/5 overflow-hidden">
      <button
        onClick={() => setOpen(o => !o)}
        className="w-full flex items-center justify-between px-8 py-5 hover:bg-white/[0.02] transition-colors"
      >
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 rounded-lg bg-primary/15 border border-primary/30 flex items-center justify-center">
            <BrainCircuit className="w-4 h-4 text-primary" />
          </div>
          <div className="text-left">
            <p className="font-headline font-black text-white uppercase tracking-tight text-base">Live Match Analysis</p>
            <p className="text-[10px] text-neutral-500 font-bold uppercase tracking-widest">LSTM · Manual Snapshot Entry · Minute-by-Minute</p>
          </div>
          <span className="ml-3 text-[9px] bg-primary/10 border border-primary/20 text-primary font-black uppercase tracking-widest px-2 py-0.5 rounded-full">AI</span>
        </div>
        <div className="flex items-center gap-3">
          {lstmProb !== null && (
            <span className="text-sm font-black font-headline text-primary">{lstmProb}% Win</span>
          )}
          {open ? <ChevronUp className="w-4 h-4 text-neutral-500" /> : <ChevronDown className="w-4 h-4 text-neutral-500" />}
        </div>
      </button>

      {open && (
        <div className="border-t border-white/5 p-8 space-y-8 animate-fade-up">
          {/* Snapshot entry */}
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-6 items-end">
            <div className="lg:col-span-8">
              <p className="text-[10px] font-black font-headline uppercase tracking-widest text-neutral-500 mb-4">
                Enter Current Match State
              </p>
              <div className="grid grid-cols-2 md:grid-cols-5 gap-4">
                <div>
                  <label className="block text-[10px] font-black font-headline uppercase tracking-widest mb-2 text-neutral-500">
                    Minute
                  </label>
                  <input
                    type="number" min="1" max="40"
                    value={liveMinute}
                    onChange={e => setLiveMinute(Math.min(40, Math.max(1, parseInt(e.target.value) || 1)))}
                    className="w-full bg-surface-container border border-white/10 rounded-xl px-4 py-3 text-white font-headline text-lg text-center focus:outline-none focus:border-primary transition-all appearance-none"
                  />
                </div>
                {[
                  { label: 'Our Score', value: liveOwnScore, setter: setLiveOwnScore, accent: 'primary' },
                  { label: 'Opp Score', value: liveOppScore, setter: setLiveOppScore, accent: 'neutral' },
                  { label: 'Raid Success %', value: liveRaidRate, setter: setLiveRaidRate, accent: 'neutral' },
                ].map(({ label, value, setter, accent }) => (
                  <div key={label}>
                    <label className={`block text-[10px] font-black font-headline uppercase tracking-widest mb-2 ${accent === 'primary' ? 'text-primary' : 'text-neutral-500'}`}>
                      {label}
                    </label>
                    <input
                      type="number" min="0"
                      value={value}
                      onChange={e => setter(e.target.value)}
                      placeholder="—"
                      className="w-full bg-surface-container border border-white/10 rounded-xl px-4 py-3 text-white font-headline text-lg text-center focus:outline-none focus:border-primary transition-all appearance-none"
                    />
                  </div>
                ))}
                <div className="flex flex-col gap-2">
                  <label className="block text-[10px] font-black font-headline uppercase tracking-widest text-neutral-600 mb-2">Actions</label>
                  <button
                    onClick={handleRecordSnapshot}
                    disabled={liveOwnScore === '' || liveOppScore === '' || liveRaidRate === ''}
                    className="flex-1 bg-primary text-white font-black font-headline text-xs uppercase tracking-widest rounded-xl hover:brightness-110 transition-all disabled:opacity-40 disabled:cursor-not-allowed flex items-center justify-center gap-2 shadow-[0_0_15px_rgba(99,102,241,0.3)]"
                  >
                    <BrainCircuit className="w-4 h-4" /> Record
                  </button>
                  <button
                    onClick={handleReset}
                    className="flex-1 bg-white/5 border border-white/10 text-neutral-400 font-black font-headline text-[10px] uppercase tracking-widest rounded-xl hover:bg-white/10 transition-all flex items-center justify-center gap-1"
                  >
                    <RotateCcw className="w-3 h-3" /> Reset
                  </button>
                </div>
              </div>
            </div>

            <div className="lg:col-span-4 grid grid-cols-2 gap-3">
              <div className={`col-span-2 rounded-xl p-4 flex items-center justify-between ${lstmError ? 'bg-error/10 border border-error/30' : 'bg-primary/10 border border-primary/20'}`}>
                <div>
                  <p className={`text-[10px] font-black font-headline uppercase tracking-widest mb-1 ${lstmError ? 'text-error' : 'text-primary'}`}>
                    {lstmError ? 'API Error' : lstmProb !== null ? (lstmModel === 'lstm' ? 'LSTM' : 'Fallback') + ' Win Probability' : 'Win Probability'}
                  </p>
                  <p className="text-3xl font-black font-headline text-white">
                    {lstmError ? '—' : lstmProb !== null ? `${lstmProb}%` : '—'}
                  </p>
                </div>
                <div className="text-right">
                  {momentum === 'up'      && <TrendingUp  className="w-8 h-8 text-emerald-400" />}
                  {momentum === 'down'    && <TrendingDown className="w-8 h-8 text-error" />}
                  {momentum === 'neutral' && <Minus        className="w-8 h-8 text-neutral-500" />}
                  <p className="text-[9px] font-bold text-neutral-500 uppercase tracking-widest mt-1">
                    {momentum === 'up' ? 'Momentum Up' : momentum === 'down' ? 'Momentum Down' : momentum === 'neutral' ? 'Neutral' : ''}
                  </p>
                </div>
              </div>
              <div className="bg-surface-container border border-white/10 rounded-xl p-3 text-center">
                <p className="text-2xl font-black font-headline text-white">{snapshotLog.length}</p>
                <p className="text-[9px] text-neutral-500 font-bold uppercase tracking-widest">Snapshots</p>
              </div>
              <div className="bg-surface-container border border-white/10 rounded-xl p-3 text-center">
                <p className="text-2xl font-black font-headline text-white">{Math.max(0, 40 - liveMinute + 1)}</p>
                <p className="text-[9px] text-neutral-500 font-bold uppercase tracking-widest">Mins Left</p>
              </div>
            </div>
          </div>

          {/* Chart + timeout */}
          {probHistory.length > 0 && (
            <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
              <div className="lg:col-span-2 silk-inset rounded-2xl p-6 border border-white/5">
                <p className="text-[10px] font-black font-headline uppercase tracking-widest text-neutral-500 mb-4">Win Probability Over Time</p>
                <div className="h-52">
                  <ResponsiveContainer width="100%" height="100%">
                    <LineChart data={probHistory} margin={{ top: 5, right: 10, left: -20, bottom: 5 }}>
                      <CartesianGrid strokeDasharray="3 3" stroke="#262626" vertical={false} />
                      <XAxis dataKey="minute" tick={{ fill: '#adaaaa', fontSize: 10 }} axisLine={false} tickLine={false} />
                      <YAxis domain={[0, 100]} tick={{ fill: '#adaaaa', fontSize: 10 }} axisLine={false} tickLine={false} tickFormatter={v => `${v}%`} />
                      <Tooltip
                        contentStyle={{ backgroundColor: '#1a1919', borderColor: '#262626', color: '#fff', borderRadius: '8px', fontSize: 11 }}
                        formatter={v => [`${v}%`, 'Win Prob']}
                        labelFormatter={l => `Minute ${l}`}
                      />
                      <ReferenceLine y={50} stroke="#444" strokeDasharray="4 4" />
                      <Line type="monotone" dataKey="prob" stroke="#6366f1" strokeWidth={2.5} dot={{ fill: '#6366f1', r: 4, strokeWidth: 0 }} activeDot={{ r: 6, fill: '#818cf8' }} />
                    </LineChart>
                  </ResponsiveContainer>
                </div>
              </div>

              <div className="flex flex-col gap-4">
                {timeoutAdvice && (
                  <div className={`rounded-2xl p-5 border flex-1 ${timeoutAdvice.advice === 'Take Timeout Now' ? 'bg-error/10 border-error/40' : 'bg-emerald-500/10 border-emerald-500/30'}`}>
                    <div className="flex items-center gap-2 mb-3">
                      {timeoutAdvice.advice === 'Take Timeout Now'
                        ? <AlertTriangle className="w-5 h-5 text-error" />
                        : <CheckCircle className="w-5 h-5 text-emerald-400" />}
                      <p className={`text-[10px] font-black font-headline uppercase tracking-widest ${timeoutAdvice.advice === 'Take Timeout Now' ? 'text-error' : 'text-emerald-400'}`}>
                        Timeout Advisor
                      </p>
                    </div>
                    <p className="text-lg font-black font-headline uppercase tracking-tight text-white">{timeoutAdvice.advice}</p>
                    <p className="text-xs text-neutral-400 font-body mt-2 leading-relaxed">{timeoutAdvice.reason}</p>
                  </div>
                )}
                <div className="silk-inset rounded-2xl p-5 border border-white/5 flex-1">
                  <p className="text-[10px] font-black font-headline uppercase tracking-widest text-neutral-500 mb-3">Momentum Tracker</p>
                  <div className="space-y-2">
                    {probHistory.slice(-5).map((p, i) => {
                      const prevEntry = probHistory[probHistory.length - 5 + i - 1];
                      const delta = prevEntry ? (p.prob ?? 0) - (prevEntry.prob ?? 0) : 0;
                      return (
                        <div key={i} className="flex items-center justify-between">
                          <span className="text-[10px] font-bold text-neutral-500 font-headline">Min {p.minute}</span>
                          <div className="flex items-center gap-2">
                            <div className="w-20 h-1.5 bg-white/5 rounded-full overflow-hidden">
                              <div className="h-full bg-primary rounded-full" style={{ width: `${p.prob ?? 0}%` }} />
                            </div>
                            <span className="text-xs font-black font-headline text-white w-10 text-right">{p.prob ?? '—'}%</span>
                            {delta > 0 && <TrendingUp className="w-3 h-3 text-emerald-400" />}
                            {delta < 0 && <TrendingDown className="w-3 h-3 text-error" />}
                            {delta === 0 && <Minus className="w-3 h-3 text-neutral-600" />}
                          </div>
                        </div>
                      );
                    })}
                  </div>
                </div>
              </div>
            </div>
          )}

          {/* Snapshot log */}
          {snapshotLog.length > 0 && (
            <div className="silk-inset rounded-2xl border border-white/5 overflow-hidden">
              <div className="px-6 py-4 border-b border-white/5 flex items-center justify-between">
                <p className="text-[10px] font-black font-headline uppercase tracking-widest text-neutral-500">Sequence History</p>
                <span className="text-[9px] bg-primary/10 border border-primary/20 text-primary font-black uppercase tracking-widest px-2 py-0.5 rounded-full">{snapshotLog.length} entries</span>
              </div>
              <div className="overflow-x-auto max-h-52 overflow-y-auto custom-scrollbar">
                <table className="w-full text-xs font-headline">
                  <thead className="sticky top-0 bg-surface-container-high border-b border-white/5">
                    <tr>
                      {['Min', 'Our Score', 'Opp Score', 'Diff', 'Raid %', 'LSTM Prob', 'Model'].map(h => (
                        <th key={h} className="px-4 py-3 text-left text-[9px] font-black uppercase tracking-widest text-neutral-500">{h}</th>
                      ))}
                    </tr>
                  </thead>
                  <tbody>
                    {snapshotLog.map((row, i) => (
                      <tr key={i} className="border-b border-white/5 hover:bg-white/[0.02] transition-colors">
                        <td className="px-4 py-3 font-black text-white">{row.minute}</td>
                        <td className="px-4 py-3 text-primary font-black">{row.own}</td>
                        <td className="px-4 py-3 text-neutral-400">{row.opp}</td>
                        <td className={`px-4 py-3 font-black ${row.diff > 0 ? 'text-emerald-400' : row.diff < 0 ? 'text-error' : 'text-neutral-500'}`}>
                          {row.diff > 0 ? `+${row.diff}` : row.diff}
                        </td>
                        <td className="px-4 py-3 text-neutral-300">{row.raid}%</td>
                        <td className="px-4 py-3">
                          {row.prob !== null
                            ? <span className={`font-black ${row.prob >= 60 ? 'text-emerald-400' : row.prob <= 40 ? 'text-error' : 'text-white'}`}>{row.prob}%</span>
                            : '—'}
                        </td>
                        <td className="px-4 py-3 text-[9px] text-neutral-600 uppercase tracking-widest">{row.model}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          )}

          {snapshotLog.length === 0 && (
            <div className="text-center py-10 border border-dashed border-white/10 rounded-2xl">
              <BrainCircuit className="w-10 h-10 text-neutral-700 mx-auto mb-3" />
              <p className="text-neutral-500 font-headline font-black uppercase tracking-widest text-xs">Enter match state above and click Record to start LSTM analysis</p>
            </div>
          )}
        </div>
      )}
    </section>
  );
}

// ─── Player Detail Panel (task 10.2) ─────────────────────────────────────────
const SUB_POSITIONS = ['Raider', 'Defender', 'All Rounder'];

function buildRadarData(p) {
  return [
    { subject: 'Raid %',      A: p.successful_raid_pct || 0,                   fullMark: 100 },
    { subject: 'Tackle %',    A: p.tackle_success_rate || 0,                   fullMark: 100 },
    { subject: 'Pts/Match',   A: Math.min((p.points_per_match || 0) * 5, 100), fullMark: 100 },
    { subject: 'Super Raids', A: Math.min((p.super_raids || 0) * 6, 100),       fullMark: 100 },
    { subject: 'High 5s',     A: Math.min((p.high_5s || 0) * 10, 100),          fullMark: 100 },
    { subject: 'Matches',     A: Math.min((p.matches_played || 0) * 5, 100),    fullMark: 100 },
  ];
}

function PlayerDetailPanel({ player, teamName }) {
  const [subPosition, setSubPosition]       = useState(player.position || 'Raider');
  const [currentPlayerName, setCurrentPlayerName] = useState('');
  const [subLoading, setSubLoading]         = useState(false);
  const [subError, setSubError]             = useState(null);
  const [subResults, setSubResults]         = useState(null);

  // Reset substitution state when selected player changes
  useEffect(() => {
    setSubPosition(player.position || 'Raider');
    setCurrentPlayerName('');
    setSubError(null);
    setSubResults(null);
  }, [player.name]);

  const handleGetRecommendations = async () => {
    setSubLoading(true);
    setSubError(null);
    setSubResults(null);
    try {
      const body = {
        position: subPosition,
        team_id: teamName,
        top_n: 5,
      };
      if (currentPlayerName.trim()) body.current_player = currentPlayerName.trim();

      const res = await fetch(`${API}/api/predict/substitution`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(body),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      setSubResults(data.recommendations || []);
    } catch (err) {
      setSubError(err.message);
    } finally {
      setSubLoading(false);
    }
  };

  const radarData = buildRadarData(player);

  return (
    <div className="space-y-5 overflow-y-auto max-h-[680px] custom-scrollbar pr-1">
      {/* Player header */}
      <div className="flex items-start justify-between gap-4">
        <div>
          <p className="font-headline font-black text-white uppercase tracking-tight text-xl leading-tight">
            {player.name}
          </p>
          <div className="flex items-center gap-2 mt-1">
            <span className={`text-[9px] font-black uppercase tracking-widest border rounded-full px-2 py-0.5 ${positionColor(player.position)}`}>
              {player.position}
            </span>
            <span className="text-[9px] text-neutral-500 font-bold uppercase tracking-widest">
              {player.team}
            </span>
          </div>
        </div>
        <div className="text-right flex-shrink-0">
          <p className="font-headline font-black text-3xl text-white leading-none">
            {player.overall_score.toFixed(1)}
          </p>
          <p className="text-[9px] text-neutral-500 font-bold uppercase tracking-widest mt-0.5">
            Overall Score
          </p>
        </div>
      </div>

      {/* Radar chart + score bars side by side */}
      <div className="grid grid-cols-1 sm:grid-cols-2 gap-4">
        {/* Radar chart */}
        <div className="silk-inset rounded-2xl border border-white/5 p-4">
          <p className="text-[9px] font-black uppercase tracking-widest text-neutral-500 mb-2">
            Performance Radar
          </p>
          <div className="h-44">
            <ResponsiveContainer width="100%" height="100%">
              <RadarChart data={radarData}>
                <PolarGrid stroke="#262626" />
                <PolarAngleAxis
                  dataKey="subject"
                  tick={{ fill: '#adaaaa', fontSize: 8, fontFamily: 'Space Grotesk' }}
                />
                <PolarRadiusAxis tick={false} axisLine={false} />
                <Radar dataKey="A" stroke="#6366f1" fill="#6366f1" fillOpacity={0.35} />
                <Tooltip
                  contentStyle={{
                    backgroundColor: '#1a1919',
                    borderColor: '#262626',
                    color: '#fff',
                    borderRadius: '8px',
                    fontSize: 11,
                  }}
                />
              </RadarChart>
            </ResponsiveContainer>
          </div>
        </div>

        {/* Score bars + key stats */}
        <div className="flex flex-col gap-3">
          {/* Score bars */}
          <div className="space-y-2">
            {[
              { label: 'Raider Score',   value: player.raider_score,   color: 'bg-primary' },
              { label: 'Defender Score', value: player.defender_score, color: 'bg-emerald-400' },
            ].map(({ label, value, color }) => (
              <div key={label}>
                <div className="flex justify-between text-[9px] font-black uppercase tracking-widest mb-1">
                  <span className="text-neutral-500">{label}</span>
                  <span className="text-white">{value.toFixed(1)}</span>
                </div>
                <div className="w-full h-1.5 silk-inset rounded-full overflow-hidden">
                  <div
                    className={`${color} h-full rounded-full transition-all duration-700`}
                    style={{ width: `${Math.min(100, value)}%` }}
                  />
                </div>
              </div>
            ))}
          </div>

          {/* Key stats grid */}
          <div className="grid grid-cols-3 gap-2 mt-1">
            {[
              { label: 'Pts/Match',   value: player.points_per_match?.toFixed(1) ?? '—' },
              { label: 'Raid %',      value: player.successful_raid_pct != null ? `${player.successful_raid_pct.toFixed(1)}%` : '—' },
              { label: 'Tackle %',    value: player.tackle_success_rate != null ? `${player.tackle_success_rate.toFixed(1)}%` : '—' },
              { label: 'Super Raids', value: player.super_raids ?? '—' },
              { label: 'High 5s',     value: player.high_5s ?? '—' },
              { label: 'Matches',     value: player.matches_played ?? '—' },
            ].map(({ label, value }) => (
              <div key={label} className="bg-surface border border-white/5 rounded-xl p-2 text-center">
                <p className="font-headline font-black text-white text-base leading-none">{value}</p>
                <p className="text-[7px] font-bold text-neutral-600 uppercase tracking-widest mt-0.5">{label}</p>
              </div>
            ))}
          </div>
        </div>
      </div>

      {/* Substitution recommender */}
      <div className="silk-inset rounded-2xl border border-white/5 p-5 space-y-4">
        <p className="text-[9px] font-black uppercase tracking-widest text-primary">
          Substitution Recommender
        </p>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3">
          {/* Position selector */}
          <div>
            <label className="block text-[9px] font-black uppercase tracking-widest text-neutral-500 mb-1.5">
              Position
            </label>
            <select
              value={subPosition}
              onChange={e => setSubPosition(e.target.value)}
              className="w-full bg-surface border border-white/10 rounded-xl px-3 py-2.5 text-white text-xs font-headline focus:outline-none focus:border-primary transition-all appearance-none cursor-pointer"
            >
              {SUB_POSITIONS.map(pos => (
                <option key={pos} value={pos} className="bg-[#1a1919]">{pos}</option>
              ))}
            </select>
          </div>

          {/* Current player name (optional) */}
          <div>
            <label className="block text-[9px] font-black uppercase tracking-widest text-neutral-500 mb-1.5">
              Current Player <span className="text-neutral-700">(optional)</span>
            </label>
            <input
              type="text"
              placeholder="Player to replace…"
              value={currentPlayerName}
              onChange={e => setCurrentPlayerName(e.target.value)}
              className="w-full bg-surface border border-white/10 rounded-xl px-3 py-2.5 text-white text-xs font-headline focus:outline-none focus:border-primary transition-all placeholder:text-neutral-700"
            />
          </div>
        </div>

        <button
          onClick={handleGetRecommendations}
          disabled={subLoading}
          className="w-full py-3 bg-gradient-to-br from-primary to-indigo-600 text-[#0e0e0e] font-black font-headline text-xs uppercase tracking-widest rounded-xl flex items-center justify-center gap-2 shadow-[0_4px_14px_rgba(99,102,241,0.3)] hover:shadow-[0_8px_20px_rgba(99,102,241,0.5)] hover:scale-[1.01] transition-all duration-300 disabled:opacity-50 disabled:cursor-not-allowed disabled:scale-100"
        >
          {subLoading
            ? <Activity className="w-4 h-4 animate-spin" />
            : <Users className="w-4 h-4" />}
          {subLoading ? 'Fetching…' : 'Get Recommendations'}
        </button>

        {/* Error state */}
        {subError && (
          <div className="flex items-center gap-2 bg-error/10 border border-error/30 rounded-xl px-4 py-3">
            <AlertTriangle className="w-4 h-4 text-error flex-shrink-0" />
            <p className="text-error text-xs font-body">{subError}</p>
          </div>
        )}

        {/* Results */}
        {subResults && subResults.length === 0 && (
          <div className="text-center py-6 border border-dashed border-white/10 rounded-xl">
            <p className="text-neutral-600 font-headline font-black uppercase tracking-widest text-[10px]">
              No recommendations found
            </p>
          </div>
        )}

        {subResults && subResults.length > 0 && (
          <div className="space-y-2">
            <p className="text-[9px] font-black uppercase tracking-widest text-neutral-500">
              Top {subResults.length} Candidates
            </p>
            {subResults.map((rec, idx) => (
              <div
                key={rec.name}
                className={`flex items-center gap-3 px-4 py-3 rounded-xl border transition-all ${
                  idx === 0
                    ? 'bg-amber-400/10 border-amber-400/40 shadow-[0_0_12px_rgba(251,191,36,0.15)]'
                    : 'bg-surface border-white/5'
                }`}
              >
                {/* Rank badge */}
                <span className={`w-6 h-6 rounded-lg flex items-center justify-center text-[9px] font-black font-headline flex-shrink-0 ${
                  idx === 0
                    ? 'bg-amber-400/20 text-amber-400 border border-amber-400/40'
                    : 'bg-white/5 text-neutral-600 border border-white/5'
                }`}>
                  {idx + 1}
                </span>

                <div className="flex-1 min-w-0">
                  <div className="flex items-center gap-2">
                    <p className={`text-xs font-black font-headline uppercase truncate ${idx === 0 ? 'text-amber-300' : 'text-white'}`}>
                      {rec.name}
                    </p>
                    {idx === 0 && (
                      <span className="text-[8px] font-black uppercase tracking-widest bg-amber-400/20 text-amber-400 border border-amber-400/30 px-1.5 py-0.5 rounded-full flex-shrink-0">
                        Top Pick
                      </span>
                    )}
                  </div>
                  <span className={`inline-block text-[8px] font-black uppercase tracking-widest border rounded-full px-1.5 py-0.5 mt-0.5 ${positionColor(rec.position)}`}>
                    {rec.position}
                  </span>
                </div>

                <div className="text-right flex-shrink-0">
                  <p className={`text-sm font-black font-headline ${idx === 0 ? 'text-amber-300' : 'text-white'}`}>
                    {rec.overall_score?.toFixed(1) ?? '—'}
                  </p>
                  <p className="text-[8px] font-bold text-neutral-600 uppercase tracking-widest">Score</p>
                </div>
              </div>
            ))}
          </div>
        )}
      </div>
    </div>
  );
}

// ─── Players Analysis Module ──────────────────────────────────────────────────
const POSITIONS = ['All', 'Raider', 'Defender', 'All Rounder'];

function positionColor(position) {
  if (position === 'Raider')      return 'text-primary bg-primary/10 border-primary/20';
  if (position === 'Defender')    return 'text-emerald-400 bg-emerald-400/10 border-emerald-400/20';
  if (position === 'All Rounder') return 'text-amber-400 bg-amber-400/10 border-amber-400/20';
  return 'text-neutral-400 bg-white/5 border-white/10';
}

function PlayersAnalysisModule() {
  const [open, setOpen]               = useState(true);
  const [players, setPlayers]         = useState([]);
  const [loading, setLoading]         = useState(false);
  const [error, setError]             = useState(null);
  const [posFilter, setPosFilter]     = useState('All');
  const [search, setSearch]           = useState('');
  const [selectedPlayer, setSelectedPlayer] = useState(null);
  const teamName = useTeamName();

  useEffect(() => {
    setLoading(true);
    setError(null);
    const url = teamName
      ? `${API}/api/players/analysis?top_n=300&team=${encodeURIComponent(teamName)}`
      : `${API}/api/players/analysis?top_n=300`;
    fetch(url)
      .then(r => {
        if (!r.ok) throw new Error(`HTTP ${r.status}`);
        return r.json();
      })
      .then(data => {
        const sorted = [...data].sort((a, b) => b.overall_score - a.overall_score);
        setPlayers(sorted);
        setLoading(false);
      })
      .catch(err => {
        setError(err.message);
        setLoading(false);
      });
  }, []);

  // Apply position filter and name search
  const filtered = players.filter(p => {
    const matchPos = posFilter === 'All' || p.position === posFilter;
    const matchName = search.trim() === '' || p.name.toLowerCase().includes(search.trim().toLowerCase());
    return matchPos && matchName;
  });

  return (
    <section className="silk-card rounded-2xl border border-white/5 overflow-hidden">
      {/* Section header / toggle */}
      <button
        onClick={() => setOpen(o => !o)}
        className="w-full flex items-center justify-between px-8 py-5 hover:bg-white/[0.02] transition-colors"
      >
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 rounded-lg bg-primary/15 border border-primary/30 flex items-center justify-center">
            <Users className="w-4 h-4 text-primary" />
          </div>
          <div className="text-left">
            <p className="font-headline font-black text-white uppercase tracking-tight text-base">
              Players Analysis
            </p>
            <p className="text-[10px] text-neutral-500 font-bold uppercase tracking-widest">
              Squad · Performance Rankings
            </p>
          </div>
          {!loading && players.length > 0 && (
            <span className="ml-3 text-[9px] bg-primary/10 border border-primary/20 text-primary font-black uppercase tracking-widest px-2 py-0.5 rounded-full">
              {players.length} Players
            </span>
          )}
        </div>
        {open
          ? <ChevronUp className="w-4 h-4 text-neutral-500" />
          : <ChevronDown className="w-4 h-4 text-neutral-500" />}
      </button>

      {open && (
        <div className="border-t border-white/5 p-8 animate-fade-up space-y-6">

          {/* Loading state */}
          {loading && (
            <div className="flex items-center justify-center py-16">
              <Activity className="w-6 h-6 text-primary animate-spin mr-3" />
              <span className="text-neutral-500 font-headline font-black uppercase tracking-widest text-xs">
                Loading squad data…
              </span>
            </div>
          )}

          {/* Error state */}
          {!loading && error && (
            <div className="text-center py-12 border border-dashed border-error/30 rounded-2xl bg-error/5">
              <AlertTriangle className="w-8 h-8 text-error mx-auto mb-3" />
              <p className="text-error font-headline font-black uppercase tracking-widest text-xs mb-1">
                Failed to load players
              </p>
              <p className="text-neutral-500 text-xs font-body">{error}</p>
            </div>
          )}

          {/* Empty state */}
          {!loading && !error && players.length === 0 && (
            <div className="text-center py-16 border border-dashed border-white/10 rounded-2xl">
              <Users className="w-10 h-10 text-neutral-700 mx-auto mb-3" />
              <p className="text-neutral-500 font-headline font-black uppercase tracking-widest text-xs">
                No players found for your team
              </p>
            </div>
          )}

          {/* Main content */}
          {!loading && !error && players.length > 0 && (
            <div className="grid grid-cols-1 lg:grid-cols-12 gap-6">

              {/* ── Left: filter + ranked list ── */}
              <div className="lg:col-span-5 xl:col-span-4 flex flex-col gap-4">

                {/* Search */}
                <div className="relative">
                  <Search className="absolute left-3 top-1/2 -translate-y-1/2 w-3.5 h-3.5 text-neutral-500 pointer-events-none" />
                  <input
                    type="text"
                    placeholder="Search player…"
                    value={search}
                    onChange={e => setSearch(e.target.value)}
                    className="w-full bg-surface border border-white/10 rounded-xl pl-9 pr-4 py-2.5 text-white text-xs font-headline focus:outline-none focus:border-primary transition-all placeholder:text-neutral-600"
                  />
                </div>

                {/* Position filter tabs */}
                <div className="flex gap-1 bg-surface/50 p-1 rounded-xl border border-white/5">
                  {POSITIONS.map(pos => (
                    <button
                      key={pos}
                      onClick={() => setPosFilter(pos)}
                      className={`flex-1 py-1.5 text-[9px] font-black uppercase tracking-widest rounded-lg transition-all ${
                        posFilter === pos
                          ? 'bg-primary text-[#0e0e0e] shadow-[0_0_10px_rgba(99,102,241,0.35)]'
                          : 'bg-transparent text-neutral-500 hover:text-white'
                      }`}
                    >
                      {pos}
                    </button>
                  ))}
                </div>

                {/* Ranked list */}
                <div className="space-y-2 max-h-[420px] overflow-y-auto pr-1 custom-scrollbar">
                  {filtered.length === 0 ? (
                    <div className="text-center py-10 border border-dashed border-white/10 rounded-2xl">
                      <p className="text-neutral-600 font-headline font-black uppercase tracking-widest text-[10px]">
                        No players match filters
                      </p>
                    </div>
                  ) : (
                    filtered.map((p, idx) => {
                      const rank = players.indexOf(p) + 1; // rank in full sorted list
                      const isSelected = selectedPlayer?.name === p.name;
                      return (
                        <button
                          key={p.name}
                          onClick={() => setSelectedPlayer(isSelected ? null : p)}
                          className={`w-full flex items-center gap-3 px-4 py-3 rounded-xl border transition-all text-left ${
                            isSelected
                              ? 'bg-primary/10 border-primary/30'
                              : 'bg-surface border-white/5 hover:border-white/15 hover:bg-white/[0.03]'
                          }`}
                        >
                          {/* Rank badge */}
                          <span className={`w-6 h-6 rounded-lg flex items-center justify-center text-[9px] font-black font-headline flex-shrink-0 ${
                            rank === 1 ? 'bg-amber-400/20 text-amber-400 border border-amber-400/30' :
                            rank === 2 ? 'bg-neutral-400/10 text-neutral-300 border border-neutral-400/20' :
                            rank === 3 ? 'bg-orange-700/20 text-orange-400 border border-orange-700/30' :
                            'bg-white/5 text-neutral-600 border border-white/5'
                          }`}>
                            {rank}
                          </span>

                          {/* Name + position */}
                          <div className="flex-1 min-w-0">
                            <p className="text-xs font-black font-headline text-white uppercase truncate">
                              {p.name}
                            </p>
                            <span className={`inline-block text-[8px] font-black uppercase tracking-widest border rounded-full px-1.5 py-0.5 mt-0.5 ${positionColor(p.position)}`}>
                              {p.position}
                            </span>
                          </div>

                          {/* Overall score */}
                          <div className="text-right flex-shrink-0">
                            <p className="text-sm font-black font-headline text-white">
                              {p.overall_score.toFixed(1)}
                            </p>
                            <p className="text-[8px] font-bold text-neutral-600 uppercase tracking-widest">Score</p>
                          </div>
                        </button>
                      );
                    })
                  )}
                </div>
              </div>

              {/* ── Right: player detail panel ── */}
              <div className="lg:col-span-7 xl:col-span-8 silk-inset rounded-2xl border border-white/5 p-6 flex flex-col justify-center min-h-[300px]">
                {!selectedPlayer ? (
                  <div className="flex flex-col items-center justify-center h-full text-center py-10">
                    <Users className="w-10 h-10 text-neutral-700 mb-3" />
                    <p className="text-neutral-500 font-headline font-black uppercase tracking-widest text-xs">
                      Select a player to view details
                    </p>
                    <p className="text-neutral-700 text-[10px] font-body mt-1">
                      Player detail view and substitution recommender coming in task 10.2
                    </p>
                  </div>
                ) : (
                  <PlayerDetailPanel
                    player={selectedPlayer}
                    teamName={teamName}
                  />
                )}
              </div>
            </div>
          )}
        </div>
      )}
    </section>
  );
}

function PreMatchPredictionModule() {
  const [open, setOpen]           = useState(false);
  const [teams, setTeams]         = useState([]);
  const [teamsLoading, setTeamsLoading] = useState(false);
  const [homeTeamId, setHomeTeamId] = useState('');
  const [awayTeamId, setAwayTeamId] = useState('');
  const [sameTeamError, setSameTeamError] = useState(false);
  const [loading, setLoading]     = useState(false);
  const [result, setResult]       = useState(null);
  const [apiError, setApiError]   = useState(null);

  // Fetch teams on mount
  useEffect(() => {
    setTeamsLoading(true);
    fetch(`${API}/api/teams`)
      .then(r => r.json())
      .then(data => {
        setTeams(data || []);
        setTeamsLoading(false);
      })
      .catch(() => setTeamsLoading(false));
  }, []);

  const handleHomeChange = (val) => {
    setHomeTeamId(val);
    setSameTeamError(false);
    setResult(null);
    setApiError(null);
  };

  const handleAwayChange = (val) => {
    setAwayTeamId(val);
    setSameTeamError(false);
    setResult(null);
    setApiError(null);
  };

  const handleSubmit = async (e) => {
    e.preventDefault();

    // Don't allow same team on both sides
    if (homeTeamId && awayTeamId && homeTeamId === awayTeamId) {
      setSameTeamError(true);
      return;
    }

    setLoading(true);
    setApiError(null);
    setResult(null);

    try {
      const res = await fetch(`${API}/api/predict/match-outcome`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ home_team_id: homeTeamId, away_team_id: awayTeamId }),
      });
      if (!res.ok) throw new Error(`HTTP ${res.status}`);
      const data = await res.json();
      setResult(data);
    } catch (err) {
      setApiError(err.message);
    } finally {
      setLoading(false);
    }
  };

  const modelLabel = result?.model === 'random_forest' ? 'Random Forest' : 'Formula Fallback';
  const confidence = result ? Math.round(result.confidence * 100) : 0;

  return (
    <section className="silk-card rounded-2xl border border-white/5 overflow-hidden">
      {/* Section header / toggle */}
      <button
        onClick={() => setOpen(o => !o)}
        className="w-full flex items-center justify-between px-8 py-5 hover:bg-white/[0.02] transition-colors"
      >
        <div className="flex items-center gap-3">
          <div className="w-8 h-8 rounded-lg bg-primary/15 border border-primary/30 flex items-center justify-center">
            <Zap className="w-4 h-4 text-primary" />
          </div>
          <div className="text-left">
            <p className="font-headline font-black text-white uppercase tracking-tight text-base">
              Pre-Match Prediction
            </p>
            <p className="text-[10px] text-neutral-500 font-bold uppercase tracking-widest">
              Random Forest · Match Outcome
            </p>
          </div>
          <span className="ml-3 text-[9px] bg-primary/10 border border-primary/20 text-primary font-black uppercase tracking-widest px-2 py-0.5 rounded-full">
            AI
          </span>
        </div>
        <div className="flex items-center gap-3">
          {result && (
            <span className="text-[10px] font-black font-headline text-emerald-400 uppercase tracking-widest">
              Prediction Ready
            </span>
          )}
          {open
            ? <ChevronUp className="w-4 h-4 text-neutral-500" />
            : <ChevronDown className="w-4 h-4 text-neutral-500" />}
        </div>
      </button>

      {open && (
        <div className="border-t border-white/5 p-8 animate-fade-up">
          <div className="grid grid-cols-1 lg:grid-cols-12 gap-8">

            {/* ── Left: form ── */}
            <div className="lg:col-span-7 silk-inset rounded-2xl border border-white/5 p-6">
              <p className="text-[10px] font-black uppercase tracking-widest text-neutral-500 mb-6">
                Select Teams
              </p>

              <form onSubmit={handleSubmit} className="space-y-5">
                {/* Home Team */}
                <div>
                  <label className="block text-[10px] font-black uppercase tracking-widest text-primary mb-2">
                    Home Team
                  </label>
                  <select
                    value={homeTeamId}
                    onChange={e => handleHomeChange(e.target.value)}
                    disabled={teamsLoading}
                    className="w-full bg-surface-container border border-white/10 rounded-xl px-4 py-3 text-white text-sm font-headline focus:outline-none focus:border-primary transition-all appearance-none cursor-pointer disabled:opacity-50"
                  >
                    <option value="" className="bg-[#1a1919]">
                      {teamsLoading ? 'Loading teams…' : '— Select Home Team —'}
                    </option>
                    {teams.map(t => (
                      <option key={t.id} value={t.id} className="bg-[#1a1919]">{t.name}</option>
                    ))}
                  </select>
                </div>

                {/* Away Team */}
                <div>
                  <label className="block text-[10px] font-black uppercase tracking-widest text-neutral-400 mb-2">
                    Away Team
                  </label>
                  <select
                    value={awayTeamId}
                    onChange={e => handleAwayChange(e.target.value)}
                    disabled={teamsLoading}
                    className="w-full bg-surface border border-white/5 rounded-xl px-4 py-3 text-neutral-300 text-sm font-headline focus:outline-none focus:border-primary transition-all appearance-none cursor-pointer disabled:opacity-50"
                  >
                    <option value="" className="bg-[#1a1919]">
                      {teamsLoading ? 'Loading teams…' : '— Select Away Team —'}
                    </option>
                    {teams.map(t => (
                      <option key={t.id} value={t.id} className="bg-[#1a1919]">{t.name}</option>
                    ))}
                  </select>
                </div>

                {/* Same-team error */}
                {sameTeamError && (
                  <div className="flex items-center gap-2 bg-error/10 border border-error/30 rounded-xl px-4 py-3">
                    <AlertTriangle className="w-4 h-4 text-error flex-shrink-0" />
                    <p className="text-error text-xs font-body">
                      Home and Away teams must be different.
                    </p>
                  </div>
                )}

                {/* API error */}
                {apiError && (
                  <div className="flex items-center gap-2 bg-error/10 border border-error/30 rounded-xl px-4 py-3">
                    <AlertTriangle className="w-4 h-4 text-error flex-shrink-0" />
                    <p className="text-error text-xs font-body">
                      Prediction failed: {apiError}
                    </p>
                  </div>
                )}

                <button
                  type="submit"
                  disabled={!homeTeamId || !awayTeamId || loading}
                  className="w-full py-4 bg-gradient-to-br from-primary to-indigo-600 text-[#0e0e0e] font-black font-headline text-xs uppercase tracking-widest rounded-xl flex items-center justify-center gap-3 shadow-[0_8px_20px_rgba(99,102,241,0.3)] hover:shadow-[0_12px_30px_rgba(99,102,241,0.5)] hover:scale-[1.02] transition-all duration-300 border-t border-white/20 disabled:opacity-40 disabled:cursor-not-allowed disabled:scale-100"
                >
                  {loading
                    ? <Activity className="w-4 h-4 animate-spin" />
                    : <Zap className="w-4 h-4" />}
                  {loading ? 'Predicting…' : 'Predict Match Outcome'}
                </button>
              </form>
            </div>

            {/* ── Right: result panel ── */}
            <div className="lg:col-span-5 silk-inset rounded-2xl border border-white/5 p-6 flex flex-col justify-center">
              {!result ? (
                <div className="flex flex-col items-center justify-center text-center py-8">
                  <Zap className="w-10 h-10 text-neutral-700 mb-3" />
                  <p className="text-neutral-500 font-headline font-black uppercase tracking-widest text-xs">
                    Submit to see prediction
                  </p>
                  <p className="text-neutral-700 text-[10px] font-body mt-1">
                    Select both teams and click Predict
                  </p>
                </div>
              ) : (
                <div className="space-y-5 animate-fade-up">
                  <div>
                    <p className="text-[9px] font-black uppercase tracking-widest text-neutral-500 mb-1">
                      Predicted Winner
                    </p>
                    <p className="font-headline font-black text-white text-2xl uppercase tracking-tight leading-tight">
                      {result.predicted_winner}
                    </p>
                  </div>

                  {/* Confidence bar */}
                  <div>
                    <div className="flex justify-between text-[9px] font-black uppercase tracking-widest mb-2">
                      <span className="text-neutral-500">Confidence</span>
                      <span className="text-primary">{confidence}%</span>
                    </div>
                    <div className="w-full h-2 silk-inset rounded-full overflow-hidden">
                      <div
                        className="bg-primary h-full rounded-full transition-all duration-700"
                        style={{ width: `${confidence}%` }}
                      />
                    </div>
                  </div>

                  {/* Model badge */}
                  <div className="flex items-center gap-2">
                    <span className="text-[9px] bg-primary/10 border border-primary/20 text-primary font-black uppercase tracking-widest px-2 py-0.5 rounded-full">
                      {modelLabel}
                    </span>
                  </div>
                </div>
              )}
            </div>

          </div>
        </div>
      )}
    </section>
  );
}

// ─── Root CoachDashboard ──────────────────────────────────────────────────────
export default function CoachDashboard() {
  return (
    <div className="space-y-6 animate-fade-up">
      {/* Section 1 — Tactical Analysis */}
      <TacticalAnalysisModule />

      {/* Section 2 — Live Match Analysis */}
      <LiveMatchModule />

      {/* Section 3 — Players Analysis (Task 10) */}
      <PlayersAnalysisModule />

      {/* Section 4 — Pre-Match Prediction (Task 11) */}
      <PreMatchPredictionModule />
    </div>
  );
}
