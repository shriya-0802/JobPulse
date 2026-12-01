import type { CandidateProfile } from '../types';

interface ProfileRadarGraphicProps {
  profile: CandidateProfile | null;
}

interface AxisSpec {
  label: string;
  keywords: string[];
}

const AXES: AxisSpec[] = [
  { label: 'Backend & APIs', keywords: ['java', 'spring boot', 'node.js', 'express.js', 'fastapi', 'rest apis', 'microservices'] },
  { label: 'AI / LLM / RAG', keywords: ['llm / genai', 'prompt design', 'rag', 'langchain', 'nlp', 'tensorflow', 'keras'] },
  { label: 'Frontend & UI', keywords: ['react.js', 'next.js', 'react native', 'javascript', 'typescript'] },
  { label: 'Cloud & DevOps', keywords: ['aws', 'docker', 'ci/cd', 'git'] },
  { label: 'Data & SQL', keywords: ['python', 'sql', 'mysql', 'mongodb', 'redis', 'power bi'] },
];

export function ProfileRadarGraphic({ profile }: ProfileRadarGraphicProps) {
  const skillSet = new Set((profile?.skills ?? []).map((s) => s.toLowerCase()));

  const scores = AXES.map((axis) => {
    const hits = axis.keywords.filter((kw) => skillSet.has(kw)).length;
    const pct = Math.min(1, Math.max(0.35, hits / Math.max(1, axis.keywords.length - 1)));
    return { label: axis.label, pct, hits, total: axis.keywords.length };
  });

  const cx = 110;
  const cy = 104;
  const maxR = 68;
  const angleOffset = -Math.PI / 2;

  const polygonPoints = scores
    .map((s, idx) => {
      const a = angleOffset + (idx * 2 * Math.PI) / scores.length;
      const r = maxR * s.pct;
      return `${(cx + r * Math.cos(a)).toFixed(1)},${(cy + r * Math.sin(a)).toFixed(1)}`;
    })
    .join(' ');

  const rings = [0.35, 0.68, 1];

  return (
    <div className="radar-card">
      <div className="radar-head">
        <span className="eyebrow">Profile DNA</span>
        <h3>Shriya&apos;s Stack Strength</h3>
      </div>

      <svg
        viewBox="0 0 220 206"
        className="radar-svg"
        role="img"
        aria-label="Pentagon radar chart showing balanced strength across Backend, AI and LLM, Frontend, Cloud and DevOps, and Data and SQL"
      >
        {rings.map((ring) => {
          const pts = scores
            .map((_, idx) => {
              const a = angleOffset + (idx * 2 * Math.PI) / scores.length;
              const r = maxR * ring;
              return `${(cx + r * Math.cos(a)).toFixed(1)},${(cy + r * Math.sin(a)).toFixed(1)}`;
            })
            .join(' ');
          return <polygon key={ring} points={pts} className="radar-ring" />;
        })}

        {scores.map((s, idx) => {
          const a = angleOffset + (idx * 2 * Math.PI) / scores.length;
          const x2 = cx + maxR * Math.cos(a);
          const y2 = cy + maxR * Math.sin(a);
          const lx = cx + (maxR + 18) * Math.cos(a);
          const ly = cy + (maxR + 16) * Math.sin(a);
          const anchor = Math.abs(Math.cos(a)) < 0.25 ? 'middle' : Math.cos(a) > 0 ? 'start' : 'end';
          return (
            <g key={s.label}>
              <line x1={cx} y1={cy} x2={x2} y2={y2} className="radar-axis" />
              <text x={lx} y={ly} textAnchor={anchor} className="radar-axis-label">
                {s.label.split(' ')[0]}
              </text>
            </g>
          );
        })}

        <polygon points={polygonPoints} className="radar-area" />

        {scores.map((s, idx) => {
          const a = angleOffset + (idx * 2 * Math.PI) / scores.length;
          const r = maxR * s.pct;
          return (
            <circle
              key={s.label}
              cx={cx + r * Math.cos(a)}
              cy={cy + r * Math.sin(a)}
              r="4"
              className="radar-vertex"
            />
          );
        })}
      </svg>

      <div className="radar-metrics">
        {scores.map((s) => (
          <div key={s.label} className="radar-metric-row">
            <span>{s.label}</span>
            <span className="mono-chip">{Math.round(s.pct * 100)}%</span>
          </div>
        ))}
      </div>
    </div>
  );
}
