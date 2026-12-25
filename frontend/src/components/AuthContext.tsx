import React, { createContext, useContext, useEffect, useState } from 'react'
import { useQueryClient } from '@tanstack/react-query'
import { api, type CustomerOtpResponse } from '../lib/api'

interface AuthContextValue {
  authenticated: boolean
  role: 'admin' | 'customer' | null
  customerName: string | null
  loading: boolean
  tenantPrefix: string | null
  tmsMode: string
  login: (apiKey: string) => Promise<void>
  customerLogin: (email: string, password: string) => Promise<CustomerOtpResponse>
  logout: () => Promise<void>
  customerLogout: () => Promise<void>
  refresh: () => Promise<void>
}

const AuthContext = createContext<AuthContextValue | null>(null)

export function AuthProvider({ children }: { children: React.ReactNode }) {
  const queryClient = useQueryClient()
  const [authenticated, setAuthenticated] = useState(false)
  const [role, setRole] = useState<'admin' | 'customer' | null>(null)
  const [customerName, setCustomerName] = useState<string | null>(null)
  const [loading, setLoading] = useState(true)
  const [tenantPrefix, setTenantPrefix] = useState<string | null>(null)
  const [tmsMode, setTmsMode] = useState('mock')

  const refresh = async () => {
    try {
      const me = await api.me()
      setAuthenticated(me.authenticated)
      setRole('admin')
      setTenantPrefix(me.tenant_id_prefix)
      setTmsMode(me.tms_mode)
    } catch {
      try {
        const customer = await api.customerMe()
        setAuthenticated(customer.authenticated)
        setRole('customer')
        setCustomerName(customer.name)
        setTmsMode(customer.tms_mode)
      } catch {
        setAuthenticated(false)
        setRole(null)
        setTenantPrefix(null)
        setCustomerName(null)
      }
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => {
    void refresh()
  }, [])

  const login = async (apiKey: string) => {
    const res = await api.login(apiKey)
    setAuthenticated(res.authenticated)
    setRole('admin')
    setTenantPrefix(res.tenant_id_prefix)
  }

  const customerLogin = async (email: string, password: string) => {
    return api.customerLogin(email, password)
  }

  const logout = async () => {
    try {
      await api.logout()
    } finally {
      queryClient.clear()
      setAuthenticated(false)
      setRole(null)
      setTenantPrefix(null)
    }
  }

  const customerLogout = async () => {
    try {
      await api.customerLogout()
    } finally {
      queryClient.clear()
      setAuthenticated(false)
      setRole(null)
      setCustomerName(null)
    }
  }

  return (
    <AuthContext.Provider
      value={{ authenticated, role, customerName, loading, tenantPrefix, tmsMode, login, customerLogin, logout, customerLogout, refresh }}
    >
      {children}
    </AuthContext.Provider>
  )
}

export function useAuth() {
  const ctx = useContext(AuthContext)
  if (!ctx) throw new Error('useAuth must be used inside AuthProvider')
  return ctx
}
