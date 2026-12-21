import {useEffect, useRef} from 'react';
import {answers} from '../content';
import {clamp, pinProgress, range} from '../lib/math';
import {onFrame} from '../lib/scroll';
import {Head} from './Chrome';

/**
 * Real answers, as a reel of cited pages. The section pins and the reel
 * slides sideways with the scroll; the card nearest the focus line is in
 * focus, the rest dim back, and each page drifts against its frame.
 */

const SECTION_VH = 340;

export function Answers() {
  const rootRef = useRef<HTMLElement>(null);
  const trackRef = useRef<HTMLOListElement>(null);
  const cardRefs = useRef<HTMLLIElement[]>([]);
  const imgRefs = useRef<HTMLImageElement[]>([]);
  const barRef = useRef<HTMLSpanElement>(null);
  const countRef = useRef<HTMLSpanElement>(null);

  useEffect(() => {
    let lastP = -1;
    return onFrame(() => {
      const root = rootRef.current;
      const track = trackRef.current;
      if (!root || !track) return;
      const {p, rect, vh} = pinProgress(root);
      if (rect.bottom < 0 || rect.top > vh) return;
      if (Math.abs(p - lastP) < 0.00005) return;
      lastP = p;

      const vw = window.innerWidth;
      const k = range(p, 0.04, 0.96);
      // offsetLeft is the untransformed layout position, so this is stable
      // while the track itself is being translated.
      const travel = Math.max(0, track.offsetLeft + track.scrollWidth - vw * 0.94);
      track.style.transform = `translate3d(${-k * travel}px, 0, 0)`;

      let nearest = 0;
      let best = Infinity;
      cardRefs.current.forEach((card, i) => {
        const r = card.getBoundingClientRect();
        const off = (r.left + r.width / 2 - vw * 0.62) / vw; // focus line right of centre
        const a = clamp(Math.abs(off) * 1.6);
        card.style.opacity = String(1 - a * 0.55);
        card.style.transform = `scale(${1 - a * 0.07})`;
        imgRefs.current[i].style.transform = `translate3d(0, ${off * -40}px, 0) scale(1.12)`;
        if (Math.abs(off) < best) {
          best = Math.abs(off);
          nearest = i;
        }
      });
      barRef.current!.style.transform = `scaleX(${k})`;
      countRef.current!.textContent = `0${nearest + 1}`;
    });
  }, []);

  return (
    <section ref={rootRef} id="answers" aria-labelledby="answers-title" className="relative bg-ink" style={{height: `${SECTION_VH}svh`}}>
      <div className="sticky top-0 flex h-screen-s flex-col justify-center overflow-hidden pt-16 md:flex-row md:items-center md:justify-start md:pt-0">
        {/* On desktop the cards slide under this column; its ink ground fades out to the right. */}
        <div className="relative z-10 shrink-0 px-4 sm:px-6 md:flex md:w-[38vw] md:flex-col md:justify-center md:self-stretch md:bg-[linear-gradient(90deg,var(--color-ink)_82%,transparent)] md:pr-[6vw] md:pl-[6vw]">
          <p className="font-mono text-label text-mark uppercase">{answers.eyebrow}</p>
          <h2 id="answers-title" className="mt-4 font-display text-display text-white">
            <Head parts={answers.heading} />
          </h2>
          <p className="mt-5 max-w-[27rem] text-body text-paper/70 max-md:hidden">{answers.body}</p>
          <div className="mt-8 flex items-center gap-4 font-mono text-label text-paper/60 uppercase max-md:hidden" aria-hidden="true">
            <span>
              <span ref={countRef} className="text-white">
                01
              </span>{' '}
              / 0{answers.items.length}
            </span>
            <span className="relative h-px w-32 bg-white/15">
              <span ref={barRef} className="absolute inset-0 origin-left bg-mark" style={{transform: 'scaleX(0)'}} />
            </span>
          </div>
        </div>

        <ol ref={trackRef} className="mt-6 flex gap-5 pl-4 will-change-transform sm:pl-6 md:mt-0 md:gap-7 md:pl-0">
          {answers.items.map((item, i) => (
            <li
              key={item.question}
              ref={(el) => {
                if (el) cardRefs.current[i] = el;
              }}
              className="w-[74vw] shrink-0 origin-bottom sm:w-[44vw] md:w-[clamp(17rem,25vw,24rem)]"
            >
              <figure>
                <div className="relative aspect-[3/4] overflow-hidden rounded-[6px] bg-ink-2 max-md:aspect-[4/3]">
                  <img
                    ref={(el) => {
                      if (el) imgRefs.current[i] = el;
                    }}
                    src={item.image}
                    alt={item.alt}
                    width={840}
                    height={1120}
                    loading="lazy"
                    decoding="async"
                    className="size-full object-cover object-top will-change-transform"
                  />
                  <span className={`absolute top-3 left-3 rounded-[3px] px-2 py-1 font-mono text-[0.625rem] tracking-[0.14em] uppercase ${item.refusal ? 'bg-ink/80 text-white' : 'bg-mark text-ink'}`}>
                    {item.cite}
                  </span>
                  <span className="absolute top-3 right-3 rounded-[3px] bg-ink/80 px-2 py-1 font-mono text-[0.625rem] tracking-[0.14em] text-white tabular-nums">
                    {item.seconds.toFixed(1)} s
                  </span>
                </div>
                <figcaption className="mt-4 flex gap-4">
                  <span className="font-mono text-label text-mark">0{i + 1}</span>
                  <span>
                    <span className="block text-[0.9375rem] leading-snug font-medium text-white">{item.question}</span>
                    <span className={`mt-2 block font-display text-[1.0625rem] leading-snug ${item.refusal ? 'text-paper italic' : 'text-paper/75'}`}>{item.answer}</span>
                  </span>
                </figcaption>
              </figure>
            </li>
          ))}
        </ol>
      </div>
    </section>
  );
}
