import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { apiFetch, clearTokens, getAccessToken, setTokens } from "./api";

export interface DynamicModule {
  id: number;
  code: string;
  name: string;
  description?: string;
  icon: string;
  route_path: string;
  parent_module_id: number | null;
  nav_order: number;
  is_enabled: boolean;
  is_custom: boolean;
  settings_json: Record<string, any>;
  functions: Array<{
    id: number;
    code: string;
    name: string;
    action_code: string;
    granted_actions: string[];
  }>;
}

export interface UserProfile {
  id: number;
  username: string;
  email: string;
  full_name: string;
  is_active: boolean;
  is_superuser: boolean;
  branch_name?: string;
  roles: Array<{ id: number; code: string; name: string }>;
  assigned_godowns: Array<{ id: number; name: string; code: string }>;
  godown_restricted: boolean;
  modules: DynamicModule[];
  permissions: Record<string, Record<string, string[]>>;
}

interface AuthContextType {
  user: UserProfile | null;
  loading: boolean;
  companyId: number;
  setCompanyId: (id: number) => void;
  financialYearId: number;
  setFinancialYearId: (id: number) => void;
  login: (username: string, password: string) => Promise<void>;
  logout: () => Promise<void>;
  refreshProfile: () => Promise<void>;
  hasModule: (moduleCode: string) => boolean;
  hasPermission: (moduleCode: string, action: string) => boolean;
}

const AuthContext = createContext<AuthContextType | null>(null);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<UserProfile | null>(null);
  const [loading, setLoading] = useState(true);
  const [companyId, setCompanyId] = useState<number>(1);
  const [financialYearId, setFinancialYearId] = useState<number>(1);

  const refreshProfile = useCallback(async () => {
    const token = getAccessToken();
    if (!token) {
      setUser(null);
      setLoading(false);
      return;
    }
    try {
      const me = await apiFetch<UserProfile>("/api/auth/me");
      setUser(me);
    } catch {
      clearTokens();
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    refreshProfile();
  }, [refreshProfile]);

  const login = async (username: string, password: string) => {
    const data = await apiFetch<{ access_token: string; refresh_token: string; user: UserProfile }>(
      "/api/auth/login",
      {
        method: "POST",
        body: JSON.stringify({ username, password }),
      }
    );
    setTokens(data.access_token, data.refresh_token);
    setUser(data.user);
  };

  const logout = async () => {
    try {
      const rt = localStorage.getItem("refresh_token");
      await apiFetch("/api/auth/logout", {
        method: "POST",
        body: JSON.stringify(rt ? { refresh_token: rt } : {}),
      });
    } catch {
      // ignore
    }
    clearTokens();
    setUser(null);
  };

  const hasModule = useCallback(
    (moduleCode: string) => {
      if (!user) return false;
      return user.modules.some((m) => m.code === moduleCode && m.is_enabled);
    },
    [user]
  );

  const hasPermission = useCallback(
    (moduleCode: string, action: string) => {
      if (!user) return false;
      if (user.is_superuser && hasModule(moduleCode)) return true;
      const modPerms = user.permissions[moduleCode];
      if (!modPerms) return false;
      return Object.values(modPerms).some((actions) => actions.includes(action));
    },
    [user, hasModule]
  );

  return (
    <AuthContext.Provider
      value={{
        user,
        loading,
        companyId,
        setCompanyId,
        financialYearId,
        setFinancialYearId,
        login,
        logout,
        refreshProfile,
        hasModule,
        hasPermission,
      }}
    >
      {children}
    </AuthContext.Provider>
  );
}

export function useAuth() {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
