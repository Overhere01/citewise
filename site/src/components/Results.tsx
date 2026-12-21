import {results} from '../content';
import {useReveals} from '../hooks/useReveals';
import {Head} from './Chrome';

/** Three measured results from the latest eval run, each with its caveat. */
export function Results() {
  const ref = useReveals<HTMLElement>();
  return (
    <section ref={ref} id="results" aria-labelledby="results-title" className="relative bg-ink px-4 py-28 sm:px-6 md:px-[6vw] md:py-40">
      <div className="flex flex-col gap-3 md:flex-row md:items-end md:justify-between" data-reveal>
        <div>
          <p className="font-mono text-label text-mark uppercase">{results.eyebrow}</p>
          <h2 id="results-title" className="mt-4 font-display text-display text-white">
            <Head parts={results.heading} />
          </h2>
        </div>
        <p className="max-w-[34rem] font-mono text-label text-paper/50 uppercase md:text-right">{results.note}</p>
      </div>

      <ol className="mt-14 grid gap-4 md:mt-20 md:grid-cols-3 md:gap-5">
        {results.items.map((m, i) => (
          <li
            key={m.name}
            data-reveal
            style={{transitionDelay: `${i * 110}ms`}}
            className={`flex flex-col rounded-[8px] p-6 ring-1 md:p-8 ${m.featured ? 'bg-ink-2 ring-mark/50' : 'bg-ink-2/60 ring-white/10'}`}
          >
            <h3 className="font-mono text-label text-paper/70 uppercase">{m.name}</h3>
            <p className="mt-6 flex flex-wrap items-baseline gap-x-3">
              <span className="font-display text-[4rem] leading-none tracking-[-0.03em] text-white tabular-nums">{m.value}</span>
              <span className={`font-display text-[1.25rem] italic ${m.featured ? 'text-mark' : 'text-paper/70'}`}>{m.unit}</span>
            </p>
            <ul className="mt-8 space-y-3 border-t border-white/10 pt-6">
              {m.lines.map((l) => (
                <li key={l} className="flex gap-3 text-[0.9375rem] leading-relaxed text-paper/80">
                  <span aria-hidden="true" className="mt-2.5 size-1 shrink-0 rounded-full bg-mark" />
                  {l}
                </li>
              ))}
            </ul>
          </li>
        ))}
      </ol>
    </section>
  );
}
