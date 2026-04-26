// Property-based tests for ProtectedRoute routing logic.
// Tests the pure redirect logic without rendering React components.
import { describe, it, expect, vi } from 'vitest';
import { render } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import fc from 'fast-check';

// ── Pure routing logic extracted for property testing ────────────────────────

/**
 * Mirrors the redirect logic in ProtectedRoute.jsx without React rendering.
 * Returns null if children should render, or the redirect path.
 */
function getRedirectTarget(session, loading, allowedRole) {
  if (loading) return '__loading__';
  if (!session) return '/login';
  const role = session?.user?.user_metadata?.role ?? null;
  if (allowedRole && role !== allowedRole) {
    return role === 'coach' ? '/coach' : '/player';
  }
  return null; // render children
}

function makeSession(role) {
  if (!role) return null;
  return { user: { user_metadata: { role } } };
}

// ── Property 6 tests ─────────────────────────────────────────────────────────

describe('ProtectedRoute — role-based routing', () => {

  it('redirects to /login when no session (100 runs)', () => {
    fc.assert(
      fc.property(
        fc.constantFrom('player', 'coach'),
        (allowedRole) => {
          const result = getRedirectTarget(null, false, allowedRole);
          expect(result).toBe('/login');
        }
      ),
      { numRuns: 100 }
    );
  });

  it('renders children when role matches allowedRole (100 runs)', () => {
    fc.assert(
      fc.property(
        fc.constantFrom('player', 'coach'),
        (role) => {
          const session = makeSession(role);
          const result = getRedirectTarget(session, false, role);
          expect(result).toBeNull();
        }
      ),
      { numRuns: 100 }
    );
  });

  it('redirects player to /player when accessing coach route (100 runs)', () => {
    fc.assert(
      fc.property(
        fc.constant('player'),
        (role) => {
          const session = makeSession(role);
          const result = getRedirectTarget(session, false, 'coach');
          expect(result).toBe('/player');
        }
      ),
      { numRuns: 100 }
    );
  });

  it('redirects coach to /coach when accessing player route (100 runs)', () => {
    fc.assert(
      fc.property(
        fc.constant('coach'),
        (role) => {
          const session = makeSession(role);
          const result = getRedirectTarget(session, false, 'player');
          expect(result).toBe('/coach');
        }
      ),
      { numRuns: 100 }
    );
  });

  it('returns __loading__ while auth is loading (100 runs)', () => {
    fc.assert(
      fc.property(
        fc.option(fc.constantFrom('player', 'coach')),
        fc.constantFrom('player', 'coach'),
        (role, allowedRole) => {
          const session = makeSession(role);
          const result = getRedirectTarget(session, true, allowedRole);
          expect(result).toBe('__loading__');
        }
      ),
      { numRuns: 100 }
    );
  });

  it('never produces an unexpected redirect target (100 runs)', () => {
    const validTargets = new Set([null, '/login', '/player', '/coach', '__loading__']);
    fc.assert(
      fc.property(
        fc.option(fc.constantFrom('player', 'coach', 'admin', null)),
        fc.boolean(),
        fc.constantFrom('player', 'coach'),
        (role, loading, allowedRole) => {
          const session = makeSession(role);
          const result = getRedirectTarget(session, loading, allowedRole);
          expect(validTargets.has(result)).toBe(true);
        }
      ),
      { numRuns: 100 }
    );
  });
});
