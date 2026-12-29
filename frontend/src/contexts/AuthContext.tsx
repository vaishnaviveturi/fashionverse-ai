import React, { createContext, useContext, useEffect, useState } from "react";
import { apiFetch, getToken, setToken } from "../lib/api";
import { UserSummary } from "../types";

interface AuthContextValue {
  user: UserSummary | null;
  authReady: boolean;
  setAuthenticatedUser: (user: UserSummary, token?: string) => void;
  refreshUser: () => Promise<UserSummary | null>;
  signOut: () => void;
}

const AuthContext = createContext<AuthContextValue | null>(null);

export const AuthProvider: React.FC<{ children: React.ReactNode }> = ({ children }) => {
  const [user, setUser] = useState<UserSummary | null>(null);
  const [authReady, setAuthReady] = useState(false);

  const refreshUser = async (): Promise<UserSummary | null> => {
    if (!getToken()) {
      setUser(null);
      setAuthReady(true);
      return null;
    }
    try {
      const me = await apiFetch<UserSummary>("/auth/me");
      setUser(me);
      setAuthReady(true);
      return me;
    } catch {
      setToken(null);
      setUser(null);
      setAuthReady(true);
      return null;
    }
  };

  useEffect(() => {
    void refreshUser();
  }, []);

  const setAuthenticatedUser = (nextUser: UserSummary, token?: string) => {
    if (token) setToken(token);
    setUser(nextUser);
  };

  const signOut = () => {
    setToken(null);
    setUser(null);
  };

  return (
    <AuthContext.Provider value={{ user, authReady, setAuthenticatedUser, refreshUser, signOut }}>
      {children}
    </AuthContext.Provider>
  );
};

export function useAuth(): AuthContextValue {
  const ctx = useContext(AuthContext);
  if (!ctx) throw new Error("useAuth must be used inside AuthProvider");
  return ctx;
}
