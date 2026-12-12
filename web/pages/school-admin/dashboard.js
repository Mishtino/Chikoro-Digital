import { useEffect, useMemo, useState } from 'react';
import { useRouter } from 'next/router';
import { api } from '../../lib/api';
import { getSupabaseBrowserClient } from '../../lib/supabase';

const STAFF_ROLES = ['owner', 'headmaster', 'bursar', 'teacher'];

export default function SchoolAdminDashboard() {
  const router = useRouter();
  const [profile, setProfile] = useState(null);
  const [students, setStudents] = useState([]);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [search, setSearch] = useState('');
  const [issuedPin, setIssuedPin] = useState('');
  const [staffInvite, setStaffInvite] = useState({ email: '', full_name: '', role: 'teacher' });
  const [invitingStaff, setInvitingStaff] = useState(false);
  const [form, setForm] = useState({
    first_name: '', last_name: '', form: '',
    student_email: '', guardian_name: '', guardian_phone: '', guardian_email: '',
  });

  async function load() {
    setLoading(true);
    setError('');
    try {
      const supabase = getSupabaseBrowserClient();
      const { data, error: sessionError } = await supabase.auth.getSession();
      if (sessionError || !data.session) {
        router.replace('/school-admin/login');
        return;
      }
      const identity = await api('/auth/supabase/me');
      if (!STAFF_ROLES.includes(identity.role) || !identity.school_id) {
        await supabase.auth.signOut();
        router.replace('/school-admin/login');
        return;
      }
      setProfile(identity);
      const rows = await api('/students');
      setStudents(Array.isArray(rows) ? rows : []);
    } catch (err) {
      setError(err.message || 'Unable to load your school workspace.');
    } finally {
      setLoading(false);
    }
  }

  useEffect(() => { load(); }, []);

  async function createStudent(event) {
    event.preventDefault();
    setSaving(true);
    setError('');
    setNotice('');
    setIssuedPin('');
    try {
      const payload = {
        ...form,
        form: form.form.trim() || null,
        student_email: form.student_email.trim(),
        guardian_name: form.guardian_name.trim() || null,
        guardian_phone: form.guardian_phone.trim() || null,
        guardian_email: form.guardian_email.trim() || null,
      };
      const created = await api('/students', {
        method: 'POST',
        body: JSON.stringify(payload),
      });
      setIssuedPin(created.pin || '');
      setNotice(`${created.first_name} ${created.last_name} was registered with student number ${created.student_number}.`);
      setForm({ first_name: '', last_name: '', form: '', student_email: '', guardian_name: '', guardian_phone: '', guardian_email: '' });
      const rows = await api('/students');
      setStudents(Array.isArray(rows) ? rows : []);
    } catch (err) {
      setError(err.message || 'Student registration failed.');
    } finally {
      setSaving(false);
    }
  }

  async function inviteStaff(event) {
    event.preventDefault();
    setInvitingStaff(true);
    setError('');
    setNotice('');
    try {
      const result = await api('/users/invitations', {
        method: 'POST',
        body: JSON.stringify(staffInvite),
      });
      setNotice(`Invitation sent to ${result.email} for the ${result.role} role.`);
      setStaffInvite({ email: '', full_name: '', role: 'teacher' });
    } catch (err) {
      setError(err.message || 'Staff invitation failed.');
    } finally {
      setInvitingStaff(false);
    }
  }

  async function logout() {
    await getSupabaseBrowserClient().auth.signOut();
    router.replace('/school-admin/login');
  }

  const visibleStudents = useMemo(() => {
    const term = search.trim().toLowerCase();
    if (!term) return students;
    return students.filter((student) =>
      [student.student_number, student.first_name, student.last_name, student.form]
        .some((value) => String(value || '').toLowerCase().includes(term))
    );
  }, [students, search]);

  if (loading) return <main className="container"><section className="card" role="status">Loading your secure school workspace…</section></main>;

  return (
    <main className="container" style={{ maxWidth: 1180, margin: '2rem auto', padding: '0 1rem' }}>
      <header className="card" style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 16, flexWrap: 'wrap' }}>
        <div>
          <p style={{ margin: 0, color: '#64748b', letterSpacing: 1.5, fontSize: 12, fontWeight: 700 }}>CHIKORO DIGITAL · SCHOOL WORKSPACE</p>
          <h1 style={{ margin: '8px 0' }}>School administration</h1>
          <p style={{ margin: 0 }}>Signed in as <strong>{profile?.role?.replaceAll('_', ' ')}</strong>. Your access is limited to your school.</p>
        </div>
        <div style={{display:'flex',gap:8,flexWrap:'wrap'}}><button type="button" onClick={() => router.push('/school-admin/academics')}>Academics</button><button type="button" onClick={() => router.push('/school-admin/attendance')}>Attendance</button><button type="button" onClick={() => router.push('/school-admin/classes')}>Classes</button><button type="button" onClick={() => router.push('/school-admin/fees')}>Fees</button><button type="button" onClick={logout}>Sign out</button></div>
      </header>

      {error && <p role="alert" style={{ color: '#b42318', background: '#fef2f2', padding: 12, borderRadius: 8 }}>{error}</p>}
      {notice && <p role="status" style={{ color: '#047857', background: '#ecfdf5', padding: 12, borderRadius: 8 }}>{notice}</p>}
      {issuedPin && <section className="card" aria-live="polite">
        <h2>Student activation PIN</h2>
        <p>Give this one-time PIN securely to the student. It will not be shown again after leaving this page.</p>
        <p style={{ fontSize: 28, letterSpacing: 5, fontWeight: 800 }}>{issuedPin}</p>
        <button type="button" onClick={() => navigator.clipboard?.writeText(issuedPin)}>Copy PIN</button>
      </section>}

      {['owner', 'headmaster'].includes(profile?.role) && <section className="card" style={{ marginTop: 20 }}>
        <h2>Invite school staff</h2>
        <p style={{ color: '#64748b' }}>Invite teachers and bursars to this school. They must accept the email invitation before they can sign in.</p>
        <form onSubmit={inviteStaff} style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(210px, 1fr))', gap: 12 }}>
          <label>Staff full name<input required minLength={2} maxLength={200} value={staffInvite.full_name} onChange={e => setStaffInvite({ ...staffInvite, full_name: e.target.value })} /></label>
          <label>Work email<input required type="email" value={staffInvite.email} onChange={e => setStaffInvite({ ...staffInvite, email: e.target.value })} /></label>
          <label>Role<select value={staffInvite.role} onChange={e => setStaffInvite({ ...staffInvite, role: e.target.value })}><option value="teacher">Teacher</option><option value="bursar">Bursar</option></select></label>
          <div style={{ display: 'flex', alignItems: 'end' }}><button type="submit" disabled={invitingStaff} style={{ width: '100%' }}>{invitingStaff ? 'Sending invitation…' : 'Invite staff member'}</button></div>
        </form>
      </section>}

      <section className="card" style={{ marginTop: 20 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', gap: 16, flexWrap: 'wrap', alignItems: 'center' }}>
          <div><h2 style={{ margin: 0 }}>Student register</h2><p style={{ color: '#64748b' }}>Register learners and issue their student portal activation details.</p></div>
          <div><strong style={{ fontSize: 28 }}>{students.length}</strong><div style={{ color: '#64748b', fontSize: 13 }}>Learners</div></div>
        </div>
        <form onSubmit={createStudent} style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(210px, 1fr))', gap: 12, marginTop: 18 }}>
          <label>First name<input required maxLength={100} value={form.first_name} onChange={e => setForm({ ...form, first_name: e.target.value })} /></label>
          <label>Last name<input required maxLength={100} value={form.last_name} onChange={e => setForm({ ...form, last_name: e.target.value })} /></label>
          <label>Form / class<input maxLength={50} placeholder="e.g. Form 2A" value={form.form} onChange={e => setForm({ ...form, form: e.target.value })} /></label>
          <label>Student email (required for portal login)<input required type="email" value={form.student_email} onChange={e => setForm({ ...form, student_email: e.target.value })} /></label>
          <label>Guardian name (optional)<input maxLength={150} value={form.guardian_name} onChange={e => setForm({ ...form, guardian_name: e.target.value })} /></label>
          <label>Guardian phone (optional)<input type="tel" value={form.guardian_phone} onChange={e => setForm({ ...form, guardian_phone: e.target.value })} /></label>
          <label>Guardian email (optional)<input type="email" value={form.guardian_email} onChange={e => setForm({ ...form, guardian_email: e.target.value })} /></label>
          <div style={{ display: 'flex', alignItems: 'end' }}><button type="submit" disabled={saving} style={{ width: '100%' }}>{saving ? 'Registering…' : 'Register student'}</button></div>
        </form>
      </section>

      <section className="card" style={{ marginTop: 20 }}>
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: 12, flexWrap: 'wrap' }}>
          <h2>Enrolled learners</h2>
          <div style={{ display: 'flex', gap: 8 }}><input aria-label="Search students" placeholder="Search name, number or class" value={search} onChange={e => setSearch(e.target.value)} /><button type="button" onClick={load}>Refresh</button></div>
        </div>
        {visibleStudents.length === 0 ? <p>No students found. Register the first learner above or adjust your search.</p> : (
          <div style={{ overflowX: 'auto' }}>
            <table style={{ width: '100%', borderCollapse: 'collapse', minWidth: 600 }}>
              <thead><tr><th align="left">Student number</th><th align="left">Learner</th><th align="left">Form / class</th><th align="left">Status</th><th align="left">Portal</th></tr></thead>
              <tbody>{visibleStudents.map(student => <tr key={student.id}>
                <td>{student.student_number}</td><td>{student.first_name} {student.last_name}</td><td>{student.form || '—'}</td><td>{student.status}</td><td>{student.activated ? 'Activated' : 'Pending activation'}</td>
              </tr>)}</tbody>
            </table>
          </div>
        )}
      </section>
      <p style={{ color: '#64748b', fontSize: 13, marginTop: 18 }}>More school tools—classes, attendance, subjects, assessments and fees—will be added to this workspace after their workflows and permissions are verified.</p>
    </main>
  );
}
