import { motion } from 'motion/react';

interface MatchGaugeProps {
  score: number;
}

export function MatchGauge({ score }: MatchGaugeProps) {
  const clamped = Math.max(0, Math.min(100, score));
  const radius = 15;
  const circumference = 2 * Math.PI * radius;
  const offset = circumference - (clamped / 100) * circumference;
  const tone = clamped >= 75 ? 'ok' : clamped >= 55 ? 'info' : 'warn';

  return (
    <div className={`match-gauge ${tone}`} aria-label={`Profile match ${clamped} percent`}>
      <svg viewBox="0 0 38 38" width="38" height="38" aria-hidden="true">
        <circle className="gauge-track" cx="19" cy="19" r={radius} />
        <motion.circle
          className="gauge-arc"
          cx="19"
          cy="19"
          r={radius}
          strokeDasharray={circumference}
          initial={{ strokeDashoffset: circumference }}
          animate={{ strokeDashoffset: offset }}
          transition={{ duration: 0.7, ease: [0.22, 1, 0.36, 1] }}
        />
      </svg>
      <span className="gauge-label">{clamped}%</span>
    </div>
  );
}

interface CompanyMonogramProps {
  company: string;
}

const MONOGRAM_HUES = [232, 198, 158, 268, 32, 344];

export function CompanyMonogram({ company }: CompanyMonogramProps) {
  const clean = company.trim();
  const initials =
    clean
      .split(/[\s.&-]+/)
      .filter(Boolean)
      .slice(0, 2)
      .map((part) => part.charAt(0).toUpperCase())
      .join('') || 'J';

  let hash = 0;
  for (let i = 0; i < clean.length; i += 1) {
    hash = (hash * 31 + clean.charCodeAt(i)) | 0;
  }
  const hue = MONOGRAM_HUES[Math.abs(hash) % MONOGRAM_HUES.length] ?? 232;

  return (
    <span
      className="company-monogram"
      style={{ '--mono-hue': String(hue) } as React.CSSProperties}
      aria-hidden="true"
    >
      {initials}
    </span>
  );
}
