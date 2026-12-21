import {useEffect, useRef, useState} from 'react';
import {hero, pipeline} from '../content';
import {clamp, easeOutCubic, lerp, pinProgress, range} from '../lib/math';
import {onFrame} from '../lib/scroll';
import {Head} from './Chrome';

/**
 * 727 pages → one cited answer, drawn as you scroll. The section pins while
 * the four legs of the query (src/query.py) ink themselves one after
 * another, a marker riding the leg being drawn; each station lights as the
 * path reaches it, and the count of what's still in play falls with it.
 */

const SECTION_VH = 380;
const WINDOW = [0.06, 0.92] as const;

// Stations, in viewBox units.
const GRID = {x: 40, y: 150, cols: 27, cell: 7, pitch: 8.5};
const BARS = {x: [400, 490], y: 160, w: 70, h: 6, pitch: 10.5, n: 20};
const PAGES = {x: 660, y: 185, w: 44, h: 58, pitch: 52};
const CARD = {x: 950, y: 160, w: 210, h: 230};

const LEGS = [
  // Search: the corpus proposes excerpts.
  'M276 265 C 315 195, 360 195, 395 245',
  // Re-rank: the best excerpts lead to their pages.
  'M566 265 C 600 335, 630 335, 655 285',
  // Whole pages: the path goes round the eight pages it now reads in full.
  'M655 285 C 655 135, 868 135, 868 255',
  // Answer.
  'M868 255 C 895 325, 922 325, 945 280',
];

// 40 pages that hold a match, scattered through the code (fixed, so it never shimmers).
const HITS = Array.from({length: 40}, (_, i) => (i * 373 + 91) % hero.pages);

export function Pipeline() {
  const rootRef = useRef<HTMLElement>(null);
  const legRefs = useRef<SVGPathElement[]>([]);
  const markerRef = useRef<SVGGElement>(null);
  const hitsRef = useRef<SVGGElement>(null);
  const barsRef = useRef<SVGGElement>(null);
  const restRef = useRef<SVGGElement>(null);
  const pagesRef = useRef<SVGGElement>(null);
  const cardRef = useRef<SVGGElement>(null);
  const countRef = useRef<HTMLSpanElement>(null);
  const unitRef = useRef<HTMLSpanElement>(null);
  const [leg, setLeg] = useState(0);

  useEffect(() => {
    let lastP = -1;
    let current = 0;
    return onFrame(() => {
      const root = rootRef.current;
      if (!root) return;
      const {p, rect, vh} = pinProgress(root);
      if (rect.bottom < 0 || rect.top > vh) return;
      if (Math.abs(p - lastP) < 0.00005) return;
      lastP = p;

      const u = range(p, ...WINDOW) * LEGS.length;
      const s = clamp(Math.floor(u), 0, LEGS.length - 1);
      if (s !== current) {
        current = s;
        setLeg(s);
      }
      legRefs.current.forEach((path, i) => {
        const k = easeOutCubic(clamp(u - i));
        path.style.strokeDashoffset = String(1 - k);
        if (i === s) {
          const pt = path.getPointAtLength(path.getTotalLength() * k);
          markerRef.current!.setAttribute('transform', `translate(${pt.x} ${pt.y})`);
        }
      });

      const k = [0, 1, 2, 3].map((i) => easeOutCubic(clamp(u - i)));
      hitsRef.current!.style.opacity = String(k[0]);
      barsRef.current!.style.opacity = String(0.2 + 0.8 * k[0]);
      restRef.current!.style.opacity = String((0.2 + 0.8 * k[0]) * (1 - 0.75 * k[1]));
      pagesRef.current!.style.opacity = String(0.2 + 0.8 * k[2]);
      cardRef.current!.style.opacity = String(0.2 + 0.8 * k[3]);

      // What's still in play.
      let n: number;
      let unit: string;
      if (u < 1) {
        n = Math.round(lerp(hero.pages, 40, k[0]));
        unit = k[0] < 0.5 ? 'pages' : 'excerpts';
      } else if (u < 2) {
        n = Math.round(lerp(40, 8, k[1]));
        unit = k[1] < 0.98 ? 'excerpts' : 'pages';
      } else if (u < 3) {
        n = 8;
        unit = 'whole pages';
      } else {
        n = Math.round(lerp(8, 1, k[3]));
        unit = n === 1 ? 'cited answer' : 'pages';
      }
      countRef.current!.textContent = String(n);
      unitRef.current!.textContent = unit;
    });
  }, []);

  const current = pipeline.legs[leg];
  const rows = Math.ceil(hero.pages / GRID.cols);

  return (
    <section ref={rootRef} id="pipeline" aria-labelledby="pipeline-title" className="relative bg-ink" style={{height: `${SECTION_VH}svh`}}>
      <div className="sticky top-0 flex h-screen-s flex-col overflow-hidden px-4 pt-20 pb-8 sm:px-6 md:px-[6vw] md:pt-24">
        <div className="flex flex-col gap-2 md:flex-row md:items-end md:justify-between">
          <div>
            <p className="font-mono text-label text-mark uppercase">{pipeline.eyebrow}</p>
            <h2 id="pipeline-title" className="mt-3 max-w-[20ch] font-display text-display text-white">
              <Head parts={pipeline.heading} />
            </h2>
          </div>
          <div className="flex flex-col gap-2 md:items-end">
            <a href={pipeline.lesson.href} className="font-mono text-label text-mark uppercase underline decoration-mark/40 underline-offset-4 transition-colors hover:text-white hover:decoration-white">
              {pipeline.lesson.label} →
            </a>
            <p className="font-mono text-label text-paper/60 uppercase" aria-live="off">
              In play <span ref={countRef} className="text-white tabular-nums">{hero.pages}</span> <span ref={unitRef}>pages</span>
            </p>
          </div>
        </div>

        <div className="relative flex min-h-0 flex-1 items-center">
          <svg viewBox="0 0 1200 520" className="h-auto max-h-full w-full" role="img" aria-label="The query path: 727 pages, 20 plus 20 excerpts, the best 8 whole pages, one cited answer.">
            {/* The corpus: one square per page. */}
            <g fill="#e9e6df" opacity="0.22">
              {Array.from({length: hero.pages}, (_, i) => (
                <rect key={i} x={GRID.x + (i % GRID.cols) * GRID.pitch} y={GRID.y + Math.floor(i / GRID.cols) * GRID.pitch} width={GRID.cell} height={GRID.cell} rx="1" />
              ))}
            </g>
            <g ref={hitsRef} fill="#ffde4a" style={{opacity: 0}}>
              {HITS.map((i) => (
                <rect key={i} x={GRID.x + (i % GRID.cols) * GRID.pitch} y={GRID.y + Math.floor(i / GRID.cols) * GRID.pitch} width={GRID.cell} height={GRID.cell} rx="1" />
              ))}
            </g>

            {/* 20 + 20 excerpts; the leaders survive the re-rank. */}
            <g ref={barsRef} style={{opacity: 0.2}}>
              {BARS.x.map((x) =>
                Array.from({length: 4}, (_, j) => <rect key={`${x}-${j}`} x={x} y={BARS.y + j * BARS.pitch} width={BARS.w} height={BARS.h} rx="1.5" fill="#ffde4a" />),
              )}
            </g>
            <g ref={restRef} style={{opacity: 0.2}}>
              {BARS.x.map((x) =>
                Array.from({length: BARS.n - 4}, (_, j) => (
                  <rect key={`${x}-${j}`} x={x} y={BARS.y + (j + 4) * BARS.pitch} width={BARS.w * (0.55 + 0.45 * (((j * 7) % 10) / 10))} height={BARS.h} rx="1.5" fill="#e9e6df" />
                )),
              )}
            </g>

            {/* The 8 pages read in full. */}
            <g ref={pagesRef} style={{opacity: 0.2}}>
              {Array.from({length: 8}, (_, i) => {
                const x = PAGES.x + (i % 4) * PAGES.pitch;
                const y = PAGES.y + Math.floor(i / 4) * (PAGES.h + 12);
                return (
                  <g key={i}>
                    <rect x={x} y={y} width={PAGES.w} height={PAGES.h} rx="2" fill="#e9e6df" />
                    {Array.from({length: 6}, (_, l) => (
                      <rect key={l} x={x + 6} y={y + 8 + l * 7.5} width={PAGES.w - 12 - ((l * 5) % 9)} height="2" fill="#07090d" opacity="0.35" />
                    ))}
                  </g>
                );
              })}
            </g>

            {/* The answer, with its citation. */}
            <g ref={cardRef} style={{opacity: 0.2}}>
              <rect x={CARD.x} y={CARD.y} width={CARD.w} height={CARD.h} rx="6" fill="#0f1218" stroke="#e9e6df" strokeOpacity="0.25" />
              {[0, 1, 2, 3].map((l) => (
                <rect key={l} x={CARD.x + 20} y={CARD.y + 30 + l * 22} width={CARD.w - 40 - (l === 3 ? 60 : 0)} height="8" rx="2" fill="#e9e6df" opacity="0.7" />
              ))}
              <rect x={CARD.x + 20} y={CARD.y + 150} width="120" height="28" rx="3" fill="#ffde4a" />
              <text x={CARD.x + 30} y={CARD.y + 169} fontFamily="IBM Plex Mono, monospace" fontSize="14" fill="#07090d">
                p. {hero.page}
              </text>
            </g>

            {/* Ghost of the full route, then the inked legs over it. */}
            {LEGS.map((d, i) => (
              <path key={`g${i}`} d={d} fill="none" stroke="#fff" strokeOpacity="0.12" strokeWidth="1.5" strokeDasharray="3 6" />
            ))}
            {LEGS.map((d, i) => (
              <path
                key={i}
                ref={(el) => {
                  if (el) legRefs.current[i] = el;
                }}
                d={d}
                pathLength={1}
                fill="none"
                stroke="#ffde4a"
                strokeWidth="2.5"
                strokeLinecap="round"
                strokeDasharray="1 1"
                strokeDashoffset="1"
              />
            ))}
            <g ref={markerRef} transform="translate(276 265)">
              <circle r="11" fill="#ffde4a" opacity="0.25" />
              <circle r="4.5" fill="#fff" />
            </g>

            <g fontFamily="IBM Plex Mono, monospace" fontSize="14" letterSpacing="2" fill="#8b909b" className="max-md:hidden">
              <text x={GRID.x} y={GRID.y + rows * GRID.pitch + 36}>
                {hero.pages} PAGES
              </text>
              <text x={BARS.x[0]} y={BARS.y + BARS.n * BARS.pitch + 30}>
                20 + 20 EXCERPTS
              </text>
              <text x={PAGES.x} y={PAGES.y + PAGES.h * 2 + 12 + 50}>
                8 WHOLE PAGES
              </text>
              <text x={CARD.x} y={CARD.y + CARD.h + 36}>
                1 ANSWER
              </text>
            </g>
          </svg>
        </div>

        {/* Current leg. */}
        <div className="grid gap-4 border-t border-white/10 pt-5 md:grid-cols-[auto_1fr_auto] md:items-end md:gap-10">
          <p className="font-mono text-label text-mark uppercase">
            {current.step} · {leg + 1}/{pipeline.legs.length}
          </p>
          <div key={leg} className="animate-[leg-in_0.6s_cubic-bezier(0.2,0.7,0.1,1)]" aria-live="polite">
            <h3 className="font-display text-[1.375rem] text-white md:text-[1.75rem]">{current.title}</h3>
            <p className="mt-1.5 max-w-[42rem] text-body text-paper/70">{current.body}</p>
          </div>
          <div className="flex gap-1.5" aria-hidden="true">
            {pipeline.legs.map((_, i) => (
              <span key={i} className={`h-1 w-8 rounded-full transition-colors duration-500 ${i <= leg ? 'bg-mark' : 'bg-white/15'}`} />
            ))}
          </div>
        </div>
      </div>
    </section>
  );
}
