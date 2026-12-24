import {useEffect, useRef} from 'react';
import {hero} from '../content';
import {useReducedMotion} from '../hooks/useReducedMotion';
import {clamp, easeOutCubic, lerp, pinProgress, range} from '../lib/math';
import {onFrame} from '../lib/scroll';

/**
 * The stack. Six layers rendered from the FDA Food Code itself
 * (site/scripts/make_media.py), stacked and pinned; one scroll range moves
 * each at its own rate:
 *
 *   0.00 – 0.12  paper dust drifts off the lens
 *   0.05 – 0.33  CITEWISE resolves over the wall of all 727 pages, holds,
 *                and yields before the page arrives under it
 *   0.08 – 0.50  the page counter runs through the whole code
 *   0.30 – 0.58  page 91 climbs out of the heap, its rule already marked;
 *                the two near pages close in from the sides
 *   0.58 – 0.86  the answer card lands and holds: question, answer, page
 *   0.86 – 1.00  everything climbs away and the shadowed sheets swallow the
 *                frame to ink, which is where the page continues
 *
 * A thin HUD rides on top: pages searched, the cited page, the question.
 */

const STAGE_VH = 480;

type LayerName = 'wall' | 'page' | 'heap' | 'edges' | 'near' | 'ground';
const ORDER: LayerName[] = ['wall', 'page', 'heap', 'edges', 'near', 'ground'];

/** All layers share one crop, so they stay registered at every viewport. */
const FIT = 'absolute inset-0 size-full object-cover object-center';

type Mote = {x: number; y: number; r: number; s: number; a: number};

export function Stack() {
  const rootRef = useRef<HTMLElement>(null);
  const layerRefs = useRef<Partial<Record<LayerName, HTMLDivElement>>>({});
  const veilRef = useRef<HTMLDivElement>(null);
  const dustRef = useRef<HTMLCanvasElement>(null);
  const titleRef = useRef<HTMLDivElement>(null);
  const hudRef = useRef<HTMLDivElement>(null);
  const countRef = useRef<HTMLSpanElement>(null);
  const citeRef = useRef<HTMLSpanElement>(null);
  const cardRef = useRef<HTMLDivElement>(null);
  const qRef = useRef<HTMLDivElement>(null);
  const reduced = useReducedMotion();
  const reducedRef = useRef(reduced);
  reducedRef.current = reduced;

  // Dust canvas size.
  useEffect(() => {
    const c = dustRef.current!;
    const sync = () => {
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      c.width = Math.round(c.clientWidth * dpr);
      c.height = Math.round(c.clientHeight * dpr);
    };
    sync();
    const ro = new ResizeObserver(sync);
    ro.observe(c);
    return () => ro.disconnect();
  }, []);

  useEffect(() => {
    const canvas = dustRef.current!;
    const ctx = canvas.getContext('2d')!;
    let seed = 11;
    const rand = () => {
      seed = (seed * 16807) % 2147483647;
      return seed / 2147483647;
    };
    const motes: Mote[] = Array.from({length: 120}, () => ({x: rand(), y: rand(), r: 0.4 + rand() * 1.4, s: 0.3 + rand(), a: 0.15 + rand() * 0.5}));
    let lastP = -1;
    let lastTime = 0;

    const set = (name: LayerName, y: number, scale = 1, opacity = 1) => {
      const el = layerRefs.current[name];
      if (!el) return;
      el.style.transform = `translate3d(0, ${y}vh, 0) scale(${scale})`;
      el.style.opacity = String(opacity);
    };

    return onFrame((time) => {
      const dt = lastTime ? Math.min(0.1, (time - lastTime) / 1000) : 1 / 60;
      lastTime = time;
      const root = rootRef.current;
      if (!root) return;
      const {p, rect} = pinProgress(root);
      if (rect.bottom < 0) return;

      // Dust drifts every frame while it's visible.
      const veil = 1 - range(p, 0, 0.12);
      if (veil > 0.001) {
        const w = canvas.clientWidth;
        const h = canvas.clientHeight;
        const dpr = canvas.width / Math.max(1, w);
        ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
        ctx.clearRect(0, 0, w, h);
        ctx.fillStyle = '#e9e6df';
        for (const m of motes) {
          if (!reducedRef.current) {
            m.x += 0.006 * m.s * dt;
            m.y -= 0.004 * m.s * dt;
            if (m.x > 1) m.x -= 1;
            if (m.y < 0) m.y += 1;
          }
          ctx.globalAlpha = m.a * veil;
          ctx.beginPath();
          ctx.arc(m.x * w, (m.y - p * 0.6) * h, m.r * (1 + p * 4), 0, Math.PI * 2);
          ctx.fill();
        }
        ctx.globalAlpha = 1;
      }

      if (Math.abs(p - lastP) < 0.00005) return;
      lastP = p;

      const exit = range(p, 0.86, 1);
      const settle = easeOutCubic(range(p, 0, 0.5));

      // Veil clears upward.
      veilRef.current!.style.opacity = String(veil);
      veilRef.current!.style.transform = `translate3d(0, ${-range(p, 0, 0.12) * 24}vh, 0) scale(${1 + range(p, 0, 0.12) * 0.25})`;
      canvas.style.opacity = String(veil);

      // Far → near, each faster than the one behind it.
      set('wall', lerp(0, -6, p), lerp(1.12, 1, settle));
      const rise = easeOutCubic(range(p, 0.3, 0.58));
      set('page', lerp(64, 0, rise) - exit * 14, lerp(0.94, 1, rise));
      set('heap', lerp(10, 0, settle) - exit * 28);
      const rim = easeOutCubic(range(p, 0.3, 0.58));
      set('edges', -exit * 44, lerp(1.5, 1, rim), rim);
      const up = easeOutCubic(range(p, 0.36, 0.62));
      set('near', lerp(30, 0, up) - exit * 60, 1, clamp(up * 2));
      const ground = easeOutCubic(range(p, 0.34, 0.6));
      set('ground', lerp(36, 0, ground) - exit * 80);

      // Title: resolves (tracking closes in), holds, then yields to the page.
      const tIn = easeOutCubic(range(p, 0.05, 0.15));
      const tOut = range(p, 0.27, 0.33);
      const title = titleRef.current!;
      title.style.opacity = String(tIn * (1 - tOut));
      title.style.letterSpacing = `${lerp(0.22, -0.03, tIn)}em`;
      title.style.transform = `translate3d(0, ${-p * 8}vh, 0)`;
      title.style.filter = tIn < 0.99 ? `blur(${(1 - tIn) * 10}px)` : '';

      // The answer lands once the page is up, and leaves with the stage.
      const cIn = easeOutCubic(range(p, 0.58, 0.66));
      const cOut = range(p, 0.84, 0.9);
      const card = cardRef.current!;
      card.style.opacity = String(cIn * (1 - cOut));
      card.style.transform = `translate3d(0, ${lerp(3, 0, cIn) - cOut * 6}vh, 0)`;
      // The HUD's question gives way to the card, which carries it from here.
      qRef.current!.style.opacity = String(1 - cIn);

      // HUD.
      hudRef.current!.style.opacity = String(range(p, 0.02, 0.1) * (1 - range(p, 0.84, 0.9)));
      countRef.current!.textContent = String(Math.round(range(p, 0.08, 0.5) * hero.pages));
      citeRef.current!.textContent = rise > 0.97 ? `p. ${hero.page}` : 'p. —';
    });
  }, []);

  const layer = (name: LayerName) => (
    <div
      key={name}
      ref={(el) => {
        if (el) layerRefs.current[name] = el;
      }}
      className="absolute inset-0 will-change-transform"
    >
      <picture>
        <source media="(max-width: 767px)" srcSet={`/layers/m/${name}.webp`} />
        <img src={`/layers/d/${name}.webp`} alt="" aria-hidden="true" className={FIT} decoding="async" fetchPriority={name === 'wall' ? 'high' : 'auto'} />
      </picture>
      {/* The nearest sheets carry an ink apron below them, so when they
          climb they fill the screen and hand straight over to the page below. */}
      {name === 'ground' && <div className="absolute inset-x-0 top-full h-[110vh] bg-ink" />}
    </div>
  );

  return (
    <section id="top" ref={rootRef} aria-label="Citewise finds the page" className="relative" style={{height: `${STAGE_VH}svh`}}>
      <div className="sticky top-0 h-screen-s overflow-hidden bg-ink">
        {ORDER.slice(0, 1).map((n) => layer(n))}

        {/* Title sits over the wall, before the page arrives. */}
        <div ref={titleRef} className="pointer-events-none absolute inset-x-0 top-[22%] px-4 text-center md:top-[20%]" style={{opacity: 0}}>
          <h1 className="font-display text-hero font-medium text-white [text-shadow:0_4px_40px_rgb(0_0_0/0.7)]">{hero.title}</h1>
          <p className="mt-5 font-display text-lead text-paper/90 italic [text-shadow:0_2px_20px_rgb(0_0_0/0.9)]">
            {hero.kicker}, {hero.sub}
          </p>
        </div>

        {ORDER.slice(1).map((n) => layer(n))}

        {/* The answer, as Citewise gives it. */}
        <div
          ref={cardRef}
          className="absolute inset-x-4 bottom-[5%] rounded-[6px] bg-ink-2/92 p-5 ring-1 ring-white/12 backdrop-blur-md sm:inset-x-6 md:right-auto md:bottom-[13%] md:left-[4vw] md:w-[min(26rem,28vw)] md:p-6"
          style={{opacity: 0}}
        >
          <p className="font-mono text-label text-paper/60 uppercase">Q · {hero.question}</p>
          <p className="mt-3 font-display text-[1.25rem] leading-snug text-white md:text-[1.5rem]">{hero.answer}</p>
          <p className="mt-4 inline-flex items-center gap-2 rounded-[3px] bg-mark px-2 py-1 font-mono text-[0.6875rem] tracking-[0.04em] text-ink">
            {hero.file} · p. {hero.page}
          </p>
        </div>

        {/* Paper dust on the lens. */}
        <div
          ref={veilRef}
          aria-hidden="true"
          className="pointer-events-none absolute inset-0"
          style={{
            background:
              'radial-gradient(60% 50% at 30% 40%, rgba(233,230,223,0.16), transparent 70%), radial-gradient(50% 60% at 75% 60%, rgba(160,166,178,0.14), transparent 70%), radial-gradient(80% 80% at 50% 50%, rgba(15,18,24,0.9), rgba(7,9,13,0.97))',
          }}
        >
          <div className="absolute inset-x-0 top-1/2 -translate-y-1/2 px-6 text-center">
            <p className="font-mono text-label text-paper/80 uppercase">{hero.kicker}</p>
            <p className="mt-3 font-display text-[1.5rem] text-white/90 italic">{hero.veil}</p>
            <span aria-hidden="true" className="mt-6 inline-block animate-bounce text-paper/70 motion-reduce:animate-none">
              ↓
            </span>
          </div>
        </div>
        {/* biome-ignore lint/a11y/noAriaHiddenOnFocusable: a canvas without tabIndex can't take focus */}
        <canvas ref={dustRef} aria-hidden="true" className="pointer-events-none absolute inset-0 size-full" />

        {/* HUD. */}
        <div ref={hudRef} aria-hidden="true" className="pointer-events-none absolute inset-4 font-mono text-[0.625rem] tracking-[0.14em] text-paper/75 uppercase sm:inset-6 md:text-label" style={{opacity: 0}}>
          <div className="brackets absolute inset-0 text-paper/35" />
          <div className="absolute top-16 left-3 space-y-1 md:top-20 md:left-4">
            <p>
              <span ref={countRef} className="text-white tabular-nums">
                0
              </span>{' '}
              / {hero.pages} pages
            </p>
            <p className="text-paper/50">Searched</p>
          </div>
          <div className="absolute top-16 right-3 space-y-1 text-right md:top-20 md:right-4">
            <p>
              Cited <span ref={citeRef} className="text-mark tabular-nums">p. —</span>
            </p>
            <p className="text-paper/50">{hero.corpus}</p>
          </div>
          <div ref={qRef} className="absolute bottom-3 left-3 max-w-[60%] normal-case tracking-[0.04em] max-md:hidden md:bottom-4 md:left-4">Q · {hero.question}</div>
          <div className="absolute right-3 bottom-3 flex items-center gap-2 md:right-4 md:bottom-4">
            Scroll <span className="inline-block animate-bounce motion-reduce:animate-none">↓</span>
          </div>
        </div>
      </div>
    </section>
  );
}
