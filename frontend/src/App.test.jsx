// Tests for App.jsx routing — checks redirects for unauthenticated users,
// cross-role access, and catch-all routes.
import React from 'react';
import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { vi, describe, it, expect, beforeEach, afterEach } from 'vitest';

// ── Mock heavy page components ──────────────────────────────────────────────
vi.mock('./pages/Login', () => ({ default: () => <div data-testid="login-page" /> }));
vi.mock('./pages/PlayerDashboard', () => ({ default: () => <div data-testid="player-dashboard" /> }));
vi.mock('./pages/CoachDashboard', () => ({ default: () => <div data-testid="coach-dashboard" /> }));
vi.mock('./components/Layout', async () => {
  const { Outlet } = await import('react-router-dom');
  return { default: () => <div data-testid="layout"><Outlet /></div> };
});

// ── Mock BrowserRouter → MemoryRouter so we control the initial URL ─────────
// We capture the `initialEntries` prop via a module-level variable set before
// each test render.
let memoryInitialEntries = ['/'];

vi.mock('react-router-dom', async (importOriginal) => {
  const actual = await importOriginal();
  return {
    ...actual,
    BrowserRouter: ({ children }) => (
      <actual.MemoryRouter initialEntries={memoryInitialEntries}>
        {children}
      </actual.MemoryRouter>
    ),
  };
});

// ── Import App AFTER mocks are set up ───────────────────────────────────────
const { default: App } = await import('./App.jsx');

// ── Helpers ──────────────────────────────────────────────────────────────────
function setUser(user) {
  localStorage.setItem('pkl_user', JSON.stringify(user));
}

function clearUser() {
  localStorage.removeItem('pkl_user');
}

function renderAt(path) {
  memoryInitialEntries = [path];
  return render(<App />);
}

// ── Tests ────────────────────────────────────────────────────────────────────
describe('App routing', () => {
  afterEach(() => {
    clearUser();
    vi.restoreAllMocks();
  });

  // 7.3 — Unauthenticated access redirects to /login
  describe('unauthenticated access', () => {
    beforeEach(() => clearUser());

    it('redirects /player to /login when not authenticated', () => {
      renderAt('/player');
      expect(screen.getByTestId('login-page')).toBeInTheDocument();
    });

    it('redirects /coach to /login when not authenticated', () => {
      renderAt('/coach');
      expect(screen.getByTestId('login-page')).toBeInTheDocument();
    });
  });

  // 7.4 — Cross-role access redirects to own dashboard
  describe('cross-role access', () => {
    it('redirects player accessing /coach to /player', () => {
      setUser({ role: 'player', player_id: 'p1' });
      renderAt('/coach');
      expect(screen.getByTestId('player-dashboard')).toBeInTheDocument();
    });

    it('redirects coach accessing /player to /coach', () => {
      setUser({ role: 'coach', team_id: 't1' });
      renderAt('/player');
      expect(screen.getByTestId('coach-dashboard')).toBeInTheDocument();
    });
  });

  // 7.5 — Catch-all unknown routes
  describe('catch-all / unknown routes', () => {
    it('redirects authenticated player on unknown route to /player', () => {
      setUser({ role: 'player', player_id: 'p1' });
      renderAt('/some/unknown/path');
      expect(screen.getByTestId('player-dashboard')).toBeInTheDocument();
    });

    it('redirects authenticated coach on unknown route to /coach', () => {
      setUser({ role: 'coach', team_id: 't1' });
      renderAt('/some/unknown/path');
      expect(screen.getByTestId('coach-dashboard')).toBeInTheDocument();
    });

    it('redirects unauthenticated user on unknown route to /login', () => {
      clearUser();
      renderAt('/some/unknown/path');
      expect(screen.getByTestId('login-page')).toBeInTheDocument();
    });
  });
});
