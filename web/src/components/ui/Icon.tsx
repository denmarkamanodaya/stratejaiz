// Inline UI icons (original strokes, from the Coach Board concept). Data Dragon has no objective art.
const PATHS = {
  dragon: <><path d="M4 18c3-1 5-4 5-8 2 2 4 2 6 0 0 4 2 7 5 8" /><path d="M9 10 7 5l4 3M15 10l2-5-4 3" /><circle cx="12" cy="13" r="1" /></>,
  grubs: <><circle cx="8" cy="14" r="3" /><circle cx="16" cy="14" r="3" /><circle cx="12" cy="8" r="3" /></>,
  herald: <><path d="M12 3c4 0 7 3 7 7v8l-3-2-2 3-2-3-2 3-2-3-3 2v-8c0-4 3-7 7-7z" /><circle cx="12" cy="10" r="2" /></>,
  baron: <><path d="M5 20c0-6 3-10 7-10s7 4 7 10" /><path d="M8 10 6 4l4 3 2-4 2 4 4-3-2 6" /></>,
  tower: <path d="M8 21h8M9 21V9h6v12M8 9V5l2 1 2-2 2 2 2-1v4" />,
  reset: <><path d="M3 12a9 9 0 1 0 3-6.7L3 8" /><path d="M3 3v5h5" /></>,
  skirmish: <path d="M14.5 17.5 3 6V3h3l11.5 11.5M13 19l6-6M16 16l4 4M9.5 6.5 13 3h3v3l-3.5 3.5M5 14l4 4M7 21l-2-2" />,
  ward: <path d="M12 3v18M8 7l4-4 4 4M7 21h10" />,
  play: <path d="M7 4v16l13-8z" />,
  pause: <path d="M6 4h4v16H6zM14 4h4v16h-4z" />,
  chev: <path d="m9 6 6 6-6 6" />,
  eye: <><path d="M2 12s4-7 10-7 10 7 10 7-4 7-10 7S2 12 2 12z" /><circle cx="12" cy="12" r="3" /></>,
  lock: <><rect x="5" y="11" width="14" height="10" rx="2" /><path d="M8 11V7a4 4 0 0 1 8 0v4" /></>,
  download: <path d="M12 3v12M7 10l5 5 5-5M5 21h14" />,
  sun: <><circle cx="12" cy="12" r="4" /><path d="M12 2v2M12 20v2M4.9 4.9l1.4 1.4M17.7 17.7l1.4 1.4M2 12h2M20 12h2M4.9 19.1l1.4-1.4M17.7 6.3l1.4-1.4" /></>,
  prep: <><path d="M4 20V8l8-5 8 5v12" /><path d="M9 20v-6h6v6" /></>,
  draft: <><rect x="3" y="4" width="7" height="7" rx="1.5" /><rect x="14" y="4" width="7" height="7" rx="1.5" /><rect x="3" y="14" width="7" height="7" rx="1.5" /><rect x="14" y="14" width="7" height="7" rx="1.5" /></>,
  counters: <><path d="M14.5 17.5 3 6V3h3l11.5 11.5" /><path d="m13 19 6-6M16 16l4 4M19 21l2-2" /><path d="M9.5 6.5 13 3h3v3l-3.5 3.5" /></>,
  orgs: <><circle cx="11" cy="11" r="7" /><path d="m20 20-3.5-3.5M11 8v6M8 11h6" /></>,
  review: <><path d="M3 12a9 9 0 1 0 3-6.7L3 8" /><path d="M3 3v5h5M12 7v5l3 2" /></>,
  champions: <><circle cx="12" cy="8" r="4" /><path d="M4 21c0-4 4-7 8-7s8 3 8 7" /></>,
  settings: <><circle cx="12" cy="12" r="3" /><path d="M19.4 15a1.7 1.7 0 0 0 .3 1.8l.1.1a2 2 0 1 1-2.8 2.8l-.1-.1a1.7 1.7 0 0 0-1.8-.3 1.7 1.7 0 0 0-1 1.5V21a2 2 0 1 1-4 0v-.1a1.7 1.7 0 0 0-1.1-1.5 1.7 1.7 0 0 0-1.8.3l-.1.1a2 2 0 1 1-2.8-2.8l.1-.1a1.7 1.7 0 0 0 .3-1.8 1.7 1.7 0 0 0-1.5-1H3a2 2 0 1 1 0-4h.1a1.7 1.7 0 0 0 1.5-1.1 1.7 1.7 0 0 0-.3-1.8l-.1-.1a2 2 0 1 1 2.8-2.8l.1.1a1.7 1.7 0 0 0 1.8.3H9a1.7 1.7 0 0 0 1-1.5V3a2 2 0 1 1 4 0v.1a1.7 1.7 0 0 0 1 1.5 1.7 1.7 0 0 0 1.8-.3l.1-.1a2 2 0 1 1 2.8 2.8l-.1.1a1.7 1.7 0 0 0-.3 1.8V9a1.7 1.7 0 0 0 1.5 1H21a2 2 0 1 1 0 4h-.1a1.7 1.7 0 0 0-1.5 1z" /></>,
  upload: <><path d="M12 16V4M7 9l5-5 5 5" /><path d="M4 16v3a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-3" /></>,
  edit: <path d="M4 20h4L19 9l-4-4L4 16v4zM13 7l4 4" />,
} as const;

export type IconName = keyof typeof PATHS;

/** One inline stroke icon; decorative unless a label is given. */
export function Icon({ name, label }: { name: IconName; label?: string }) {
  return (
    <svg className="i" viewBox="0 0 24 24" role={label ? "img" : undefined} aria-label={label} aria-hidden={label ? undefined : true}>
      {PATHS[name]}
    </svg>
  );
}

const ACTION_ICON: Record<string, IconName> = {
  dragon: "dragon", baron: "baron", herald: "herald", grubs: "grubs", void_grub: "grubs",
  tower_top: "tower", tower_mid: "tower", tower_bot: "tower", tower: "tower", reset_farm: "reset", skirmish: "skirmish",
};

/** Icon for a planner action or objective key (`ACTION_LABEL` keys in lib/format.ts). */
export function ActionIcon({ action }: { action: string }) {
  return <Icon name={ACTION_ICON[action] ?? "ward"} />;
}
