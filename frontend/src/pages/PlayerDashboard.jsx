import React, { useState, useEffect, useRef } from 'react';
import {
  RadarChart, Radar, PolarGrid, PolarAngleAxis, PolarRadiusAxis,
  Tooltip, ResponsiveContainer, BarChart, Bar, XAxis, YAxis,
  CartesianGrid, Cell, PieChart, Pie
} from 'recharts';
import { AlertCircle, RefreshCw, Camera, X, Shield, Zap, Target, Award, TrendingUp, Activity } from 'lucide-react';
import { useAuth } from '../hooks/useAuth';

const API = import.meta.env.VITE_API_URL || 'http://localhost:8000';

const POS_COLORS = { Raider: 'text-primary', Defender: 'text-emerald-400', 'All Rounder': 'text-yellow-400' };
const POS_BG     = { Raider: 'bg-primary/10 border-primary/30', Defender: 'bg-emerald-500/10 border-emerald-500/30', 'All Rounder': 'bg-yellow-500/10 border-yellow-500/30' };
const POS_ACCENT = { Raider: '#6366f1', Defender: '#34d399', 'All Rounder': '#facc15' };
const AVATAR_KEY = (id) => `pkl_avatar_${id}`;

// ── Reusable components ───────────────────────────────────────────────────────
function StatCard({ label, value, sub, color = 'text-white', icon: Icon }) {
  return (
    <div className="silk-card rounded-2xl p-4 border border-white/5 flex flex-col gap-1">
      <div className="flex items-center justify-between mb-1">
        <p className="text-[9px] font-black font-headline uppercase tracking-widest text-neutral-500">{label}</p>
        {Icon && <Icon className={`w-3.5 h-3.5 ${color} opacity-60`} />}
      </div>
      <p className={`text-2xl font-black font-headline leading-none ${color}`}>{value}</p>
      {sub && <p className="text-[9px] text-neutral-600 font-body">{sub}</p>}
    </div>
  );
}

function ScoreBar({ label, value, max = 100, color = 'bg-primary' }) {
  return (
    <div>
      <div className="flex justify-between text-[10px] font-bold font-headline uppercase tracking-widest mb-1">
        <span className="text-neutral-500">{label}</span>
        <span className="text-white">{Number(value).toFixed(1)}</span>
      </div>
      <div className="h-1.5 bg-white/5 rounded-full overflow-hidden">
        <div className={`h-full ${color} rounded-full transition-all duration-700`}
          style={{ width: `${Math.min(100, (value / max) * 100)}%` }} />
      </div>
    </div>
  );
}

// ── Avatar ────────────────────────────────────────────────────────────────────
function PlayerAvatar({ name, playerId, size = 'xl', editable = false, onUpload }) {
  const [avatar, setAvatar] = useState(() => localStorage.getItem(AVATAR_KEY(playerId)) || null);
  const [dragging, setDragging] = useState(false);
  const fileRef = useRef(null);
  const sizeMap = { xl: 'w-28 h-28 text-3xl', lg: 'w-20 h-20 text-2xl', sm: 'w-9 h-9 text-xs' };
  const initials = name ? name.split(' ').map(w => w[0]).join('').slice(0, 2).toUpperCase() : '?';

  const handleFile = (file) => {
    if (!file || !file.type.startsWith('image/')) return;
    if (file.size > 5 * 1024 * 1024) { alert('Max 5MB'); return; }
    const reader = new FileReader();
    reader.onload = (e) => {
      localStorage.setItem(AVATAR_KEY(playerId), e.target.result);
      setAvatar(e.target.result);
      onUpload?.(e.target.result);
    };
    reader.readAsDataURL(file);
  };

  if (!editable) {
    return (
      <div className={`${sizeMap[size]} rounded-full overflow-hidden border-2 border-white/10 flex-shrink-0 flex items-center justify-center bg-surface-container`}>
        {avatar ? <img src={avatar} alt={name} className="w-full h-full object-cover" />
          : <span className="font-headline font-black text-neutral-400">{initials}</span>}
      </div>
    );
  }

  return (
    <div className="relative group flex-shrink-0">
      <div
        className={`${sizeMap[size]} rounded-full overflow-hidden border-2 cursor-pointer transition-all
          ${dragging ? 'border-primary scale-105' : 'border-white/10 hover:border-primary/50'}
          flex items-center justify-center bg-surface-container`}
        onClick={() => fileRef.current?.click()}
        onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => { e.preventDefault(); setDragging(false); handleFile(e.dataTransfer.files[0]); }}
      >
        {avatar ? <img src={avatar} alt={name} className="w-full h-full object-cover" />
          : <span className="font-headline font-black text-neutral-400">{initials}</span>}
        <div className="absolute inset-0 bg-black/60 rounded-full opacity-0 group-hover:opacity-100 transition-opacity flex flex-col items-center justify-center gap-1">
          <Camera className="w-5 h-5 text-white" />
          <span className="text-[9px] text-white font-black uppercase">{avatar ? 'Change' : 'Upload'}</span>
        </div>
      </div>
      {avatar && (
        <button onClick={(e) => { e.stopPropagation(); localStorage.removeItem(AVATAR_KEY(playerId)); setAvatar(null); onUpload?.(null); }}
          className="absolute -top-1 -right-1 w-5 h-5 bg-error rounded-full flex items-center justify-center opacity-0 group-hover:opacity-100 transition-opacity">
          <X className="w-3 h-3 text-white" />
        </button>
      )}
      <input ref={fileRef} type="file" accept="image/*" className="hidden" onChange={(e) => handleFile(e.target.files[0])} />
    </div>
  );
}

// ── Main Dashboard ────────────────────────────────────────────────────────────
export default function PlayerDashboard() {
  const [player, setPlayer]   = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError]     = useState(null);

  const { playerId: supabasePlayerId, session } = useAuth();

  // Support both Supabase session and localStorage fallback
  const localUser = (() => {
    try { return JSON.parse(localStorage.getItem('pkl_user') || 'null'); }
    catch { return null; }
  })();

  const playerId   = supabasePlayerId ?? localUser?.player_id ?? null;
  const playerName = session?.user?.user_metadata?.display_name
    ?? localUser?.display_name
    ?? null;

  const fetchPlayer = async () => {
    setLoading(true);
    setError(null);
    if (!playerId || !playerName) {
      setError('Player session not found. Please log in again.');
      setLoading(false);
      return;
    }
    try {
      const res = await fetch(`${API}/api/players/analysis?top_n=300`);
      if (!res.ok) throw new Error(`API error: ${res.status}`);
      const data = await res.json();
      const match = data.find(p => p.name.toLowerCase() === playerName.toLowerCase());
      if (match) {
        setPlayer(match);
      } else {
        // Player exists in credentials but not in API — show minimal profile
        setPlayer({ name: playerName, team: 'Pro Kabaddi League', position: 'Player', _noStats: true });
      }
    } catch (e) {
      setError('Failed to load player data. Check your connection and try again.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => { fetchPlayer(); }, []);

  if (loading) return (
    <div className="flex items-center justify-center h-full min-h-[400px]">
      <div className="w-8 h-8 border-4 border-primary border-t-transparent rounded-full animate-spin" />
    </div>
  );

  if (error) return (
    <div className="flex items-center justify-center h-full min-h-[400px]">
      <div className="silk-card rounded-2xl p-10 border border-red-500/20 text-center max-w-md w-full">
        <AlertCircle className="w-12 h-12 text-red-400 mx-auto mb-4" />
        <p className="text-white font-headline font-black uppercase tracking-tight text-base mb-2">Unable to Load Player Data</p>
        <p className="text-neutral-500 text-sm font-body mb-6">{error}</p>
        <button onClick={fetchPlayer} className="inline-flex items-center gap-2 px-6 py-3 bg-primary text-white font-black font-headline text-xs uppercase tracking-widest rounded-xl hover:brightness-110 transition-all">
          <RefreshCw className="w-4 h-4" /> Retry
        </button>
      </div>
    </div>
  );

  if (!player) return null;

  const posColor  = POS_COLORS[player.position] || 'text-primary';
  const posBg     = POS_BG[player.position]     || 'bg-primary/10 border-primary/30';
  const accentHex = POS_ACCENT[player.position] || '#6366f1';
  const hasStats  = !player._noStats && player.matches_played > 0;

  // ── Radar data ──
  const radarData = [
    { subject: 'Raid %',      A: player.successful_raid_pct || 0,                   fullMark: 100 },
    { subject: 'Tackle %',    A: player.tackle_success_rate || 0,                   fullMark: 100 },
    { subject: 'Pts/Match',   A: Math.min((player.points_per_match || 0) * 5, 100), fullMark: 100 },
    { subject: 'Super Raids', A: Math.min((player.super_raids || 0) * 6, 100),       fullMark: 100 },
    { subject: 'High 5s',     A: Math.min((player.high_5s || 0) * 10, 100),          fullMark: 100 },
    { subject: 'Matches',     A: Math.min((player.matches_played || 0) * 5, 100),    fullMark: 100 },
  ];

  // ── Raid breakdown bar chart ──
  const raidBreakdown = hasStats ? [
    { name: 'Successful', value: player.successful_raids || 0, fill: accentHex },
    { name: 'Unsuccessful', value: player.unsuccessful_raids || 0, fill: '#ef4444' },
    { name: 'Empty', value: player.empty_raids || 0, fill: '#404040' },
  ] : [];

  // ── Points breakdown pie ──
  const pointsPie = hasStats ? [
    { name: 'Raid Pts',   value: player.total_raid_points || 0,   fill: accentHex },
    { name: 'Tackle Pts', value: player.successful_tackles || 0,  fill: '#34d399' },
    { name: 'Bonus Pts',  value: (player.raid_bonus_points || 0) + (player.tackle_bonus_points || 0), fill: '#facc15' },
  ].filter(d => d.value > 0) : [];

  // ── Efficiency score bar ──
  const efficiencyData = hasStats ? [
    { name: 'Raider', score: player.raider_score || 0, fill: '#6366f1' },
    { name: 'Defender', score: player.defender_score || 0, fill: '#34d399' },
    { name: 'Overall', score: player.overall_score || 0, fill: accentHex },
  ] : [];

  const tooltipStyle = { backgroundColor: '#1a1919', borderColor: '#262626', color: '#fff', borderRadius: '8px', fontSize: 11 };

  return (
    <div className="space-y-6 animate-fade-up">

      {/* ══ PROFILE HEADER ══ */}
      <div className="silk-card rounded-2xl p-6 border border-white/5">
        <div className="flex items-start gap-5">
          <PlayerAvatar name={player.name} playerId={playerId} size="xl" editable={true} />

          <div className="flex-1 min-w-0">
            <div className="flex items-start justify-between gap-4 flex-wrap">
              <div>
                <span className={`inline-block text-[10px] font-black font-headline uppercase tracking-widest px-3 py-1 rounded-full border mb-2 ${posBg} ${posColor}`}>
                  {player.position}
                </span>
                <h1 className="text-3xl md:text-4xl font-black font-headline uppercase text-white tracking-tight leading-none">
                  {player.name}
                </h1>
                <p className="text-neutral-500 font-bold text-sm mt-1.5 flex items-center gap-3 flex-wrap">
                  <span>{player.team}</span>
                  {player.nationality && player.nationality !== '0' && (
                    <span className="text-neutral-600">· {player.nationality}</span>
                  )}
                  {player.age > 0 && <span className="text-neutral-600">· Age {player.age}</span>}
                  {player.height_cm > 0 && <span className="text-neutral-600">· {player.height_cm} cm</span>}
                  {player.weight_kg > 0 && <span className="text-neutral-600">· {player.weight_kg} kg</span>}
                </p>
              </div>
              {hasStats && (
                <div className="text-right shrink-0">
                  <p className="text-[9px] font-black font-headline uppercase tracking-widest text-neutral-500 mb-1">Overall Score</p>
                  <p className={`text-5xl font-black font-headline ${posColor}`}>{player.overall_score}</p>
                  <p className="text-[9px] text-neutral-600 font-body mt-0.5">Career Best: {player.career_best_points} pts</p>
                </div>
              )}
            </div>

            {/* Quick stats row */}
            {hasStats && (
              <div className="grid grid-cols-3 sm:grid-cols-6 gap-2 mt-4">
                {[
                  { label: 'Matches',    value: player.matches_played },
                  { label: 'Total Pts',  value: player.total_points },
                  { label: 'Pts/Match',  value: Number(player.points_per_match).toFixed(1) },
                  { label: 'Raid %',     value: `${Number(player.successful_raid_pct).toFixed(1)}%` },
                  { label: 'Tackle %',   value: `${Number(player.tackle_success_rate).toFixed(1)}%` },
                  { label: 'Not Out %',  value: `${Number(player.not_out_percentage).toFixed(1)}%` },
                ].map((s, i) => (
                  <div key={i} className="silk-inset rounded-xl p-2.5 text-center border border-white/5">
                    <p className="text-base font-black font-headline text-white leading-none">{s.value}</p>
                    <p className="text-[8px] text-neutral-500 font-bold uppercase tracking-widest mt-1">{s.label}</p>
                  </div>
                ))}
              </div>
            )}

            {!hasStats && (
              <div className="mt-3 px-4 py-3 bg-yellow-500/5 border border-yellow-500/20 rounded-xl">
                <p className="text-yellow-400/80 text-xs font-body">
                  No match stats on record yet. Historical data will appear here after your first PKL season.
                </p>
              </div>
            )}
          </div>
        </div>
      </div>

      {/* ══ STATS SECTIONS (only if has data) ══ */}
      {hasStats && (
        <>
          {/* ── Row 1: Radar + Score Breakdown ── */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {/* Radar */}
            <div className="silk-card rounded-2xl p-5 border border-white/5">
              <p className="text-[10px] font-black font-headline uppercase tracking-widest text-neutral-500 mb-3">Performance Radar</p>
              <div className="h-56">
                <ResponsiveContainer width="100%" height="100%">
                  <RadarChart data={radarData}>
                    <PolarGrid stroke="#262626" />
                    <PolarAngleAxis dataKey="subject" tick={{ fill: '#adaaaa', fontSize: 9, fontFamily: 'Space Grotesk' }} />
                    <PolarRadiusAxis tick={false} axisLine={false} />
                    <Radar dataKey="A" stroke={accentHex} fill={accentHex} fillOpacity={0.3} />
                    <Tooltip contentStyle={tooltipStyle} />
                  </RadarChart>
                </ResponsiveContainer>
              </div>
            </div>

            {/* Score bars */}
            <div className="silk-card rounded-2xl p-5 border border-white/5 space-y-3">
              <p className="text-[10px] font-black font-headline uppercase tracking-widest text-neutral-500 mb-3">Score Breakdown</p>
              <ScoreBar label="Raider Score"   value={player.raider_score}                   color="bg-primary" />
              <ScoreBar label="Defender Score" value={player.defender_score}                 color="bg-emerald-500" />
              <ScoreBar label="Super Raids"    value={Math.min(player.super_raids * 6, 100)} color="bg-yellow-500" />
              <ScoreBar label="High 5s"        value={Math.min(player.high_5s * 10, 100)}    color="bg-orange-500" />
              <ScoreBar label="Not Out %"      value={player.not_out_percentage}             color="bg-purple-500" />
            </div>
          </div>

          {/* ── Row 2: Raid Breakdown Bar + Points Pie ── */}
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
            {/* Raid breakdown */}
            <div className="silk-card rounded-2xl p-5 border border-white/5">
              <p className="text-[10px] font-black font-headline uppercase tracking-widest text-neutral-500 mb-1">Raid Breakdown (Career)</p>
              <p className="text-[9px] text-neutral-600 font-body mb-3">Total raids: {player.total_raids}</p>
              <div className="h-44">
                <ResponsiveContainer width="100%" height="100%">
                  <BarChart data={raidBreakdown} margin={{ top: 5, right: 10, left: -20, bottom: 5 }}>
                    <CartesianGrid strokeDasharray="3 3" stroke="#262626" vertical={false} />
                    <XAxis dataKey="name" tick={{ fill: '#adaaaa', fontSize: 10 }} axisLine={false} tickLine={false} />
                    <YAxis tick={{ fill: '#adaaaa', fontSize: 10 }} axisLine={false} tickLine={false} />
                    <Tooltip contentStyle={tooltipStyle} />
                    <Bar dataKey="value" radius={[4, 4, 0, 0]}>
                      {raidBreakdown.map((entry, i) => <Cell key={i} fill={entry.fill} />)}
                    </Bar>
                  </BarChart>
                </ResponsiveContainer>
              </div>
            </div>

            {/* Points pie */}
            <div className="silk-card rounded-2xl p-5 border border-white/5">
              <p className="text-[10px] font-black font-headline uppercase tracking-widest text-neutral-500 mb-1">Points Distribution</p>
              <p className="text-[9px] text-neutral-600 font-body mb-3">Total career points: {player.total_points}</p>
              {pointsPie.length > 0 ? (
                <div className="h-44 flex items-center">
                  <ResponsiveContainer width="60%" height="100%">
                    <PieChart>
                      <Pie data={pointsPie} dataKey="value" cx="50%" cy="50%" outerRadius={65} innerRadius={35}>
                        {pointsPie.map((entry, i) => <Cell key={i} fill={entry.fill} />)}
                      </Pie>
                      <Tooltip contentStyle={tooltipStyle} />
                    </PieChart>
                  </ResponsiveContainer>
                  <div className="flex-1 space-y-2">
                    {pointsPie.map((d, i) => (
                      <div key={i} className="flex items-center gap-2">
                        <div className="w-2.5 h-2.5 rounded-full flex-shrink-0" style={{ backgroundColor: d.fill }} />
                        <div>
                          <p className="text-[9px] font-black uppercase tracking-widest text-neutral-400">{d.name}</p>
                          <p className="text-sm font-black font-headline text-white">{d.value}</p>
                        </div>
                      </div>
                    ))}
                  </div>
                </div>
              ) : (
                <div className="h-44 flex items-center justify-center">
                  <p className="text-neutral-600 text-xs font-body">No points data</p>
                </div>
              )}
            </div>
          </div>

          {/* ── Row 3: Efficiency scores bar chart ── */}
          <div className="silk-card rounded-2xl p-5 border border-white/5">
            <p className="text-[10px] font-black font-headline uppercase tracking-widest text-neutral-500 mb-3">Composite Efficiency Scores (0–100)</p>
            <div className="h-36">
              <ResponsiveContainer width="100%" height="100%">
                <BarChart data={efficiencyData} layout="vertical" margin={{ top: 0, right: 20, left: 10, bottom: 0 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#262626" horizontal={false} />
                  <XAxis type="number" domain={[0, 100]} tick={{ fill: '#adaaaa', fontSize: 10 }} axisLine={false} tickLine={false} />
                  <YAxis type="category" dataKey="name" tick={{ fill: '#adaaaa', fontSize: 10 }} axisLine={false} tickLine={false} width={60} />
                  <Tooltip contentStyle={tooltipStyle} formatter={(v) => [`${v.toFixed(1)}`, 'Score']} />
                  <Bar dataKey="score" radius={[0, 4, 4, 0]}>
                    {efficiencyData.map((entry, i) => <Cell key={i} fill={entry.fill} />)}
                  </Bar>
                </BarChart>
              </ResponsiveContainer>
            </div>
          </div>

          {/* ── Row 4: Full career stats grid ── */}
          <div>
            <p className="text-[10px] font-black font-headline uppercase tracking-widest text-neutral-500 mb-3 px-1">Full Career Statistics</p>
            <div className="grid grid-cols-2 sm:grid-cols-3 md:grid-cols-4 lg:grid-cols-6 gap-3">
              {[
                { label: 'Matches',         value: player.matches_played,                              icon: Activity,    color: 'text-white' },
                { label: 'Total Points',    value: player.total_points,                                icon: Award,       color: 'text-primary' },
                { label: 'Career Best',     value: player.career_best_points,                          icon: TrendingUp,  color: 'text-yellow-400' },
                { label: 'Pts / Match',     value: Number(player.points_per_match).toFixed(1),         icon: Target,      color: 'text-primary' },
                { label: 'Total Raids',     value: player.total_raids,                                 icon: Zap,         color: 'text-primary' },
                { label: 'Succ. Raids',     value: player.successful_raids,                            icon: Zap,         color: 'text-emerald-400' },
                { label: 'Raid Touch Pts',  value: player.raid_touch_points,                           icon: Zap,         color: 'text-primary' },
                { label: 'Raid Bonus Pts',  value: player.raid_bonus_points,                           icon: Zap,         color: 'text-yellow-400' },
                { label: 'Super Raids',     value: player.super_raids,                                 icon: Zap,         color: 'text-yellow-400' },
                { label: 'Super 10s',       value: player.super_10s,                                   icon: Award,       color: 'text-yellow-400' },
                { label: 'Total Tackles',   value: player.total_tackles,                               icon: Shield,      color: 'text-emerald-400' },
                { label: 'Succ. Tackles',   value: player.successful_tackles,                          icon: Shield,      color: 'text-emerald-400' },
                { label: 'Tackle Bonus',    value: player.tackle_bonus_points,                         icon: Shield,      color: 'text-emerald-400' },
                { label: 'Super Tackles',   value: player.super_tackles,                               icon: Shield,      color: 'text-emerald-400' },
                { label: 'High 5s',         value: player.high_5s,                                     icon: Award,       color: 'text-orange-400' },
                { label: 'Raids / Match',   value: Number(player.raids_per_match).toFixed(1),          icon: Zap,         color: 'text-primary' },
                { label: 'Raid %',          value: `${Number(player.successful_raid_pct).toFixed(1)}%`,icon: Zap,         color: 'text-primary' },
                { label: 'Tackle %',        value: `${Number(player.tackle_success_rate).toFixed(1)}%`,icon: Shield,      color: 'text-emerald-400' },
                { label: 'Not Out %',       value: `${Number(player.not_out_percentage).toFixed(1)}%`, icon: Activity,    color: 'text-purple-400' },
                { label: 'Raider Score',    value: Number(player.raider_score).toFixed(1),             icon: Zap,         color: 'text-primary' },
                { label: 'Defender Score',  value: Number(player.defender_score).toFixed(1),           icon: Shield,      color: 'text-emerald-400' },
                { label: 'Overall Score',   value: Number(player.overall_score).toFixed(1),            icon: Award,       color: posColor },
              ].map((s, i) => (
                <StatCard key={i} label={s.label} value={s.value} icon={s.icon} color={s.color} />
              ))}
            </div>
          </div>
        </>
      )}
    </div>
  );
}
