import React, { createContext, useCallback, useContext, useEffect, useState } from "react";
import { apiRequest, AuthResponse, UserPublic } from "../api/client";

interface AuthContextValue {
  user: UserPublic | null;
  loading: boolean;
  refreshUser: () => Promise<void>;
  loginComplainant: (email: string, password: string) => Promise<UserPublic>;
  registerComplainant: (payload: {
    full_name: string;
    email: string;
    phone_number: string;
    password: string;
  }) => Promise<UserPublic>;
  loginPolice: (email: string, password: string) => Promise<UserPublic>;
  logout: () => Promise<void>;
}

const AuthContext = createContext<AuthContextValue | undefined>(undefined);

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const [user, setUser] = useState<UserPublic | null>(null);
  const [loading, setLoading] = useState(true);

  const refreshUser = useCallback(async () => {
    try {
      const me = await apiRequest<UserPublic>("/auth/me");
      setUser(me);
    } catch {
      setUser(null);
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    void refreshUser();
  }, [refreshUser]);

  const loginComplainant = async (email: string, password: string) => {
    const res = await apiRequest<AuthResponse>("/auth/complainant/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    });
    setUser(res.user);
    return res.user;
  };

  const registerComplainant = async (payload: {
    full_name: string;
    email: string;
    phone_number: string;
    password: string;
  }) => {
    const res = await apiRequest<AuthResponse>("/auth/register", {
      method: "POST",
      body: JSON.stringify(payload),
    });
    setUser(res.user);
    return res.user;
  };

  const loginPolice = async (email: string, password: string) => {
    const res = await apiRequest<AuthResponse>("/auth/police/login", {
      method: "POST",
      body: JSON.stringify({ email, password }),
    });
    setUser(res.user);
    return res.user;
  };

  const logout = async () => {
    try {
      await apiRequest("/auth/logout", { method: "POST" });
    } finally {
      setUser(null);
    }
  };

  return (
    <AuthContext.Provider
      value={{
        user,
        loading,
        refreshUser,
        loginComplainant,
        registerComplainant,
        loginPolice,
        logout,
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
