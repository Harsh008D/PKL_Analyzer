import React from 'react';
import { Navigate } from 'react-router-dom';
import { useAuth } from '../hooks/useAuth';

/**
 * Wraps a route and enforces authentication + role matching.
 * Supports both Supabase Auth sessions and localStorage fallback (pre-migration).
 */
export default function ProtectedRoute({ allowedRole, children }) {
  const { session, loading, role: supabaseRole } = useAuth();

  // Fallback: check localStorage for pre-migration users
  const localUser = (() => {
    try { return JSON.parse(localStorage.getItem('pkl_user') || 'null'); }
    catch { return null; }
  })();

  if (loading) {
    return (
      <div className="flex items-center justify-center min-h-screen bg-[#07070f]">
        <div className="w-8 h-8 border-4 border-primary border-t-transparent rounded-full animate-spin" />
      </div>
    );
  }

  // Determine effective role — Supabase session takes priority
  const role = supabaseRole ?? localUser?.role ?? null;
  const isAuthenticated = !!session || !!localUser;

  if (!isAuthenticated) {
    return <Navigate to="/login" replace />;
  }

  if (allowedRole && role !== allowedRole) {
    return <Navigate to={role === 'coach' ? '/coach' : '/player'} replace />;
  }

  return children;
}
