import { lazy } from 'react'
import { useAuth } from '../auth/AuthContext'
import Layout from './Layout'

const Landing = lazy(() => import('../pages/landing/Landing'))

// signed-out visitors get the public front page at /; everyone else (and the session check) gets the app frame
export default function HomeGate() {
  const { user, loading } = useAuth()
  return !loading && !user ? <Landing /> : <Layout />
}
