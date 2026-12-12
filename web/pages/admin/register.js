export default function AdminRegister() {
  return <main style={{ minHeight: '100vh', display: 'grid', placeItems: 'center', padding: 24, background: '#f1f4fb', fontFamily: 'Arial, sans-serif' }}>
    <section style={{ width: '100%', maxWidth: 520, background: '#fff', padding: 32, borderRadius: 16, boxShadow: '0 12px 40px rgba(15,23,42,.08)' }}>
      <p style={{ color: '#64748b', fontSize: 12, letterSpacing: 2, fontWeight: 700 }}>CHIKORO DIGITAL · PLATFORM SECURITY</p>
      <h1>Platform access is invitation-only</h1>
      <p style={{ color: '#475569', lineHeight: 1.6 }}>Vortex platform administrator accounts are provisioned separately by the platform security owner. Public self-registration is disabled. School administrators must use their school's dedicated sign-in page.</p>
      <p><a href="/school-admin/login">School administrator sign in</a></p>
      <p><a href="/">Return to Chikoro Digital</a></p>
    </section>
  </main>;
}
