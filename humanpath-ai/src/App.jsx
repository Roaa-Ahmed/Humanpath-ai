import { HashRouter, Navigate, Route, Routes } from 'react-router-dom'
import { LanguageProvider } from './i18n/LanguageContext.jsx'
import { SiteProvider } from './app/SiteContext.jsx'
import { getMock } from './api/client.js'
import AppShell from './components/AppShell.jsx'
import LoginPage from './pages/LoginPage.jsx'
import SignupPage from './pages/SignupPage.jsx'
import AboutPage from './pages/AboutPage.jsx'
import HowItWorksPage from './pages/HowItWorksPage.jsx'
import DashboardPage from './pages/DashboardPage.jsx'
import ProjectsPage from './pages/ProjectsPage.jsx'
import NewTestPage from './pages/NewTestPage.jsx'
import TestingPage from './pages/TestingPage.jsx'
import ReportPage from './pages/ReportPage.jsx'
import IssueDetailPage from './pages/IssueDetailPage.jsx'
import ComparisonPage from './pages/ComparisonPage.jsx'
import SettingsPage from './pages/SettingsPage.jsx'

/** بيلفّ التطبيق بمزوّد اللغة (i18n) ومزوّد لينك الموقع */
function Providers() {
  // لو المستخدم فتح أي صفحة على طول من غير ما يدخّل لينك، بنستخدم لينك الديمو
  const fallbackUrl = getMock().run.url

  return (
    <SiteProvider fallbackUrl={fallbackUrl}>
      <HashRouter>
        <Routes>
          <Route path="/" element={<LoginPage />} />
          <Route path="/signup" element={<SignupPage />} />
          <Route path="/about" element={<AboutPage />} />
          <Route path="/how-it-works" element={<HowItWorksPage />} />

          <Route element={<AppShell />}>
            <Route path="/dashboard" element={<DashboardPage />} />
            <Route path="/projects" element={<ProjectsPage />} />
            <Route path="/new-test" element={<NewTestPage />} />
            <Route path="/testing" element={<TestingPage />} />
            <Route path="/report" element={<ReportPage />} />
            <Route path="/report/:issueId" element={<IssueDetailPage />} />
            <Route path="/comparison" element={<ComparisonPage />} />
            <Route path="/settings" element={<SettingsPage />} />
          </Route>

          <Route path="*" element={<Navigate to="/" replace />} />
        </Routes>
      </HashRouter>
    </SiteProvider>
  )
}

/**
 * كل الشاشات:
 * /            دخول
 * /signup      إنشاء حساب
 * /about       عن المنصة
 * /how-it-works إزاي بتشتغل
 * /dashboard   الرئيسية
 * /projects    مشاريعي
 * /new-test    اختبار جديد
 * /testing     الاختبار الجاري
 * /report      التقرير
 * /report/:id  تفاصيل مشكلة
 * /comparison  قبل وبعد
 * /settings    الإعدادات
 */
export default function App() {
  return (
    <LanguageProvider>
      <Providers />
    </LanguageProvider>
  )
}
