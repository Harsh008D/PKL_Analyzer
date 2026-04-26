import React from 'react';
import { BrowserRouter, Routes, Route, Navigate } from 'react-router-dom';
import Layout from './components/Layout';
import Login from './pages/Login';
import CoachDashboard from './pages/CoachDashboard';
import PlayerDashboard from './pages/PlayerDashboard';
import ProtectedRoute from './components/ProtectedRoute';
import { useAuth } from './hooks/useAuth';

function LoginRoute() {
  const { session, loading, role: supabaseRole } = useAuth();
  const localUser = (() => {
    try { return JSON.parse(localStorage.getItem('pkl_user') || 'null'); }
    catch { return null; }
  })();

  if (loading) return (
    <div className="flex items-center justify-center min-h-screen bg-[#07070f]">
      <div className="w-8 h-8 border-4 border-primary border-t-transparent rounded-full animate-spin" />
    </div>
  );

  const role = supabaseRole ?? localUser?.role ?? null;
  const isAuthenticated = !!session || !!localUser;

  if (isAuthenticated) return <Navigate to={role === 'coach' ? '/coach' : '/player'} replace />;
  return <Login />;
}

function CatchAll() {
  const { session, loading, role: supabaseRole } = useAuth();
  const localUser = (() => {
    try { return JSON.parse(localStorage.getItem('pkl_user') || 'null'); }
    catch { return null; }
  })();

  if (loading) return null;

  const role = supabaseRole ?? localUser?.role ?? null;
  const isAuthenticated = !!session || !!localUser;

  if (!isAuthenticated) return <Navigate to="/login" replace />;
  return <Navigate to={role === 'coach' ? '/coach' : '/player'} replace />;
}

export default function App() {
  return (
    <BrowserRouter>
      <Routes>
        <Route path="/login" element={<LoginRoute />} />

        <Route
          path="/player"
          element={
            <ProtectedRoute allowedRole="player">
              <Layout />
            </ProtectedRoute>
          }
        >
          <Route index element={<PlayerDashboard />} />
        </Route>

        <Route
          path="/coach"
          element={
            <ProtectedRoute allowedRole="coach">
              <Layout />
            </ProtectedRoute>
          }
        >
          <Route index element={<CoachDashboard />} />
        </Route>

        <Route path="*" element={<CatchAll />} />
      </Routes>
    </BrowserRouter>
  );
}
