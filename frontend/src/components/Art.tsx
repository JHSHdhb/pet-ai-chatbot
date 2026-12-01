// Hand-drawn SVG art ported from design/mockup.html. All decorative (aria-hidden).
import type { ReactNode } from 'react';

interface ArtProps {
  size?: number;
  className?: string;
}

const INK = '#33294A';
const CREAM = '#FFF7EC';
const BLUSH = '#EF8FAA';

function Svg({ size = 24, className, viewBox, children }: ArtProps & { viewBox: string; children: ReactNode }) {
  return (
    <svg width={size} height={size} viewBox={viewBox} className={className} aria-hidden="true" focusable="false">
      {children}
    </svg>
  );
}

export function Mascot(props: ArtProps) {
  return (
    <Svg viewBox="0 0 64 64" {...props}>
      <path d="M13 22 L16 6 L29 16 Z" fill="#EFA3B8" />
      <path d="M51 22 L48 6 L35 16 Z" fill="#EFA3B8" />
      <path d="M16.5 16 L17.6 10.5 L23 14.6 Z" fill={CREAM} />
      <path d="M47.5 16 L46.4 10.5 L41 14.6 Z" fill={CREAM} />
      <rect x="5" y="13" width="54" height="25" rx="12.5" fill="#F7C5D2" />
      <path
        d="M8 36.5 q2 2.6 4 0 q2 2.6 4 0 q2 2.6 4 0 q2 2.6 4 0 q2 2.6 4 0 q2 2.6 4 0 q2 2.6 4 0 q2 2.6 4 0 q2 2.6 4 0 q2 2.6 4 0 q2 2.6 4 0 q2 2.6 4 0"
        fill="#EFA3B8"
      />
      <rect x="7" y="38" width="50" height="8" rx="4" fill={CREAM} />
      <rect x="5" y="44" width="54" height="15" rx="7.5" fill="#F7C5D2" />
      <circle cx="24" cy="25" r="2.6" fill={INK} />
      <circle cx="40" cy="25" r="2.6" fill={INK} />
      <path d="M28.5 29 Q32 32.6 35.5 29" fill="none" stroke={INK} strokeWidth="2" strokeLinecap="round" />
      <circle cx="17" cy="29.5" r="3.2" fill={BLUSH} opacity=".55" />
      <circle cx="47" cy="29.5" r="3.2" fill={BLUSH} opacity=".55" />
    </Svg>
  );
}

function HeldMacaron({ shell }: { shell: string }) {
  return (
    <>
      <rect x="20" y="92" width="100" height="22" rx="11" fill={shell} stroke={INK} strokeWidth="3" />
      <rect x="24" y="112" width="92" height="8" rx="4" fill={CREAM} stroke={INK} strokeWidth="2.5" />
      <rect x="20" y="118" width="100" height="16" rx="8" fill={shell} stroke={INK} strokeWidth="3" />
      <ellipse cx="50" cy="93" rx="11" ry="7" fill={CREAM} stroke={INK} strokeWidth="3" />
      <ellipse cx="90" cy="93" rx="11" ry="7" fill={CREAM} stroke={INK} strokeWidth="3" />
    </>
  );
}

export function CatArt(props: ArtProps) {
  return (
    <Svg viewBox="0 0 140 140" {...props}>
      <path d="M36 52 L40 14 L64 36 Z" fill={CREAM} stroke={INK} strokeWidth="3" strokeLinejoin="round" />
      <path d="M104 52 L100 14 L76 36 Z" fill={CREAM} stroke={INK} strokeWidth="3" strokeLinejoin="round" />
      <path d="M43 40 L45 25 L55 35 Z" fill="#F7C5D2" />
      <path d="M97 40 L95 25 L85 35 Z" fill="#F7C5D2" />
      <ellipse cx="70" cy="62" rx="40" ry="36" fill={CREAM} stroke={INK} strokeWidth="3" />
      <ellipse cx="55" cy="58" rx="4" ry="5.6" fill={INK} />
      <ellipse cx="85" cy="58" rx="4" ry="5.6" fill={INK} />
      <circle cx="56.4" cy="56" r="1.4" fill="#fff" />
      <circle cx="86.4" cy="56" r="1.4" fill="#fff" />
      <path d="M66 67 h8 l-4 4.5 Z" fill={BLUSH} stroke={BLUSH} strokeWidth="2" strokeLinejoin="round" />
      <path d="M70 71.5 q-4 5 -9 2 M70 71.5 q4 5 9 2" fill="none" stroke={INK} strokeWidth="2.4" strokeLinecap="round" />
      <path d="M44 68 l-18 -3 M44 73 l-17 3 M96 68 l18 -3 M96 73 l17 3" stroke={INK} strokeWidth="2" strokeLinecap="round" />
      <circle cx="46" cy="72" r="5" fill={BLUSH} opacity=".35" />
      <circle cx="94" cy="72" r="5" fill={BLUSH} opacity=".35" />
      <HeldMacaron shell="#F7C5D2" />
    </Svg>
  );
}

export function DogArt(props: ArtProps) {
  return (
    <Svg viewBox="0 0 140 140" {...props}>
      <ellipse cx="70" cy="60" rx="38" ry="36" fill={CREAM} stroke={INK} strokeWidth="3" />
      <ellipse cx="84" cy="50" rx="11" ry="10" fill="#E9BE96" />
      <path d="M38 34 C22 34 16 58 22 76 C26 86 38 80 40 66 Z" fill="#D9A77B" stroke={INK} strokeWidth="3" strokeLinejoin="round" />
      <path d="M102 34 C118 34 124 58 118 76 C114 86 102 80 100 66 Z" fill="#D9A77B" stroke={INK} strokeWidth="3" strokeLinejoin="round" />
      <circle cx="56" cy="54" r="4.6" fill={INK} />
      <circle cx="84" cy="54" r="4.6" fill={INK} />
      <circle cx="57.6" cy="52.4" r="1.4" fill="#fff" />
      <circle cx="85.6" cy="52.4" r="1.4" fill="#fff" />
      <ellipse cx="70" cy="72" rx="16" ry="11.5" fill="#fff" stroke={INK} strokeWidth="2.5" />
      <ellipse cx="70" cy="66.5" rx="6.5" ry="4.6" fill={INK} />
      <path d="M70 71 v4 M70 75 q-5 4.5 -9 1 M70 75 q5 4.5 9 1" fill="none" stroke={INK} strokeWidth="2.3" strokeLinecap="round" />
      <path d="M66.5 77.5 q3.5 7 7 0" fill={BLUSH} />
      <HeldMacaron shell="#FBEDB0" />
    </Svg>
  );
}

export function OtherArt(props: ArtProps) {
  // A plain macaron for "Another animal": no specific species is implied.
  return (
    <Svg viewBox="0 0 140 140" {...props}>
      <g transform="translate(0 -28)">
        <HeldMacaron shell="#DDD3F5" />
      </g>
      <PawShape transform="translate(52 22) scale(1.5)" fill="#5A45A3" />
    </Svg>
  );
}

function PawShape(props: { transform?: string; fill?: string }) {
  return (
    <g {...props}>
      <ellipse cx="12" cy="16" rx="5.2" ry="4.3" />
      <circle cx="5.8" cy="10.2" r="2.3" />
      <circle cx="9.6" cy="6.4" r="2.3" />
      <circle cx="14.4" cy="6.4" r="2.3" />
      <circle cx="18.2" cy="10.2" r="2.3" />
    </g>
  );
}

export function PawIcon({ color = 'currentColor', ...props }: ArtProps & { color?: string }) {
  return (
    <Svg viewBox="0 0 24 24" {...props}>
      <PawShape fill={color} />
    </Svg>
  );
}

export type IconName = 'ext' | 'phone' | 'copy' | 'plus' | 'check' | 'question' | 'cross' | 'pin' | 'stop' | 'send';

const stroke = { fill: 'none', stroke: 'currentColor', strokeWidth: 1.6, strokeLinecap: 'round', strokeLinejoin: 'round' } as const;

const ICONS: Record<IconName, ReactNode> = {
  ext: <path d="M9 3h4v4M13 3 7.5 8.5M11.5 9.5V12a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V5.5a1 1 0 0 1 1-1h2.5" {...stroke} />,
  phone: (
    <path
      d="M5.2 2.5 3.4 2.8C2.9 3 2.5 3.5 2.6 4c.5 4.8 4.6 8.9 9.4 9.4.5.1 1-.3 1.2-.8l.3-1.8c.1-.4-.1-.8-.5-1L11 9c-.4-.2-.8-.1-1.1.2l-.7.8a7.6 7.6 0 0 1-3.2-3.2l.8-.7c.3-.3.4-.7.2-1.1L6.2 3c-.2-.4-.6-.6-1-.5Z"
      fill="currentColor"
    />
  ),
  copy: (
    <>
      <rect x="5" y="5" width="8.5" height="8.5" rx="2" {...stroke} />
      <path d="M3.5 10.5h-.2A1.3 1.3 0 0 1 2 9.2V3.3C2 2.6 2.6 2 3.3 2h5.9c.7 0 1.3.6 1.3 1.3v.2" {...stroke} />
    </>
  ),
  plus: <path d="M8 3v10M3 8h10" {...stroke} strokeWidth={1.8} />,
  check: <path d="m3.5 8.5 3 3 6-7" {...stroke} strokeWidth={2.2} />,
  question: (
    <>
      <circle cx="8" cy="8" r="6.5" {...stroke} />
      <path d="M6.2 6.3a1.9 1.9 0 1 1 2.6 1.8c-.5.2-.8.6-.8 1.1v.3" {...stroke} />
      <circle cx="8" cy="11.6" r=".9" fill="currentColor" />
    </>
  ),
  cross: (
    <>
      <circle cx="8" cy="8" r="7.3" fill="#fff" />
      <path d="M8 4.3v7.4M4.3 8h7.4" stroke="#C8325F" strokeWidth="2.3" strokeLinecap="round" />
    </>
  ),
  pin: (
    <>
      <path d="M8 14.5s4.8-4.2 4.8-8A4.8 4.8 0 0 0 3.2 6.5c0 3.8 4.8 8 4.8 8Z" {...stroke} strokeWidth={1.7} />
      <circle cx="8" cy="6.5" r="1.7" fill="currentColor" />
    </>
  ),
  stop: <rect x="4" y="4" width="8" height="8" rx="2" fill="currentColor" />,
  send: <path d="M2.5 8h9M8 4l4 4-4 4" {...stroke} strokeWidth={1.9} />,
};

export function Icon({ name, size = 16, className }: ArtProps & { name: IconName }) {
  return (
    <Svg viewBox="0 0 16 16" size={size} className={className}>
      {ICONS[name]}
    </Svg>
  );
}
