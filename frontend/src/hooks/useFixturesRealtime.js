import { useEffect, useRef } from 'react';
import { supabase } from '../lib/supabase';

/**
 * Subscribes to real-time changes on the fixtures table (is_completed = false).
 * Calls onUpdate(newRow) whenever a fixture is inserted or updated.
 * Automatically unsubscribes on unmount.
 *
 * @param {function} onUpdate - callback receiving the updated fixture row
 */
export function useFixturesRealtime(onUpdate) {
  const callbackRef = useRef(onUpdate);
  callbackRef.current = onUpdate;

  useEffect(() => {
    const channel = supabase
      .channel('fixtures-live')
      .on(
        'postgres_changes',
        {
          event: '*',
          schema: 'public',
          table: 'fixtures',
          filter: 'is_completed=eq.false',
        },
        (payload) => {
          if (payload.new) {
            callbackRef.current(payload.new);
          }
        }
      )
      .subscribe((status) => {
        if (status === 'CHANNEL_ERROR') {
          console.warn('[useFixturesRealtime] Channel error — will retry automatically');
        }
      });

    return () => {
      supabase.removeChannel(channel);
    };
  }, []);
}
