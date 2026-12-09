import { lazy } from 'react'
import { useAuth, wasSignedIn } from '../auth/AuthContext'
import Layout from './Layout'

const Landing = lazy(() => import('../pages/landing/Landing'))

// Signed-out visitors get the public front page at /, at once unless this device was signed in before;
// a device that was signed in waits for the session check so a signed-in user never sees the front page flash.
export default function HomeGate() {
  const { user, loading } = useAuth()
  return !user && (!loading || !wasSignedIn()) ? <Landing /> : <Layout />
}
