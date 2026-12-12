import { useState } from 'react';
import { useRouter } from 'next/router';
import { getSupabaseBrowserClient } from '../../lib/supabase';

export default function ResetPassword() {
  const router = useRouter();
  const [password, setPassword] = useState('');
  const [confirm, setConfirm] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [message, setMessage] = useState('');

  async function submit(event) {
    event.preventDefault();
    setError('');
    setMessage('');
    if (password.length < 10) { setError('Use at least 10 characters for your new password.'); return; }
    if (password !== confirm) { setError('The passwords do not match.'); return; }
    setLoading(true);
    try {
      const supabase = getSupabaseBrowserClient();
      const { data: sessionData, error: sessionError } = await supabase.auth.getSession();
      if (sessionError || !sessionData.session) throw new Error('This reset link is invalid or expired. Request a new one.');
      const { error: updateError } = await supabase.auth.updateUser({ password });
      if (updateError) throw updateError;
      await supabase.auth.signOut();
      setMessage('Your password has been updated. You can now sign in with your new password.');
      setPassword('');
      setConfirm('');
    } catch (err) {
      setError(err.message || 'Unable to update your password.');
    } finally {
      setLoading(false);
    }
  }

  return <main className="auth-shell"><section className="auth-visual"><div className="brand-lockup"><span className="brand-mark">C</span><span>CHIKORO DIGITAL</span></div><div className="visual-copy"><span className="eyebrow">Secure account recovery</span><h1>Choose a new password.</h1><p>Use a strong password you do not reuse on other websites.</p></div><div className="visual-foot">Your school, connected.</div></section><section className="auth-panel"><div className="auth-card"><div className="form-eyebrow">Password recovery</div><h2>Reset your password</h2>{error && <div className="auth-alert error" role="alert">{error}</div>}{message && <div className="auth-alert" role="status">{message}</div>}<form onSubmit={submit}><div className="field"><label htmlFor="new-password">New password</label><input id="new-password" type="password" autoComplete="new-password" minLength={10} required value={password} onChange={e => setPassword(e.target.value)} /></div><div className="field"><label htmlFor="confirm-password">Confirm new password</label><input id="confirm-password" type="password" autoComplete="new-password" minLength={10} required value={confirm} onChange={e => setConfirm(e.target.value)} /></div><button className="auth-button" type="submit" disabled={loading}>{loading ? 'Updating password…' : 'Update password'}</button></form><div className="auth-links" style={{ marginTop: 20 }}><a href="/portal/login">Return to sign in</a></div></div></section></main>;
}
