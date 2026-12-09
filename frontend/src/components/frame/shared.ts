import { useNavigate } from 'react-router-dom'
import { useAuth } from '../../auth/AuthContext'

export function useSignOut() {
  const { logout } = useAuth()
  const nav = useNavigate()
  return async () => { try { await logout() } catch { /* still leave */ } nav('/login') }
}

// links and buttons on the deep teal: light text, white focus outline
export const onTeal = 'min-h-11 px-3 inline-flex items-center rounded-md text-sm text-[#CFE3E1] hover:bg-white/5 outline-white focus-visible:outline-white'
export const onTealActive = 'text-white font-semibold bg-white/10'
