import { useEffect, useState } from 'react';
import { AuthProvider, useAuth } from 'react-oidc-context';
import { extractRoleInfo, navItemsFor, type TabId } from './format';
import { initTelemetry } from './telemetry';
import { Layout } from './components/Layout';
import { Landing } from './views/Landing';
import { CatalogView } from './views/CatalogView';
import { CirculationView } from './views/CirculationView';
import { MemberLoansView } from './views/MemberLoansView';
import { OverdueFinesView } from './views/OverdueFinesView';
import { MemberFinesView } from './views/MemberFinesView';
import { NotificationsView } from './views/NotificationsView';
import { AiAssistantView } from './views/AiAssistantView';

const origin = typeof window !== 'undefined' ? window.location.origin : 'http://localhost:5173';

export const oidcConfig = {
  authority: (import.meta.env.VITE_OIDC_AUTHORITY as string | undefined) || 'http://localhost:8090/realms/library',
  client_id: (import.meta.env.VITE_OIDC_CLIENT_ID as string | undefined) || 'library-web',
  redirect_uri: (import.meta.env.VITE_OIDC_REDIRECT_URI as string | undefined) || `${origin}/`,
  post_logout_redirect_uri:
    (import.meta.env.VITE_OIDC_POST_LOGOUT_REDIRECT_URI as string | undefined) || `${origin}/`,
  response_type: 'code',
  scope: 'openid profile',
  automaticSilentRenew: false,
  onSigninCallback: () => {
    window.history.replaceState({}, document.title, window.location.pathname);
  },
};

function AuthenticatedApp() {
  const auth = useAuth();
  const [activeTab, setActiveTab] = useState<TabId>('catalog');

  useEffect(() => {
    void initTelemetry();
  }, []);

  if (auth.isLoading) {
    return (
      <div className="centered-screen">
        <p role="status" className="loading-text">
          Checking your library session…
        </p>
      </div>
    );
  }

  if (auth.error) {
    return (
      <div className="centered-screen">
        <div className="card narrow-card" role="alert">
          <h1>Sign-in problem</h1>
          <p>{auth.error.message}</p>
          <button type="button" className="button button-primary" onClick={() => void auth.signinRedirect()}>
            Try sign in again
          </button>
        </div>
      </div>
    );
  }

  if (!auth.isAuthenticated || !auth.user) {
    return <Landing onSignIn={() => void auth.signinRedirect()} />;
  }

  const roleInfo = extractRoleInfo(auth.user.profile);
  const items = navItemsFor(roleInfo);
  const allowedTab = items.some((item) => item.id === activeTab) ? activeTab : items[0].id;
  const token = auth.user.access_token;

  return (
    <Layout
      roleInfo={roleInfo}
      items={items}
      activeTab={allowedTab}
      onTab={setActiveTab}
      onSignOut={() => void auth.signoutRedirect()}
    >
      {allowedTab === 'catalog' && <CatalogView token={token} isLibrarian={roleInfo.isLibrarian} />}
      {allowedTab === 'circulation' && roleInfo.isLibrarian && <CirculationView token={token} />}
      {allowedTab === 'overdue-fines' && roleInfo.isLibrarian && <OverdueFinesView token={token} />}
      {allowedTab === 'my-loans' && <MemberLoansView token={token} memberId={roleInfo.memberId} />}
      {allowedTab === 'my-fines' && <MemberFinesView token={token} />}
      {allowedTab === 'notifications' && (
        <NotificationsView token={token} isLibrarian={roleInfo.isLibrarian} memberId={roleInfo.memberId} />
      )}
      {allowedTab === 'ai-assistant' && roleInfo.isLibrarian && <AiAssistantView token={token} />}
    </Layout>
  );
}

export default function App() {
  return (
    <AuthProvider {...oidcConfig}>
      <AuthenticatedApp />
    </AuthProvider>
  );
}
