import type { ReactNode } from 'react';
import type { NavItem, TabId } from '../format';
import type { RoleInfo } from '../types';

interface LayoutProps {
  roleInfo: RoleInfo;
  items: NavItem[];
  activeTab: TabId;
  onTab: (tab: TabId) => void;
  onSignOut: () => void;
  children: ReactNode;
}

export function Layout({ roleInfo, items, activeTab, onTab, onSignOut, children }: LayoutProps) {
  const roleLabel = roleInfo.isLibrarian ? 'Librarian' : roleInfo.isMember ? 'Member' : 'Guest';
  return (
    <div className="app-shell">
      <a className="skip-link" href="#main-content">
        Skip to main content
      </a>
      <header className="topbar">
        <div className="topbar-brand">
          <span className="brand-mark" aria-hidden="true">
            FU
          </span>
          <div>
            <p className="brand-kicker">Fictional University Library</p>
            <h1 className="brand-title">Modernization Portal</h1>
          </div>
        </div>
        <div className="topbar-user">
          <span className="role-badge">{roleLabel}</span>
          <span className="user-name">{roleInfo.displayName}</span>
          <button type="button" className="button button-secondary button-small" onClick={onSignOut}>
            Sign out
          </button>
        </div>
      </header>
      <nav className="main-nav" aria-label="Primary">
        <ul>
          {items.map((item) => (
            <li key={item.id}>
              <button
                type="button"
                className={activeTab === item.id ? 'nav-button nav-button-active' : 'nav-button'}
                aria-current={activeTab === item.id ? 'page' : undefined}
                onClick={() => onTab(item.id)}
              >
                {item.label}
              </button>
            </li>
          ))}
        </ul>
      </nav>
      <main id="main-content" className="main-content" tabIndex={-1}>
        {children}
      </main>
      <footer className="footer">
        <p>
          Solo self-authored proof-of-concept · Fictional client and fictional seed data · Not affiliated with IBM or
          Victoria University.
        </p>
      </footer>
    </div>
  );
}
