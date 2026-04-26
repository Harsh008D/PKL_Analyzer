import { useState, useEffect } from 'react';
import { supabase } from '../lib/supabase';

/**
 * Centralised Supabase auth hook.
 * Returns session, loading state, and user metadata (role, playerId, teamId).
 */
export function useAuth() {
  const [session, setSession] = useState(null);
  const [loading, setLoading] = useState(true);

  useEffect(() => {
    // Get initial session
    supabase.auth.getSession().then(({ data: { session } }) => {
      setSession(session);
      setLoading(false);
    });

    // Listen for auth state changes (login, logout, token refresh)
    const { data: { subscription } } = supabase.auth.onAuthStateChange((_event, session) => {
      setSession(session);
      setLoading(false);
    });

    return () => subscription.unsubscribe();
  }, []);

  const meta     = session?.user?.user_metadata ?? {};
  const role     = meta.role     ?? null;
  const playerId = meta.player_id ?? null;
  const teamId   = meta.team_id   ?? null;
  const teamName = meta.team_name  ?? null;

  const signOut = async () => {
    await supabase.auth.signOut();
  };

  return { session, loading, role, playerId, teamId, teamName, signOut };
}
