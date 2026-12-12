import { useRouter } from 'next/router';
import { useState } from 'react';
import { getSupabaseBrowserClient } from '../../lib/supabase';

export default function PortalLogin() {
  const router = useRouter();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const [resending, setResending] = useState(false);
  const [notice, setNotice] = useState('');
  async function resendVerification() {
    if (!email.trim()) { setError('Enter your email address first.'); return; }
    setError(''); setNotice(''); setResending(true);
    try {
      const { error: resendError } = await getSupabaseBrowserClient().auth.resend({ type: 'signup', email: email.trim() });
      if (resendError) throw resendError;
      setNotice('If this address has a pending signup, a new verification email has been sent. Check your inbox and spam folder.');
    } catch (err) { setError(err.message || 'Unable to resend verification email.'); }
    finally { setResending(false); }
  }

  async function submit(e) {
    e.preventDefault(); setError(''); setLoading(true);
    try {
      const supabase = getSupabaseBrowserClient();
      const { data, error: signInError } = await supabase.auth.signInWithPassword({ email: email.trim(), password });
      if (signInError) throw signInError;
      const accessToken = data.session?.access_token;
      if (!accessToken) throw new Error('A secure session could not be created. Please try again.');
      const response = await fetch(`${process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000'}/auth/supabase/me`, {
        headers: { Authorization: `Bearer ${accessToken}` },
      });
      const profile = await response.json();
      if (!response.ok) {
        if (response.status === 403 && profile.detail === 'Account is not activated for Chikoro Digital') { router.push('/portal/activate'); return; }
        await supabase.auth.signOut();
        throw new Error(profile.detail || 'Your account is not yet activated. Contact your school administrator.');
      }
      if (profile.role === 'parent') { router.replace('/portal/parent'); return; }
      if (profile.role === 'student') { router.replace('/portal/fees'); return; }
      if (['owner', 'headmaster', 'bursar', 'teacher'].includes(profile.role) && profile.school_id) {
        router.replace('/school-admin/dashboard');
        return;
      }
      await supabase.auth.signOut();
      throw new Error('This account does not have access to the school portal. Contact your school administrator.');
    } catch (err) { setError(err.message); } finally { setLoading(false); }
  }
  return (
    <main className="auth-shell">
      <section className="auth-visual">
        <div className="brand-lockup"><span className="brand-mark">C</span><span>CHIKORO DIGITAL</span></div>
        <div className="visual-copy"><span className="eyebrow">Your school, connected</span><h1>Learning starts with a connected community.</h1><p>One simple place for students and parents to stay informed, follow school fees and keep up with the school journey.</p></div>
        <div className="visual-foot">A smarter school experience · Chikoro Digital</div>
      </section>
      <section className="auth-panel"><div className="auth-card">
        <div className="form-eyebrow">Student & parent portal</div><h2>Welcome back</h2><p className="auth-subtitle">Sign in to continue to your school account.</p>
        {error && <div className="auth-alert error" role="alert">{error}</div>}
        {notice && <div className="auth-alert" role="status">{notice}</div>}
        <form onSubmit={submit}>
          <div className="field"><label htmlFor="portal-email">Email address</label><input id="portal-email" autoComplete="username" value={email} onChange={e=>setEmail(e.target.value)} placeholder="Enter your email address" required /></div>
          <div className="field"><label htmlFor="portal-password">Password</label><input id="portal-password" type="password" autoComplete="current-password" value={password} onChange={e=>setPassword(e.target.value)} placeholder="Enter your password" required /></div>
          <button className="auth-button" type="submit" disabled={loading}>{loading ? 'Signing you in…' : 'Sign in to portal'}</button>
          <div className="auth-links" style={{ marginTop: 12 }}><a href="/portal/forgot-password">Forgot password?</a><button type="button" onClick={resendVerification} disabled={resending}>{resending ? 'Sending…' : 'Resend verification email'}</button></div>
        </form>
        <div className="auth-divider"></div>
        <div className="auth-links"><span>New here? <a href="/portal/student-register">Student activation</a> · <a href="/portal/register">Parent activation</a></span><a href="/">Change school</a></div>
        <p className="auth-note">Your school-issued details are used to activate your account. If you need help, contact your school administrator.</p>
      </div></section>
    </main>
  );
}