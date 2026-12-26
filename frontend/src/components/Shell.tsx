import { useEffect, useState, type ReactNode } from "react";
import { NavLink } from "react-router-dom";
import { Activity, Check, Clapperboard, Images, Monitor, Moon, Settings2, Sparkles, Sun, Workflow } from "lucide-react";
import { api, type Status } from "../lib/api";
import { useActiveCount, useLive } from "../lib/events";
import { applyTheme, loadTheme, type Theme } from "../lib/prefs";
import { ProviderModal } from "./ProviderModal";
import { Button, IconButton, Popover, cx, usePopover } from "./ui";
import s from "./Shell.module.css";

const NAV = [
  { to: "/", label: "Create", icon: Sparkles, end: true },
  { to: "/workflows", label: "Workflows", icon: Workflow, end: false },
  { to: "/video3d", label: "Video", icon: Clapperboard, end: false },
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
        <NavLink to="/" className={s.logo} title="WiseAI Studio" aria-label="WiseAI Studio">
          <img src="/brand/avatar.png" alt="WiseAI Studio" />
        </NavLink>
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
  const provider = useLive((st) => st.provider);
  const connected = useLive((st) => st.connected);
  const modalOpen = useLive((st) => st.providerModalOpen);
  const modalTab = useLive((st) => st.providerModalTab);
  const setModalOpen = useLive((st) => st.setProviderModalOpen);
  const openProviderModal = useLive((st) => st.openProviderModal);
  const active = useActiveCount();
  const pop = usePopover();
  const [status, setStatus] = useState<Status | null>(null);

  useEffect(() => {
    if (pop.open) api.status().then(setStatus).catch(() => setStatus(null));
  }, [pop.open]);

  const info = status?.provider ?? provider;
  const configured = connected && info?.configured === true;
  const busy = configured && active > 0;
  const label = !connected ? "App offline" : !configured ? "API key not configured" : busy ? "Generating" : "API ready";

  return (
    <>
      <button ref={pop.anchor} className={s.engineButton} onClick={pop.toggle} aria-label={label} title={label}>
        <span className={cx(s.dot, busy ? s.busy : configured ? s.online : s.offline)} />
        <span>API</span>
      </button>
      <Popover anchor={pop.anchor} open={pop.open} onClose={pop.close} placement="top-start" width={310}>
        <div className={s.enginePanel}>
          <div className={s.engineTitle}>
            <span className={cx(s.dot, busy ? s.busy : configured ? s.online : s.offline)} />
            {label}
          </div>
          {!connected ? (
            <div>Can&apos;t reach the local server.</div>
          ) : !configured ? (
            <div>Configure your API key, base URL, and models to start generating.</div>
          ) : (
            <div className={s.models}>
              <button
                type="button"
                className={s.modelRow}
                onClick={() => {
                  pop.close();
                  openProviderModal("llm");
                }}
              >
                <span className={s.epLabel}>
                  <span className={cx(s.dot, info?.endpoints?.llm.configured ?? configured ? s.online : s.offline)} />
                  LLM
                </span>
                <span className={s.monoVal}>{info?.endpoints?.llm.model ?? info?.textModel}</span>
              </button>
              <button
                type="button"
                className={s.modelRow}
                onClick={() => {
                  pop.close();
                  openProviderModal("image");
                }}
              >
                <span className={s.epLabel}>
                  <span className={cx(s.dot, info?.endpoints?.image.configured ?? configured ? s.online : s.offline)} />
                  Image
                </span>
                <span className={s.monoVal}>{info?.endpoints?.image.model ?? info?.imageModel}</span>
              </button>
              <button
                type="button"
                className={s.modelRow}
                onClick={() => {
                  pop.close();
                  openProviderModal("tts");
                }}
              >
                <span className={s.epLabel}>
                  <span className={cx(s.dot, info?.endpoints?.tts.configured ? s.online : s.offline)} />
                  TTS
                </span>
                <span className={s.monoVal}>
                  {info?.endpoints?.tts.configured ? info.endpoints.tts.model || "Custom TTS" : "Edge-TTS (Free)"}
                </span>
              </button>
            </div>
          )}
          <Button
            size="sm"
            variant={configured ? "secondary" : "primary"}
            icon={<Settings2 size={14} />}
            onClick={() => {
              pop.close();
              openProviderModal("llm");
            }}
          >
            Configure API…
          </Button>
        </div>
      </Popover>
      <ProviderModal open={modalOpen} initialTab={modalTab} onClose={() => setModalOpen(false)} />
    </>
  );
}
