import { useState } from 'react';
import { getSupabaseBrowserClient } from '../../lib/supabase';

export default function ForgotPassword() {
  const [email, setEmail] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');

  async function submit(event) {
    event.preventDefault();
    setLoading(true);
    setError('');
    setMessage('');
    try {
      const { error: resetError } = await getSupabaseBrowserClient().auth.resetPasswordForEmail(email.trim(), {
        redirectTo: window.location.origin + '/portal/reset-password',
      });
      if (resetError) throw resetError;
      setMessage('If an account exists for this email, a password-reset link has been sent. Check your inbox and spam folder.');
    } catch (err) {
      setError(err.message || 'Unable to request a password reset.');
    } finally {
      setLoading(false);
    }
  }

  return <main className="auth-shell"><section className="auth-visual"><div className="brand-lockup"><span className="brand-mark">C</span><span>CHIKORO DIGITAL</span></div><div className="visual-copy"><span className="eyebrow">Account recovery</span><h1>Get back to your school portal.</h1><p>We will send a secure password-reset link if an account exists for the email address you provide.</p></div><div className="visual-foot">Your school, connected.</div></section><section className="auth-panel"><div className="auth-card"><div className="form-eyebrow">Password recovery</div><h2>Forgot your password?</h2><p className="auth-subtitle">Enter the email address linked to your school account.</p>{error && <div className="auth-alert error" role="alert">{error}</div>}{message && <div className="auth-alert" role="status">{message}</div>}<form onSubmit={submit}><div className="field"><label htmlFor="recovery-email">Email address</label><input id="recovery-email" type="email" autoComplete="email" required value={email} onChange={e => setEmail(e.target.value)} /></div><button className="auth-button" type="submit" disabled={loading}>{loading ? 'Sending secure link…' : 'Send reset link'}</button></form><div className="auth-links" style={{ marginTop: 20 }}><a href="/portal/login">Return to sign in</a></div></div></section></main>;
}
