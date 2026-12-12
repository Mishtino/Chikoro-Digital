import { useEffect, useMemo, useState } from 'react';
import { useRouter } from 'next/router';
import { api } from '../../lib/api';
import { getSupabaseBrowserClient } from '../../lib/supabase';
const todayLocal=()=>{const d=new Date();return [d.getFullYear(),String(d.getMonth()+1).padStart(2,'0'),String(d.getDate()).padStart(2,'0')].join('-');};
const STATUSES=[['present','Present'],['absent','Absent'],['late','Late'],['excused','Excused']];
export default function AttendancePage(){
 const router=useRouter();const [profile,setProfile]=useState(null);const [date,setDate]=useState(todayLocal());const [form,setForm]=useState('');const [students,setStudents]=useState([]);const [marks,setMarks]=useState({});const [summary,setSummary]=useState(null);const [busy,setBusy]=useState(false);const [error,setError]=useState('');const [notice,setNotice]=useState('');
 const forms=useMemo(()=>[...new Set(students.map(s=>s.form).filter(Boolean))].sort(),[students]);
 async function load(){
  setError('');
  try{
   const {data}=await getSupabaseBrowserClient().auth.getSession();
   if(!data.session){router.replace('/school-admin/login');return;}
   const identity=await api('/auth/supabase/me');
   if(!['owner','headmaster','teacher','bursar'].includes(identity.role)||!identity.school_id){router.replace('/school-admin/login');return;}
   setProfile(identity);
   const [register,stats]=await Promise.all([
    api('/attendance?attendance_date='+encodeURIComponent(date)+(form?'&form='+encodeURIComponent(form):'')),
    api('/attendance/summary?start_date='+date+'&end_date='+date+(form?'&form='+encodeURIComponent(form):''))
   ]);
   setStudents(register.students||[]);
   setMarks(Object.fromEntries((register.students||[]).map(s=>[s.student_id,{status:s.status||'',note:s.note||''}])));
   setSummary(stats);
  }catch(e){setError(e.message||'Unable to load the attendance register.');}
 }
 useEffect(()=>{load();},[date,form]);
 async function save(e){
  e.preventDefault();const entries=students.filter(s=>marks[s.student_id]?.status).map(s=>({student_id:s.student_id,status:marks[s.student_id].status,note:marks[s.student_id].note||null}));
  if(!entries.length){setError('Mark at least one learner before saving.');return;}
  setBusy(true);setError('');setNotice('');
  try{const result=await api('/attendance/bulk',{method:'POST',body:JSON.stringify({attendance_date:date,entries})});setNotice(result.saved+' attendance records saved.');await load();}
  catch(e){setError(e.message||'Attendance could not be saved.');}finally{setBusy(false);}
 }
 if(!profile)return <main className="container"><section className="card">Loading attendance register…</section></main>;
 const canEdit=['owner','headmaster','teacher'].includes(profile.role);
 return <main className="container" style={{maxWidth:1180,margin:'2rem auto',padding:'0 1rem'}}>
  <header className="card" style={{display:'flex',justifyContent:'space-between',alignItems:'center',gap:16,flexWrap:'wrap'}}>
   <div><p style={{margin:0,color:'#64748b',letterSpacing:1.5,fontSize:12,fontWeight:700}}>CHIKORO DIGITAL · SCHOOL OPERATIONS</p><h1 style={{margin:'8px 0'}}>Daily attendance</h1><p style={{margin:0}}>Record and review learner attendance for your school.</p></div><button type="button" onClick={()=>router.push('/school-admin/dashboard')}>Back to workspace</button>
  </header>
  {error&&<p role="alert" style={{color:'#b42318',background:'#fef2f2',padding:12,borderRadius:8}}>{error}</p>}
  {notice&&<p role="status" style={{color:'#047857',background:'#ecfdf5',padding:12,borderRadius:8}}>{notice}</p>}
  <section className="card" style={{display:'flex',gap:14,flexWrap:'wrap',alignItems:'end',marginTop:18}}>
   <label>Attendance date<input type="date" value={date} onChange={e=>setDate(e.target.value)} max={todayLocal()}/></label>
   <label>Class / Form<select value={form} onChange={e=>setForm(e.target.value)}><option value="">All classes</option>{forms.map(f=><option key={f}>{f}</option>)}</select></label>
   <button type="button" onClick={load}>Refresh register</button>
  </section>
  <section style={{display:'grid',gridTemplateColumns:'repeat(auto-fit,minmax(150px,1fr))',gap:12,marginTop:16}}>
   {STATUSES.map(([key,label])=><article className="card" key={key}><p style={{margin:0,color:'#64748b'}}>{label}</p><h2 style={{fontSize:28,margin:'6px 0'}}>{summary?.totals?.[key]??0}</h2></article>)}
   <article className="card"><p style={{margin:0,color:'#64748b'}}>Recorded</p><h2 style={{fontSize:28,margin:'6px 0'}}>{summary?.recorded??0}</h2></article>
  </section>
  <section className="card" style={{marginTop:16}}>
   <h2 style={{marginTop:0}}>Learner register · {students.length} learners</h2>
   {!students.length?<p>No active learners found for this selection.</p>:<form onSubmit={save}>
    <div style={{overflowX:'auto'}}><table style={{width:'100%',minWidth:760,borderCollapse:'collapse'}}><thead><tr><th align="left">Student number</th><th align="left">Learner</th><th align="left">Class</th><th align="left">Attendance</th><th align="left">Note (optional)</th></tr></thead>
    <tbody>{students.map(s=><tr key={s.student_id} style={{borderTop:'1px solid #e5e7eb'}}><td>{s.student_number}</td><td>{s.first_name} {s.last_name}</td><td>{s.form||'—'}</td><td><select aria-label={'Attendance for '+s.first_name+' '+s.last_name} disabled={!canEdit} value={marks[s.student_id]?.status||''} onChange={e=>setMarks(v=>({...v,[s.student_id]:{...v[s.student_id],status:e.target.value}}))}><option value="">Not marked</option>{STATUSES.map(([key,label])=><option key={key} value={key}>{label}</option>)}</select></td><td><input disabled={!canEdit} maxLength={300} value={marks[s.student_id]?.note||''} onChange={e=>setMarks(v=>({...v,[s.student_id]:{...v[s.student_id],note:e.target.value}}))} placeholder="Optional note" /></td></tr>)}</tbody></table></div>
    {canEdit&&<button type="submit" disabled={busy} style={{marginTop:16}}>{busy?'Saving attendance…':'Save attendance register'}</button>}
   </form>}
   {!canEdit&&<p style={{color:'#64748b'}}>Your role has read-only attendance access.</p>}
  </section>
 </main>;
}