import { Suspense, lazy } from 'react'
import { Route, Routes } from 'react-router-dom'
import Layout from './components/Layout'
import HomeGate from './components/HomeGate'
import ProtectedRoute from './components/ProtectedRoute'
import AdminRoute from './components/AdminRoute'

const Login = lazy(() => import('./pages/auth/Login'))
const Register = lazy(() => import('./pages/auth/Register'))
const Wizard = lazy(() => import('./pages/onboarding/Wizard'))
const CompanyPage = lazy(() => import('./pages/company/CompanyPage'))
const ProductsPage = lazy(() => import('./pages/products/ProductsPage'))
const Dashboard = lazy(() => import('./pages/dashboard/Dashboard'))
const StorefrontPage = lazy(() => import('./pages/storefront/Index'))
const CompliancePage = lazy(() => import('./pages/compliance/Index'))
const LeadsPage = lazy(() => import('./pages/leads/LeadsTable'))
const LeadDetail = lazy(() => import('./pages/leads/LeadDetail'))
const ApprovalQueue = lazy(() => import('./pages/approvals/ApprovalQueue'))
const QuoteBuilder = lazy(() => import('./pages/quotes/QuoteBuilder'))
const CommandCenter = lazy(() => import('./pages/command/CommandCenter'))
const CashPage = lazy(() => import('./pages/cash/CashPage'))
const Pipeline = lazy(() => import('./pages/pipeline/Pipeline'))
const LogisticsRates = lazy(() => import('./pages/admin/LogisticsRates'))
const ContractTemplates = lazy(() => import('./pages/admin/ContractTemplates'))
const ContractEditor = lazy(() => import('./pages/contracts/ContractEditor'))
const AdminStats = lazy(() => import('./pages/admin/AdminStats'))
const AdminBilling = lazy(() => import('./pages/admin/AdminBilling'))
const BillingPage = lazy(() => import('./pages/billing/BillingPage'))
const AdsPage = lazy(() => import('./pages/ads/AdsPage'))
const AdminVerifications = lazy(() => import('./pages/admin/Verifications'))
const KbList = lazy(() => import('./pages/admin/KbList'))
const DemoPage = lazy(() => import('./pages/demo/DemoPage'))
const AccountPage = lazy(() => import('./pages/account/AccountPage'))
const PrivacyNotice = lazy(() => import('./pages/privacy/PrivacyNotice'))
const Terms = lazy(() => import('./pages/legal/Terms'))

export default function App() {
  return (
    <Suspense fallback={null}>
    <Routes>
      <Route path="/" element={<HomeGate />}>
        <Route element={<ProtectedRoute />}><Route index element={<Dashboard />} /></Route>
      </Route>
      <Route element={<Layout />}>
        <Route path="/login" element={<Login />} />
        <Route path="/register" element={<Register />} />
        <Route path="/privacy" element={<PrivacyNotice />} />
        <Route path="/terms" element={<Terms />} />
        <Route element={<ProtectedRoute />}>
          <Route path="/command-center" element={<CommandCenter />} />
          <Route path="/cash" element={<CashPage />} />
          <Route path="/onboarding" element={<Wizard />} />
          <Route path="/company" element={<CompanyPage />} />
          <Route path="/products" element={<ProductsPage />} />
          <Route path="/storefront" element={<StorefrontPage />} />
          <Route path="/compliance" element={<CompliancePage />} />
          <Route path="/leads" element={<LeadsPage />} />
          <Route path="/leads/:id" element={<LeadDetail />} />
          <Route path="/leads/:id/quote" element={<QuoteBuilder />} />
          <Route path="/contracts/:id" element={<ContractEditor />} />
          <Route path="/approvals" element={<ApprovalQueue />} />
          <Route path="/account" element={<AccountPage />} />
          <Route path="/pipeline" element={<Pipeline />} />
          <Route path="/billing" element={<BillingPage />} />
          <Route path="/ads" element={<AdsPage />} />
          <Route element={<AdminRoute />}>
            <Route path="/demo" element={<DemoPage />} />
            <Route path="/admin/kb" element={<KbList />} />
            <Route path="/admin/stats" element={<AdminStats />} />
            <Route path="/admin/billing" element={<AdminBilling />} />
            <Route path="/admin/verifications" element={<AdminVerifications />} />
            <Route path="/admin/logistics-rates" element={<LogisticsRates />} />
            <Route path="/admin/contract-templates" element={<ContractTemplates />} />
          </Route>
        </Route>
      </Route>
    </Routes>
    </Suspense>
  )
}
