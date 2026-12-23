import { useEffect, useState, type ReactNode } from "react";
import { NavLink } from "react-router-dom";
import { Activity, Check, Images, Monitor, Moon, Sparkles, Sun, Workflow } from "lucide-react";
import { api, type Status } from "../lib/api";
import { useActiveCount, useLive } from "../lib/events";
import { applyTheme, loadTheme, type Theme } from "../lib/prefs";
import { IconButton, Popover, cx, usePopover } from "./ui";
import s from "./Shell.module.css";

const NAV = [
  { to: "/", label: "Create", icon: Sparkles, end: true },
  { to: "/workflows", label: "Workflows", icon: Workflow, end: false },
  { to: "/activity", label: "Activity", icon: Activity, end: false },
  { to: "/library", label: "Library", icon: Images, end: false },
];

const THEMES: { value: Theme; label: string; icon: typeof Monitor }[] = [
  { value: "system", label: "System", icon: Monitor },
  { value: "light", label: "Light", icon: Sun },
  { value: "dark", label: "Dark", icon: Moon },
];

export function Shell({ children }: { children: ReactNode }) {
  const active = useActiveCount();

  return (
    <div className={s.shell}>
      <nav className={s.rail} aria-label="Main">
        <div className={s.logo} aria-hidden>
          <img src="/favicon.svg?v=nguyenwise-logo" alt="" width="38" height="38" />
        </div>
        {NAV.map(({ to, label, icon: Icon, end }) => (
          <NavLink key={to} to={to} end={end} className={({ isActive }) => cx(s.item, isActive && s.active)}>
            <Icon size={20} strokeWidth={1.9} />
            {label}
            {to === "/activity" && active > 0 && <span className={s.badge}>{active}</span>}
          </NavLink>
        ))}
        <div className={s.spacer} />
        <ProviderIndicator />
        <ThemeSwitch />
      </nav>
      <main className={s.main}>{children}</main>
    </div>
  );
}

/** The operating system's own light/dark setting, kept live. */
function useSystemDark(): boolean {
  const [dark, setDark] = useState(() => window.matchMedia("(prefers-color-scheme: dark)").matches);
  useEffect(() => {
    const media = window.matchMedia("(prefers-color-scheme: dark)");
    const update = () => setDark(media.matches);
    media.addEventListener("change", update);
    return () => media.removeEventListener("change", update);
  }, []);
  return dark;
}

/** System follows macOS or Windows live; Light and Dark force a theme. */
function ThemeSwitch() {
  const [theme, setTheme] = useState<Theme>(loadTheme);
  const systemDark = useSystemDark();
  const pop = usePopover();
  useEffect(() => applyTheme(theme), [theme]);
  const current = THEMES.find((t) => t.value === theme) ?? THEMES[0];

  return (
    <>
      <IconButton ref={pop.anchor} label={`Theme: ${current.label}`} active={pop.open} onClick={pop.toggle}>
        <current.icon size={18} />
      </IconButton>
      <Popover anchor={pop.anchor} open={pop.open} onClose={pop.close} placement="top-start" title="Theme" width={220}>
        <div role="menu" aria-label="Theme">
          {THEMES.map((t) => (
            <button
              key={t.value}
              type="button"
              role="menuitemradio"
              aria-checked={theme === t.value}
              className={cx(s.themeItem, theme === t.value && s.themeOn)}
              onClick={() => {
                setTheme(t.value);
                pop.close();
              }}
            >
              <t.icon size={16} />
              <span className={s.themeLabel}>
                {t.label}
                {t.value === "system" && <span className={s.themeHint}>{systemDark ? "Dark" : "Light"} on this computer</span>}
              </span>
              {theme === t.value && <Check size={16} className={s.themeCheck} />}
            </button>
          ))}
        </div>
      </Popover>
    </>
  );
}

function ProviderIndicator() {
  const provider = useLive((state) => state.provider);
  const connected = useLive((state) => state.connected);
  const active = useActiveCount();
  const pop = usePopover();
  const [status, setStatus] = useState<Status | null>(null);

  useEffect(() => {
    if (pop.open) api.status().then(setStatus).catch(() => setStatus(null));
  }, [pop.open]);

  const configured = connected && provider?.configured === true;
  const busy = configured && active > 0;
  const label = !connected ? "App offline" : !provider?.configured ? "CKEY API key missing" : busy ? "Generating with CKEY" : "CKEY API key configured";

  return (
    <>
      <button ref={pop.anchor} className={s.providerButton} onClick={pop.toggle} aria-label={label} title={label}>
        <span className={cx(s.dot, busy ? s.busy : configured ? s.online : s.offline)} />
      </button>
      <Popover anchor={pop.anchor} open={pop.open} onClose={pop.close} placement="top-start" width={320}>
        <div className={s.providerPanel}>
          <div className={s.providerTitle}>
            <span className={cx(s.dot, busy ? s.busy : configured ? s.online : s.offline)} />
            {label}
          </div>
          {!connected ? (
            <div>Can't reach the app.</div>
          ) : !provider?.configured ? (
            <>
              <div>Set CKEY_API_KEY in the project .env file, then restart the app:</div>
              <div className={s.fix}>./studio start</div>
            </>
          ) : (
            <>
              <div>Image model: {status?.provider.imageModel ?? provider.imageModel}</div>
              <div>Edit model: {status?.provider.imageEditModel ?? provider.imageEditModel}</div>
              <div>Text model: {status?.provider.textModel ?? provider.textModel}</div>
              {busy && <div>{active} active run{active === 1 ? "" : "s"}.</div>}
            </>
          )}
          <div>Prompts and reference images are sent to CKEY. API usage may incur charges.</div>
        </div>
      </Popover>
    </>
  );
}
