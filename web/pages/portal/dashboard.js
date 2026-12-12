import { useEffect, useState } from 'react';
import { useRouter } from 'next/router';
import { api } from '../../lib/api';
import { getSupabaseBrowserClient } from '../../lib/supabase';

export default function StudentDashboard() {
  const router = useRouter();
  const [identity, setIdentity] = useState(null);
  const [fees, setFees] = useState(null);
  const [terms, setTerms] = useState([]);
  const [termId, setTermId] = useState('');
  const [results, setResults] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');

  useEffect(() => {
    let active = true;
    async function load() {
      try {
        const supabase = getSupabaseBrowserClient();
        const { data, error: sessionError } = await supabase.auth.getSession();
        if (sessionError || !data.session) { router.replace('/portal/login'); return; }
        const profile = await api('/auth/supabase/me');
        if (profile.role === 'parent') { router.replace('/portal/parent'); return; }
        if (['owner', 'headmaster', 'bursar', 'teacher'].includes(profile.role) && profile.school_id) { router.replace('/school-admin/dashboard'); return; }
        if (profile.role !== 'student') {
          await supabase.auth.signOut();
          throw new Error('This account does not have student portal access.');
        }
        const [feeData, termData] = await Promise.all([api('/portal/fee-status'), api('/portal/terms')]);
        if (!active) return;
        setIdentity(profile);
        setFees(feeData);
        const availableTerms = termData.terms || [];
        setTerms(availableTerms);
        const current = availableTerms.find(term => term.is_current) || availableTerms[0];
        setTermId(current ? String(current.id) : '');
      } catch (err) {
        if (active) setError(err.message || 'Unable to load your student dashboard.');
      } finally {
        if (active) setLoading(false);
      }
    }
    load();
    return () => { active = false; };
  }, [router]);

  useEffect(() => {
    let active = true;
    if (!termId) { setResults(null); return () => { active = false; }; }
    api('/portal/results?term_id=' + encodeURIComponent(termId))
      .then(value => { if (active) setResults(value); })
      .catch(err => { if (active) setError(err.message || 'Unable to load published results.'); });
    return () => { active = false; };
  }, [termId]);

  async function logout() {
    await getSupabaseBrowserClient().auth.signOut();
    router.replace('/portal/login');
  }

  if (loading) return <main className="container"><section className="card" role="status">Loading your secure student dashboard…</section></main>;
  if (error) return <main className="container"><section className="card"><h1>Student dashboard unavailable</h1><p role="alert">{error}</p><button onClick={() => router.replace('/portal/login')}>Return to sign in</button></section></main>;

  return <main className="container" style={{ maxWidth: 1100, margin: '2rem auto', padding: '0 1rem' }}>
    <header className="card" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 16, flexWrap: 'wrap' }}>
      <div><p style={{ margin: 0, color: '#64748b', letterSpacing: 1.5, fontSize: 12, fontWeight: 700 }}>CHIKORO DIGITAL · STUDENT PORTAL</p><h1 style={{ margin: '8px 0' }}>Welcome, {fees?.name || 'student'}</h1><p style={{ margin: 0 }}>Student number: {fees?.student_number || '—'}</p></div>
      <button type="button" onClick={logout}>Sign out</button>
    </header>
    <section style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(220px, 1fr))', gap: 16, marginTop: 18 }}>
      <article className="card"><p style={{ color: '#64748b', marginTop: 0 }}>Outstanding USD fees</p><h2 style={{ fontSize: 30, margin: '8px 0' }}>{fees ? Number(fees.total_balance || 0).toFixed(2) : '—'} USD</h2><a href="/portal/fees">View fee statement</a></article>
      <article className="card"><p style={{ color: '#64748b', marginTop: 0 }}>Academic reports</p><h2 style={{ fontSize: 30, margin: '8px 0' }}>{results?.subjects?.length ?? '—'}</h2><a href="#academic-results">View published results</a></article>
      <article className="card"><p style={{ color: '#64748b', marginTop: 0 }}>School account</p><h2 style={{ fontSize: 20, margin: '8px 0' }}>Active</h2><span style={{ color: '#64748b' }}>Your account is linked to your school.</span></article>
    </section>
    <section id="academic-results" className="card" style={{ marginTop: 18 }}>
      <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', flexWrap: 'wrap', gap: 12 }}><h2 style={{ margin: 0 }}>Academic results</h2>
        {!!terms.length && <select aria-label="Select academic term" value={termId} onChange={event => setTermId(event.target.value)} style={{ padding: 10, borderRadius: 8 }}>{terms.map(term => <option key={term.id} value={String(term.id)}>{term.name} · {term.academic_year}{term.is_current ? ' · Current' : ''}</option>)}</select>}
      </div>
      {!terms.length && <p>No academic terms have been published yet.</p>}
      {terms.length > 0 && !results && <p role="status">Loading published results…</p>}
      {results && !results.subjects?.length && <p>No results have been published for this term yet.</p>}
      {results?.subjects?.map(subject => <div key={subject.subject} style={{ borderTop: '1px solid #e5e7eb', padding: '12px 0', display: 'flex', justifyContent: 'space-between', gap: 16 }}><span>{subject.subject}</span><strong>{Number(subject.average).toFixed(1)}%</strong></div>)}
    </section>
    <p style={{ color: '#64748b', fontSize: 13 }}>Attendance, timetable, class resources and teacher messages will appear here as those school modules are enabled.</p>
  </main>;
}
