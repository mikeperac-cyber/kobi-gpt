import { useAuth } from '../auth/AuthContext'
import Landing from '../pages/landing/Landing'
import Layout from './Layout'

// signed-out visitors get the public front page at /; everyone else (and the session check) gets the app frame
export default function HomeGate() {
  const { user, loading } = useAuth()
  return !loading && !user ? <Landing /> : <Layout />
}
