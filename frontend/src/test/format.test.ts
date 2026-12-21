import { describe, expect, it } from 'vitest';
import { extractRoleInfo, formatCad, formatDateTime, navItemsFor } from '../format';

describe('format helpers', () => {
  it('extracts librarian role info from Keycloak profile', () => {
    const info = extractRoleInfo({
      preferred_username: 'librarian-001',
      name: 'Fictional Librarian',
      realm_access: { roles: ['LIBRARIAN'] },
    });
    expect(info.isLibrarian).toBe(true);
    expect(info.isMember).toBe(false);
    expect(info.memberId).toBeNull();
    expect(info.displayName).toBe('Fictional Librarian');
    expect(navItemsFor(info).map((item) => item.id)).toEqual([
      'catalog', 'circulation', 'overdue-fines', 'notifications', 'ai-assistant',
    ]);
  });

  it('extracts member identity from memberId claim or username fallback', () => {
    const fromClaim = extractRoleInfo({
      preferred_username: 'member-007',
      realm_access: { roles: ['MEMBER'] },
      memberId: '7',
    });
    expect(fromClaim.memberId).toBe(7);
    expect(fromClaim.isMember).toBe(true);
    expect(navItemsFor(fromClaim).map((item) => item.id)).toEqual(['catalog', 'my-loans', 'my-fines', 'notifications']);

    const fromUsername = extractRoleInfo({
      preferred_username: 'member-012',
      realm_access: { roles: ['MEMBER'] },
    });
    expect(fromUsername.memberId).toBe(12);
  });

  it('handles missing or empty profile safely', () => {
    const info = extractRoleInfo(undefined);
    expect(info.roles).toEqual([]);
    expect(info.isLibrarian).toBe(false);
    expect(info.memberId).toBeNull();
    expect(info.displayName).toBe('Library user');
    expect(navItemsFor(info)).toEqual([{ id: 'catalog', label: 'Catalog' }]);
  });

  it('formats integer cents as CAD amounts', () => {
    expect(formatCad(0)).toBe('CA$0.00');
    expect(formatCad(50)).toBe('CA$0.50');
    expect(formatCad(700)).toBe('CA$7.00');
    expect(formatCad(2000)).toBe('CA$20.00');
    expect(formatCad(123456)).toBe('CA$1,234.56');
  });

  it('formats valid timestamps and keeps invalid ones unchanged', () => {
    expect(formatDateTime('not-a-date')).toBe('not-a-date');
    expect(formatDateTime('2020-03-15T12:00:00Z')).toMatch(/2020/);
  });
});
