import { useState } from 'react';
import { useRouter } from 'next/router';
import { getSupabaseBrowserClient } from '../../lib/supabase';

const SCHOOL_ROLES = ['owner', 'headmaster', 'bursar', 'teacher'];

export default function SchoolAdminLogin() {
  const router = useRouter();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);

  async function submit(event) {
    event.preventDefault();
    setError('');
    setLoading(true);
    const supabase = getSupabaseBrowserClient();
    try {
      const { data, error: signInError } = await supabase.auth.signInWithPassword({ email: email.trim(), password });
      if (signInError) throw signInError;
      const token = data.session?.access_token;
      if (!token) throw new Error('A secure session could not be created. Please try again.');
      const response = await fetch(`${process.env.NEXT_PUBLIC_API_URL || 'http://localhost:8000'}/auth/supabase/me`, {
        headers: { Authorization: `Bearer ${token}` },
      });
      const identity = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(identity.detail || 'Your school account could not be verified.');
      if (!SCHOOL_ROLES.includes(identity.role) || !identity.school_id || identity.is_platform_staff) {
        await supabase.auth.signOut();
        throw new Error('This is not a school staff account. Students and parents should use the student & parent portal. Vortex staff use their separate platform access.');
      }
      router.replace('/school-admin/dashboard');
    } catch (err) {
      setError(err.message || 'Unable to sign in. Please try again.');
    } finally {
      setLoading(false);
    }
  }

  return <main className="auth-shell">
    <section className="auth-visual">
      <div className="brand-lockup"><span className="brand-mark">C</span><span>CHIKORO DIGITAL</span></div>
      <div className="visual-copy"><span className="eyebrow">School administration</span><h1>Your school. Your people. One secure workspace.</h1><p>Manage your own school's learners and daily operations. Your access is restricted to the school assigned to your account.</p></div>
      <div className="visual-foot">Chikoro Digital · School workspace</div>
    </section>
    <section className="auth-panel"><div className="auth-card">
      <div className="form-eyebrow">School administrator portal</div><h2>Welcome back</h2>
      <p className="auth-subtitle">Sign in with the school staff credentials issued to you.</p>
      {error && <div className="auth-alert error" role="alert">{error}</div>}
      <form onSubmit={submit}>
        <div className="field"><label htmlFor="school-email">Work email address</label><input id="school-email" type="email" autoComplete="username" value={email} onChange={event => setEmail(event.target.value)} placeholder="name@school.org" required /></div>
        <div className="field"><label htmlFor="school-password">Password</label><input id="school-password" type="password" autoComplete="current-password" value={password} onChange={event => setPassword(event.target.value)} placeholder="Enter your password" required /></div>
        <button className="auth-button" type="submit" disabled={loading}>{loading ? 'Verifying school access…' : 'Sign in to school workspace'}</button>
      </form>
      <div className="auth-divider"></div>
      <div className="auth-links"><a href="/portal/forgot-password">Forgot password?</a><a href="/portal/login">Student & parent login</a></div>
      <p className="auth-note">School staff accounts must be provisioned by an authorised school administrator. This page does not create or grant school access.</p>
    </div></section>
  </main>;
}
