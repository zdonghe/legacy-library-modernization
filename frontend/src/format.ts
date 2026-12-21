import type { RoleInfo } from './types';

/** Extracts Keycloak realm roles, memberId claim and display name from an OIDC profile. */
export function extractRoleInfo(profile: unknown): RoleInfo {
  const p = (profile ?? {}) as Record<string, unknown>;
  const realmAccess = (p.realm_access ?? {}) as Record<string, unknown>;
  const roles = Array.isArray(realmAccess.roles) ? realmAccess.roles.map(String) : [];
  const rawMemberId = p.memberId;
  let memberId: number | null = null;
  if (typeof rawMemberId === 'number' && Number.isFinite(rawMemberId)) {
    memberId = rawMemberId;
  } else if (typeof rawMemberId === 'string' && /^\d+$/.test(rawMemberId.trim())) {
    memberId = Number.parseInt(rawMemberId.trim(), 10);
  } else if (typeof p.preferred_username === 'string') {
    const match = /^member-(\d+)$/.exec(p.preferred_username);
    if (match) {
      memberId = Number.parseInt(match[1], 10);
    }
  }
  const displayName =
    (typeof p.name === 'string' && p.name) ||
    (typeof p.preferred_username === 'string' && p.preferred_username) ||
    'Library user';
  return {
    roles,
    isLibrarian: roles.includes('LIBRARIAN'),
    isMember: roles.includes('MEMBER'),
    memberId,
    displayName,
  };
}

/** Formats integer cents as CAD currency text. */
export function formatCad(cents: number): string {
  const sign = cents < 0 ? '-' : '';
  const abs = Math.abs(Math.trunc(cents));
  const dollars = Math.floor(abs / 100);
  const remainder = String(abs % 100).padStart(2, '0');
  return `${sign}CA$${dollars.toLocaleString('en-CA')}.${remainder}`;
}

export function formatDateTime(iso: string): string {
  const parsed = new Date(iso);
  if (Number.isNaN(parsed.getTime())) {
    return iso;
  }
  return parsed.toLocaleString('en-CA', {
    year: 'numeric',
    month: 'short',
    day: 'numeric',
    hour: '2-digit',
    minute: '2-digit',
  });
}

export type TabId = 'catalog' | 'circulation' | 'overdue-fines' | 'my-loans' | 'my-fines' | 'notifications' | 'ai-assistant';

export interface NavItem {
  id: TabId;
  label: string;
}

export function navItemsFor(role: RoleInfo): NavItem[] {
  if (role.isLibrarian) {
    return [
      { id: 'catalog', label: 'Catalog' },
      { id: 'circulation', label: 'Circulation Desk' },
      { id: 'overdue-fines', label: 'Overdue & Fines' },
      { id: 'notifications', label: 'Notifications' },
      { id: 'ai-assistant', label: 'AI Assistant' },
    ];
  }
  if (role.isMember) {
    return [
      { id: 'catalog', label: 'Catalog' },
      { id: 'my-loans', label: 'My Loans' },
      { id: 'my-fines', label: 'My Fines' },
      { id: 'notifications', label: 'Notifications' },
    ];
  }
  return [{ id: 'catalog', label: 'Catalog' }];
}
