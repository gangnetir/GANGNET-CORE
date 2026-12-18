import { FormEvent, useCallback, useEffect, useState } from "react";
import { api, patch, post } from "./api";

type Tenant = {
  id: string; slug: string; name: string; brand_name?: string; brand_color: string;
  logo_url?: string | null; status: string; quota_bytes: number; price_per_gb: string;
  pg_admin_id?: number | null; pg_admin_username?: string | null; pg_role_id?: number | null; pg_group_id?: number | null;
};
type Profile = {
  tenant: { id: string; name: string; brand_name: string; brand_color: string; logo_url?: string | null; status: string; price_per_gb: string; quota_bytes: number };
  wallet_balance: string;
};
type Customer = { id: string; telegram_id: string; display_name: string };
type VPNUser = { id: string; username: string; pg_user_id: number; data_limit_bytes: number; expire_at: number };

function App() {
  const [token, setToken] = useState("");
  const [role, setRole] = useState<"master" | "reseller" | null>(null);
  const [profile, setProfile] = useState<Profile | null>(null);
  const [tenants, setTenants] = useState<Tenant[]>([]);
  const [customers, setCustomers] = useState<Customer[]>([]);
  const [users, setUsers] = useState<VPNUser[]>([]);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState("");
  const [notice, setNotice] = useState("");
  const [loginMode, setLoginMode] = useState<"master" | "bot">("master");
  const [login, setLogin] = useState({ username: "", password: "", bot_token: "" });
  const [tenantForm, setTenantForm] = useState({ slug: "", name: "", quota_bytes: "107374182400", price_per_gb: "0" });
  const [customerForm, setCustomerForm] = useState({ telegram_id: "", display_name: "" });
  const [vpnForm, setVpnForm] = useState({ username: "", traffic_gb: "100", expire_days: "30" });
  const [createdLink, setCreatedLink] = useState("");
  const [selectedTenant, setSelectedTenant] = useState("");
  const [priceValue, setPriceValue] = useState("0");
  const [brandForm, setBrandForm] = useState({ brand_name: "", brand_color: "#0B1220", logo_url: "" });
  const [provisionForm, setProvisionForm] = useState({ admin_username: "", inbound_tags: [] as string[] });
  const [availableInbounds, setAvailableInbounds] = useState<string[]>([]);
  const [provisionResult, setProvisionResult] = useState<{admin_username:string;admin_password:string;admin_id:number;role_id:number;group_id:number}|null>(null);
  const [botToken, setBotToken] = useState("");
  const [botAdminIds, setBotAdminIds] = useState("");
  const [walletForm, setWalletForm] = useState({ amount: "", description: "" });

  const refreshMaster = useCallback(async (auth: string) => {
    const data = await api<Tenant[]>("/master/tenants", auth);
    setTenants(data);
    if (!selectedTenant && data[0]) setSelectedTenant(data[0].id);
  }, [selectedTenant]);

  const refreshReseller = useCallback(async (auth: string) => {
    const [me, customerRows, userRows] = await Promise.all([
      api<Profile>("/reseller/me", auth),
      api<Customer[]>("/reseller/customers", auth),
      api<VPNUser[]>("/reseller/users", auth),
    ]);
    setProfile(me);
    setCustomers(customerRows);
    setUsers(userRows);
    setBrandForm({
      brand_name: me.tenant.brand_name || me.tenant.name,
      brand_color: me.tenant.brand_color || "#0B1220",
      logo_url: me.tenant.logo_url || "",
    });
  }, []);

  const refresh = useCallback(async (auth: string, currentRole: "master" | "reseller") => {
    if (currentRole === "master") await refreshMaster(auth);
    else await refreshReseller(auth);
  }, [refreshMaster, refreshReseller]);

  useEffect(() => {
    if (!token || !role) return;
    refresh(token, role).catch((e: Error) => setError(e.message));
  }, [token, role, refresh]);

  async function submitLogin(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError("");
    try {
      const result = loginMode === "master"
        ? await post<{access_token:string}>("/auth/master", { username: login.username, password: login.password })
        : await post<{access_token:string}>("/auth/bot", { bot_token: login.bot_token });
      let detected: "master" | "reseller";
      try {
        await api("/master/tenants", result.access_token);
        detected = "master";
      } catch {
        await api("/reseller/me", result.access_token);
        detected = "reseller";
      }
      setToken(result.access_token); setRole(detected); setNotice("ورود موفق بود.");
    } catch (e) { setError((e as Error).message); }
    finally { setBusy(false); }
  }

  async function createTenant(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError(""); setNotice("");
    try {
      await post("/master/tenants", {
        ...tenantForm,
        quota_bytes: Number(tenantForm.quota_bytes),
        price_per_gb: tenantForm.price_per_gb,
      }, token);
      await refreshMaster(token);
      setTenantForm({ slug: "", name: "", quota_bytes: "107374182400", price_per_gb: "0" });
      setNotice("نمایندگی ایجاد شد؛ برای فعال‌سازی باید حساب محدودشده PasarGuard متصل شود.");
    } catch (e) { setError((e as Error).message); }
    finally { setBusy(false); }
  }

  async function savePrice(event: FormEvent) {
    event.preventDefault(); if (!selectedTenant) return;
    setBusy(true); setError("");
    try {
      await patch(`/master/tenants/${selectedTenant}/pricing`, { price_per_gb: priceValue }, token);
      await refreshMaster(token); setNotice("قیمت نمایندگی ذخیره شد.");
    } catch (e) { setError((e as Error).message); }
    finally { setBusy(false); }
  }

  async function saveBrand(event: FormEvent) {
    event.preventDefault(); if (!selectedTenant) return;
    setBusy(true); setError("");
    try {
      await patch(`/master/tenants/${selectedTenant}/branding`, brandForm, token);
      await refreshMaster(token); setNotice("برند نمایندگی ذخیره شد.");
    } catch (e) { setError((e as Error).message); }
    finally { setBusy(false); }
  }

  async function loadInbounds() {
    if (!selectedTenant) return;
    setBusy(true); setError("");
    try {
      const result = await api<{inbounds:string[]}>("/master/pasarguard/inbounds", token);
      setAvailableInbounds(result.inbounds);
      if (!provisionForm.admin_username) {
        const tenant = tenants.find(t => t.id === selectedTenant);
        setProvisionForm({ ...provisionForm, admin_username: tenant ? `gn_${tenant.slug.replace(/-/g, "_")}` : "" });
      }
      setNotice("فهرست Inboundهای فعال از PasarGuard دریافت شد.");
    } catch (e) { setError((e as Error).message); }
    finally { setBusy(false); }
  }

  function toggleInbound(tag: string) {
    setProvisionForm(current => ({
      ...current,
      inbound_tags: current.inbound_tags.includes(tag)
        ? current.inbound_tags.filter(item => item !== tag)
        : [...current.inbound_tags, tag],
    }));
  }

  async function provisionTenant(event: FormEvent) {
    event.preventDefault(); if (!selectedTenant) return;
    setBusy(true); setError(""); setProvisionResult(null);
    try {
      const result = await post<{admin_username:string;admin_password:string;admin_id:number;role_id:number;group_id:number}>(
        `/master/tenants/${selectedTenant}/provision`, provisionForm, token,
      );
      setProvisionResult(result);
      await refreshMaster(token);
      setNotice("Admin، Role و Group اختصاصی ساخته و دسترسی آن‌ها از سمت سرور بررسی شد.");
    } catch (e) { setError((e as Error).message); }
    finally { setBusy(false); }
  }

  async function creditWallet(event: FormEvent) {
    event.preventDefault(); if (!selectedTenant) return;
    setBusy(true); setError("");
    try {
      await post(`/master/tenants/${selectedTenant}/wallet/credit`, {
        amount: walletForm.amount,
        reference: `master-credit-${crypto.randomUUID()}`,
        description: walletForm.description,
      }, token);
      setWalletForm({ amount: "", description: "" });
      setNotice("کیف پول نمایندگی شارژ شد.");
    } catch (e) { setError((e as Error).message); }
    finally { setBusy(false); }
  }

  async function registerBot(event: FormEvent) {
    event.preventDefault(); if (!selectedTenant) return;
    setBusy(true); setError("");
    try {
      const allowed_telegram_ids = [...new Set(botAdminIds.split(",").map(id => id.trim()).filter(Boolean))];
      if (!allowed_telegram_ids.length || allowed_telegram_ids.some(id => !/^\\d{5,15}$/.test(id))) {
        throw new Error("حداقل یک شناسه عددی معتبر تلگرام لازم است؛ چند شناسه را با کاما جدا کنید.");
      }
      const result = await post<{bot_username?:string}>(`/master/tenants/${selectedTenant}/bot`, { bot_token: botToken, allowed_telegram_ids }, token);
      setBotToken("");
      setBotAdminIds("");
      setNotice(`ربات نمایندگی ${result.bot_username ? "@" + result.bot_username : ""} ثبت شد. فقط شناسه‌های مجاز ثبت‌شده می‌توانند از دستورات مدیریتی استفاده کنند.`);
    } catch (e) { setError((e as Error).message); }
    finally { setBusy(false); }
  }

  async function addCustomer(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError("");
    try {
      await post("/reseller/customers", customerForm, token);
      await refreshReseller(token); setCustomerForm({ telegram_id: "", display_name: "" }); setNotice("مشتری ثبت شد.");
    } catch (e) { setError((e as Error).message); }
    finally { setBusy(false); }
  }

  async function createVPNUser(event: FormEvent) {
    event.preventDefault(); setBusy(true); setError(""); setCreatedLink("");
    try {
      const result = await post<{subscription_url:string; username:string; price:string; wallet_balance:string}>("/reseller/users", {
        username: vpnForm.username, traffic_gb: Number(vpnForm.traffic_gb), expire_days: Number(vpnForm.expire_days),
      }, token);
      setCreatedLink(result.subscription_url); await refreshReseller(token); setNotice(`اکانت ساخته شد؛ هزینه ${result.price}، مانده ${result.wallet_balance}`);
      setVpnForm({ username: "", traffic_gb: "100", expire_days: "30" });
    } catch (e) { setError((e as Error).message); }
    finally { setBusy(false); }
  }

  async function getSubscription(username: string) {
    setError("");
    try {
      const result = await api<{subscription_url:string}>(`/reseller/users/${encodeURIComponent(username)}/subscription`, token);
      setCreatedLink(result.subscription_url);
    } catch (e) { setError((e as Error).message); }
  }

  function logout() {
    setToken(""); setRole(null); setProfile(null); setTenants([]); setCustomers([]); setUsers([]);
    setCreatedLink(""); setProvisionResult(null); setNotice(""); setError("");
  }

  if (!token || !role) {
    return <main className="login-wrap">
      <div className="brand-mark">G<span>✦</span></div>
      <p className="eyebrow">CONTROL PLANE / PASARGUARD</p>
      <h1>GANGNET <span>CORE</span></h1>
      <p className="muted">مدیریت مرکزی نمایندگی‌ها و اشتراک‌ها</p>
      <form className="panel login-panel" onSubmit={submitLogin}>
        <div className="tabs">
          <button type="button" className={loginMode === "master" ? "active" : ""} onClick={() => setLoginMode("master")}>مدیر مادر</button>
          <button type="button" className={loginMode === "bot" ? "active" : ""} onClick={() => setLoginMode("bot")}>ورود ربات</button>
        </div>
        {loginMode === "master" ? <>
          <label>نام کاربری مدیر</label>
          <input value={login.username} onChange={e => setLogin({...login, username:e.target.value})} autoComplete="username" required />
          <label>رمز عبور</label>
          <input type="password" value={login.password} onChange={e => setLogin({...login, password:e.target.value})} autoComplete="current-password" required />
        </> : <>
          <label>توکن ربات تلگرام</label>
          <input type="password" value={login.bot_token} onChange={e => setLogin({...login, bot_token:e.target.value})} required />
        </>}
        {error && <p className="error">{error}</p>}
        <button className="primary full" disabled={busy}>{busy ? "در حال ورود..." : "ورود امن"}</button>
      </form>
      <p className="tiny">GANGNET CORE · Multi-tenant management</p>
    </main>;
  }

  return <div className="app-shell">
    <aside className="sidebar">
      <div className="side-brand"><b>G<span>✦</span></b><div><strong>GANGNET CORE</strong><small>CONTROL PANEL</small></div></div>
      <div className="side-status"><i /> {role === "master" ? "مدیریت مادر" : "پنل نمایندگی"}</div>
      <div className="side-bottom"><span className="tiny">SECURE SESSION</span><button className="ghost full" onClick={logout}>خروج از حساب</button></div>
    </aside>
    <main className="content">
      <header className="topbar">
        <div><p className="eyebrow">GANGNET / {role.toUpperCase()}</p><h1>{role === "master" ? "مرکز مدیریت نمایندگی‌ها" : profile?.tenant.brand_name || profile?.tenant.name || "پنل نمایندگی"}</h1></div>
        <span className="live-pill"><i /> اتصال برقرار</span>
      </header>
      {error && <div className="alert error">{error}</div>}
      {notice && <div className="alert success">{notice}</div>}
      {role === "master" ? <section className="dashboard-grid">
        <div className="stat-card"><span>تعداد نمایندگی‌ها</span><strong>{tenants.length}</strong></div>
        <div className="stat-card"><span>فعال</span><strong>{tenants.filter(t=>t.status==="active").length}</strong></div>
        <div className="stat-card"><span>در انتظار اتصال پنل</span><strong>{tenants.filter(t=>t.status!=="active").length}</strong></div>
        <section className="panel span-2">
          <div className="section-head"><div><p className="eyebrow">TENANT MANAGEMENT</p><h2>ایجاد نمایندگی</h2></div><span className="chip">MASTER</span></div>
          <form className="form-grid" onSubmit={createTenant}>
            <div><label>شناسه نمایندگی</label><input required value={tenantForm.slug} onChange={e=>setTenantForm({...tenantForm,slug:e.target.value.toLowerCase()})} placeholder="reseller-alpha" /></div>
            <div><label>نام نمایندگی</label><input required value={tenantForm.name} onChange={e=>setTenantForm({...tenantForm,name:e.target.value})} placeholder="نام برند نماینده" /></div>
            <div><label>سقف حجم (Byte)</label><input type="number" min="0" required value={tenantForm.quota_bytes} onChange={e=>setTenantForm({...tenantForm,quota_bytes:e.target.value})} /></div>
            <div><label>قیمت هر گیگابایت (تومان)</label><input type="number" min="0" step="0.01" value={tenantForm.price_per_gb} onChange={e=>setTenantForm({...tenantForm,price_per_gb:e.target.value})} /></div>
            <button className="primary" disabled={busy}>ایجاد نمایندگی</button>
          </form>
        </section>
        <section className="panel span-2">
          <div className="section-head"><div><p className="eyebrow">RESELLER DIRECTORY</p><h2>فهرست نمایندگی‌ها</h2></div><button className="ghost" onClick={()=>refreshMaster(token)}>به‌روزرسانی</button></div>
          <div className="table-wrap"><table><thead><tr><th>نمایندگی</th><th>شناسه</th><th>وضعیت</th><th>قیمت / GB</th><th>تنظیم</th></tr></thead><tbody>
            {tenants.map(t=><tr key={t.id}><td><b>{t.brand_name || t.name}</b></td><td>{t.slug}</td><td><span className={t.status==="active"?"status active":"status pending"}>{t.status}</span></td><td>{t.price_per_gb}</td><td><button className="text-button" onClick={()=>{setSelectedTenant(t.id);setPriceValue(t.price_per_gb);setBrandForm({brand_name:t.brand_name||t.name,brand_color:t.brand_color||"#0B1220",logo_url:t.logo_url||""});setProvisionResult(null);setAvailableInbounds([]);setProvisionForm({admin_username:`gn_${t.slug.replace(/-/g,"_")}`,inbound_tags:[]});}}>انتخاب</button></td></tr>)}
          </tbody></table>{tenants.length===0&&<p className="muted empty">هنوز نمایندگی ایجاد نشده است.</p>}</div>
        </section>
        {selectedTenant && <section className="panel span-2">
          <div className="section-head"><div><p className="eyebrow">TENANT CONFIGURATION</p><h2>تنظیمات نمایندگی انتخاب‌شده</h2></div><span className="chip">{tenants.find(t=>t.id===selectedTenant)?.slug}</span></div>
          <div className="form-grid">
            <form onSubmit={savePrice}><label>قیمت هر گیگابایت (تومان)</label><input type="number" min="0" step="0.01" value={priceValue} onChange={e=>setPriceValue(e.target.value)} /><button className="primary">ذخیره قیمت</button></form>
            <form onSubmit={saveBrand}><label>نام برند</label><input required value={brandForm.brand_name} onChange={e=>setBrandForm({...brandForm,brand_name:e.target.value})}/><label>رنگ اصلی</label><input value={brandForm.brand_color} onChange={e=>setBrandForm({...brandForm,brand_color:e.target.value})}/><label>آدرس لوگو</label><input value={brandForm.logo_url} onChange={e=>setBrandForm({...brandForm,logo_url:e.target.value})}/><button className="primary">ذخیره برند</button></form>
          </div>
          <div className="divider" />
          <h3>شارژ کیف پول نمایندگی</h3>
          <form className="form-grid" onSubmit={creditWallet}>
            <div><label>مبلغ (تومان)</label><input type="number" min="1" step="0.01" required value={walletForm.amount} onChange={e=>setWalletForm({...walletForm,amount:e.target.value})}/></div>
            <div><label>توضیحات</label><input value={walletForm.description} onChange={e=>setWalletForm({...walletForm,description:e.target.value})}/></div>
            <button className="primary" disabled={busy}>شارژ کیف پول</button>
          </form>
          <div className="divider" />
          <h3>اتصال ربات اختصاصی نمایندگی</h3>
          <form className="form-grid" onSubmit={registerBot}>
            <div><label>توکن ربات تلگرام</label><input type="password" required value={botToken} onChange={e=>setBotToken(e.target.value)} placeholder="توکن دریافتی از BotFather" /></div>
            <div><label>شناسه تلگرام مدیران مجاز</label><input required value={botAdminIds} onChange={e=>setBotAdminIds(e.target.value)} placeholder="123456789, 987654321" /></div>
            <p className="muted small">فقط این شناسه‌ها اجازه اجرای دستورات مدیریتی این ربات را دارند. شناسه‌ها را با کاما جدا کنید.</p>
            <button className="primary" disabled={busy}>اعتبارسنجی و ثبت ربات</button>
          </form>
          <div className="divider" />
          {tenants.find(t=>t.id===selectedTenant)?.pg_admin_id ? (
            <div className="alert success">منابع PasarGuard این نمایندگی ساخته و بررسی شده‌اند. Admin ID: {tenants.find(t=>t.id===selectedTenant)?.pg_admin_id} · Role ID: {tenants.find(t=>t.id===selectedTenant)?.pg_role_id} · Group ID: {tenants.find(t=>t.id===selectedTenant)?.pg_group_id}</div>
          ) : <>
          <h3>ساخت خودکار Admin، Role و Group در PasarGuard</h3>
          <p className="muted small">GANGNET ابتدا Inboundهای پنل را می‌خواند، سپس برای این نمایندگی گروه و نقش محدودشده می‌سازد و در پایان هویت و محدوده دسترسی را با API بررسی می‌کند. رمز فقط یک‌بار نمایش داده می‌شود.</p>
          <button className="ghost" type="button" disabled={busy} onClick={loadInbounds}>دریافت Inboundهای PasarGuard</button>
          {availableInbounds.length > 0 && <form className="stack-form" onSubmit={provisionTenant}>
            <label>نام کاربری Admin نمایندگی</label>
            <input required value={provisionForm.admin_username} onChange={e=>setProvisionForm({...provisionForm,admin_username:e.target.value})} placeholder="gn_reseller_alpha" />
            <label>Inboundهای اختصاصی نمایندگی</label>
            <div className="inbound-list">{availableInbounds.map(tag=><label className="inbound-option" key={tag}><input type="checkbox" checked={provisionForm.inbound_tags.includes(tag)} onChange={()=>toggleInbound(tag)}/>{tag}</label>)}</div>
            <p className="muted small">انتخاب‌شده: {provisionForm.inbound_tags.length} مورد</p>
            <button className="primary" disabled={busy || provisionForm.inbound_tags.length===0}>ساخت و فعال‌سازی نمایندگی</button>
          </form>}
          </>}
          {provisionResult && <div className="subscription-box">
            <b>مشخصات ورود نمایندگی — فقط همین بار نمایش داده می‌شود</b>
            <p>نام کاربری: <code>{provisionResult.admin_username}</code></p>
            <p>رمز عبور: <code>{provisionResult.admin_password}</code></p>
            <p className="tiny">Admin ID: {provisionResult.admin_id} · Role ID: {provisionResult.role_id} · Group ID: {provisionResult.group_id}</p>
            <button className="ghost" type="button" onClick={()=>navigator.clipboard.writeText(`Username: ${provisionResult.admin_username}\nPassword: ${provisionResult.admin_password}`)}>کپی مشخصات ورود</button>
          </div>}
        </section>}
      </section> : <section className="dashboard-grid">
        <div className="stat-card"><span>کیف پول</span><strong>{profile?.wallet_balance ?? "—"}</strong><small>تومان</small></div>
        <div className="stat-card"><span>اکانت‌های ثبت‌شده</span><strong>{users.length}</strong></div>
        <div className="stat-card"><span>قیمت هر گیگابایت</span><strong>{profile?.tenant.price_per_gb ?? "—"}</strong><small>تومان</small></div>
        <section className="panel span-2">
          <div className="section-head"><div><p className="eyebrow">ACCOUNT PROVISIONING</p><h2>ساخت اکانت جدید</h2></div><span className="chip">PASARGUARD</span></div>
          <form className="form-grid" onSubmit={createVPNUser}>
            <div><label>نام کاربری</label><input required value={vpnForm.username} onChange={e=>setVpnForm({...vpnForm,username:e.target.value})} placeholder="customer_001" /></div>
            <div><label>حجم (GB)</label><input type="number" min="1" max="5000" value={vpnForm.traffic_gb} onChange={e=>setVpnForm({...vpnForm,traffic_gb:e.target.value})}/></div>
            <div><label>مدت (روز)</label><input type="number" min="1" max="3650" value={vpnForm.expire_days} onChange={e=>setVpnForm({...vpnForm,expire_days:e.target.value})}/></div>
            <button className="primary" disabled={busy}>ساخت و کسر از کیف پول</button>
          </form>
          {createdLink && <div className="subscription-box"><label>لینک اشتراک</label><textarea readOnly value={createdLink}/><button className="ghost" onClick={()=>navigator.clipboard.writeText(createdLink)}>کپی لینک</button></div>}
        </section>
        <section className="panel">
          <div className="section-head"><div><p className="eyebrow">CUSTOMERS</p><h2>ثبت مشتری</h2></div></div>
          <form className="stack-form" onSubmit={addCustomer}>
            <label>Telegram ID</label><input required value={customerForm.telegram_id} onChange={e=>setCustomerForm({...customerForm,telegram_id:e.target.value})}/>
            <label>نام نمایشی</label><input value={customerForm.display_name} onChange={e=>setCustomerForm({...customerForm,display_name:e.target.value})}/>
            <button className="primary">ثبت مشتری</button>
          </form>
          <div className="list">{customers.slice(0,8).map(x=><div key={x.id}><b>{x.display_name||"بدون نام"}</b><small>{x.telegram_id}</small></div>)}</div>
        </section>
        <section className="panel span-2">
          <div className="section-head"><div><p className="eyebrow">VPN ACCOUNTS</p><h2>اکانت‌های نمایندگی</h2></div><button className="ghost" onClick={()=>refreshReseller(token)}>به‌روزرسانی</button></div>
          <div className="table-wrap"><table><thead><tr><th>نام کاربری</th><th>حجم (Byte)</th><th>شناسه PasarGuard</th><th>اشتراک</th></tr></thead><tbody>
            {users.map(x=><tr key={x.id}><td><b>{x.username}</b></td><td>{x.data_limit_bytes.toLocaleString("en-US")}</td><td>{x.pg_user_id}</td><td><button className="text-button" onClick={()=>getSubscription(x.username)}>دریافت لینک</button></td></tr>)}
          </tbody></table>{users.length===0&&<p className="muted empty">اکانتی وجود ندارد.</p>}</div>
        </section>
      </section>}
      <footer>GANGNET CORE <span>·</span> Centralized infrastructure / isolated tenants</footer>
    </main>
  </div>;
}

export default App;
