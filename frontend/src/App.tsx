import { lazy, Suspense } from "react";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { useAuth } from "./lib/auth";
import Layout from "./components/Layout";
import { Spinner } from "./components/ui";
import { ForgotPassword, Login, Register, ResetPassword, VerifyEmail } from "./pages/Auth";

const Dashboard = lazy(() => import("./pages/Dashboard"));
const Rotations = lazy(() => import("./pages/Rotations"));
const RotationDetail = lazy(() => import("./pages/RotationDetail"));
const TopicPage = lazy(() => import("./pages/TopicPage"));
const Exams = lazy(() => import("./pages/Exams"));
const Calculators = lazy(() => import("./pages/Calculators"));
const Interactions = lazy(() => import("./pages/Interactions"));
const Drugs = lazy(() => import("./pages/Drugs"));
const Guidelines = lazy(() => import("./pages/Guidelines"));
const News = lazy(() => import("./pages/News"));
const Search = lazy(() => import("./pages/Search"));
const Subscription = lazy(() => import("./pages/Subscription"));
const PaymentConfirm = lazy(() => import("./pages/PaymentConfirm"));
const Profile = lazy(() => import("./pages/Profile"));
const Support = lazy(() => import("./pages/Support"));
const Offline = lazy(() => import("./pages/Offline"));
const Admin = lazy(() => import("./pages/admin/Admin"));

function RequireAuth({ admin = false }: { admin?: boolean }) {
  const { user, loading } = useAuth(); const loc = useLocation();
  if (loading) return <Spinner label="Starting…" />;
  if (!user) return <Navigate to="/login" state={{ from: loc.pathname }} replace />;
  if (admin && user.role !== "admin") return <Navigate to="/" replace />;
  return <Layout />;
}

export default function App() {
  const { user, loading } = useAuth();
  return (
    <Suspense fallback={<Spinner />}>
      <Routes>
        <Route path="/login" element={!loading && user ? <Navigate to="/" replace /> : <Login />} />
        <Route path="/register" element={<Register />} />
        <Route path="/verify-email" element={<VerifyEmail />} />
        <Route path="/forgot-password" element={<ForgotPassword />} />
        <Route path="/reset-password" element={<ResetPassword />} />
        <Route path="/accept-invite" element={<ResetPassword invite />} />
        <Route element={<RequireAuth />}>
          <Route index element={<Dashboard />} />
          <Route path="rotations" element={<Rotations />} />
          <Route path="rotations/:slug" element={<RotationDetail />} />
          <Route path="topics/:slug" element={<TopicPage />} />
          <Route path="exams/*" element={<Exams />} />
          <Route path="calculators" element={<Calculators />} />
          <Route path="interactions" element={<Interactions />} />
          <Route path="drugs" element={<Drugs />} />
          <Route path="drugs/:slug" element={<Drugs />} />
          <Route path="guidelines" element={<Guidelines />} />
          <Route path="news" element={<News />} />
          <Route path="search" element={<Search />} />
          <Route path="subscription" element={<Subscription />} />
          <Route path="payment/confirm" element={<PaymentConfirm />} />
          <Route path="profile" element={<Profile />} />
          <Route path="support" element={<Support />} />
          <Route path="offline" element={<Offline />} />
        </Route>
        <Route element={<RequireAuth admin />}><Route path="admin/*" element={<Admin />} /></Route>
        <Route path="*" element={<Navigate to="/" replace />} />
      </Routes>
    </Suspense>
  );
}
