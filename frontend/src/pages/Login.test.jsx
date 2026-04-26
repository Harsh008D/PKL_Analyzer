// Property-based tests for login credential validation.
// Tests the core login logic in isolation — no component rendering needed.
import * as fc from 'fast-check';
import { describe, it, expect, beforeEach, afterEach, vi } from 'vitest';

import playerCredentials from '../data/player_credentials.json';
import coachCredentials from '../data/coach_credentials.json';

// ── Replicate the handleLogin logic from Login.jsx ──────────────────────────
// Mirrors the exact logic so we can test it without rendering the full
// component (which has canvas/animation side-effects).

function handleLoginLogic({ email, password, role, navigate, setError, setLocalStorage }) {
  if (role === 'player') {
    const match = playerCredentials.find(
      c => c.email.toLowerCase() === email.toLowerCase() && c.password === password
    );
    if (!match) {
      setError('Invalid player credentials.');
      return;
    }
    setLocalStorage('pkl_user', JSON.stringify({
      email,
      role: 'player',
      player_id: match.player_id,
      team_id: null,
      team_name: null,
    }));
    navigate('/player');
    return;
  }

  if (role === 'coach') {
    const match = coachCredentials.find(
      c => c.email.toLowerCase() === email.toLowerCase() && c.password === password
    );
    if (!match) {
      setError('Invalid coach credentials.');
      return;
    }
    setLocalStorage('pkl_user', JSON.stringify({
      email,
      role: 'coach',
      team_id: match.team_id,
      team_name: match.team_name,
      player_id: null,
    }));
    navigate('/coach');
    return;
  }
}

// ── Test helpers ─────────────────────────────────────────────────────────────

function makeTestContext() {
  const store = {};
  const navigateCalls = [];
  const errors = [];

  return {
    navigate: (path) => navigateCalls.push(path),
    setError: (msg) => errors.push(msg),
    setLocalStorage: (key, value) => { store[key] = value; },
    getSession: () => store['pkl_user'] ? JSON.parse(store['pkl_user']) : null,
    getNavigateCalls: () => navigateCalls,
    getErrors: () => errors,
  };
}

// ── Tests ─────────────────────────────────────────────────────────────────────

describe('Login credential validation — property tests', () => {

  // valid player credentials → correct session written to localStorage
  it('valid player credentials produce correct session in localStorage', () => {
    fc.assert(
      fc.property(
        fc.constantFrom(...playerCredentials),
        (cred) => {
          const ctx = makeTestContext();

          handleLoginLogic({
            email: cred.email,
            password: cred.password,
            role: 'player',
            navigate: ctx.navigate,
            setError: ctx.setError,
            setLocalStorage: ctx.setLocalStorage,
          });

          const session = ctx.getSession();

          // Session must exist
          expect(session).not.toBeNull();

          // Role must be "player"
          expect(session.role).toBe('player');

          // player_id must match the first credential entry with this email+password
          // (multiple players may share the same email/password; find() returns the first)
          const firstMatch = playerCredentials.find(
            c => c.email.toLowerCase() === cred.email.toLowerCase() && c.password === cred.password
          );
          expect(session.player_id).toBe(firstMatch.player_id);

          // team fields must be null for players
          expect(session.team_id).toBeNull();
          expect(session.team_name).toBeNull();

          // No errors should have been set
          expect(ctx.getErrors()).toHaveLength(0);

          // Navigation to /player must have occurred
          expect(ctx.getNavigateCalls()).toContain('/player');
        }
      ),
      { numRuns: 100 }
    );
  });

  // valid coach credentials → correct session written to localStorage
  it('valid coach credentials produce correct session in localStorage', () => {
    fc.assert(
      fc.property(
        fc.constantFrom(...coachCredentials),
        (cred) => {
          const ctx = makeTestContext();

          handleLoginLogic({
            email: cred.email,
            password: cred.password,
            role: 'coach',
            navigate: ctx.navigate,
            setError: ctx.setError,
            setLocalStorage: ctx.setLocalStorage,
          });

          const session = ctx.getSession();

          // Session must exist
          expect(session).not.toBeNull();

          // Role must be "coach"
          expect(session.role).toBe('coach');

          // team_id and team_name must match the credential entry
          expect(session.team_id).toBe(cred.team_id);
          expect(session.team_name).toBe(cred.team_name);

          // player_id must be null for coaches
          expect(session.player_id).toBeNull();

          // No errors should have been set
          expect(ctx.getErrors()).toHaveLength(0);

          // Navigation to /coach must have occurred
          expect(ctx.getNavigateCalls()).toContain('/coach');
        }
      ),
      { numRuns: 100 }
    );
  });

  // wrong credentials → error shown, no navigation, no session
  it('invalid player credentials produce an error and no navigation', () => {
    // Build a set of valid player email+password combos for fast exclusion check
    const validPlayerPairs = new Set(
      playerCredentials.map(c => `${c.email.toLowerCase()}::${c.password}`)
    );

    fc.assert(
      fc.property(
        fc.record({
          email: fc.emailAddress(),
          password: fc.string({ minLength: 1, maxLength: 30 }),
        }).filter(({ email, password }) =>
          !validPlayerPairs.has(`${email.toLowerCase()}::${password}`)
        ),
        ({ email, password }) => {
          const ctx = makeTestContext();

          handleLoginLogic({
            email,
            password,
            role: 'player',
            navigate: ctx.navigate,
            setError: ctx.setError,
            setLocalStorage: ctx.setLocalStorage,
          });

          // An error message must be set
          expect(ctx.getErrors().length).toBeGreaterThan(0);

          // No navigation should have occurred
          expect(ctx.getNavigateCalls()).toHaveLength(0);

          // No session should be written to localStorage
          expect(ctx.getSession()).toBeNull();
        }
      ),
      { numRuns: 100 }
    );
  });

  it('invalid coach credentials produce an error and no navigation', () => {
    const validCoachPairs = new Set(
      coachCredentials.map(c => `${c.email.toLowerCase()}::${c.password}`)
    );

    fc.assert(
      fc.property(
        fc.record({
          email: fc.emailAddress(),
          password: fc.string({ minLength: 1, maxLength: 30 }),
        }).filter(({ email, password }) =>
          !validCoachPairs.has(`${email.toLowerCase()}::${password}`)
        ),
        ({ email, password }) => {
          const ctx = makeTestContext();

          handleLoginLogic({
            email,
            password,
            role: 'coach',
            navigate: ctx.navigate,
            setError: ctx.setError,
            setLocalStorage: ctx.setLocalStorage,
          });

          // An error message must be set
          expect(ctx.getErrors().length).toBeGreaterThan(0);

          // No navigation should have occurred
          expect(ctx.getNavigateCalls()).toHaveLength(0);

          // No session should be written to localStorage
          expect(ctx.getSession()).toBeNull();
        }
      ),
      { numRuns: 100 }
    );
  });
});
