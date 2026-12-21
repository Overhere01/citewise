import {useState} from 'react';
import {brand, install} from '../content';
import {useReveals} from '../hooks/useReveals';
import {Head} from './Chrome';

/**
 * Install. What it needs and the three ways to ask on one side; the setup
 * commands from the README on the other, with a copy button.
 */
export function Install() {
  const ref = useReveals<HTMLElement>();
  const [copied, setCopied] = useState(false);

  const copy = async () => {
    try {
      await navigator.clipboard.writeText(install.commands.join('\n'));
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      setCopied(false);
    }
  };

  return (
    <section ref={ref} id="install" aria-labelledby="install-title" className="relative overflow-hidden bg-ink px-4 pb-28 sm:px-6 md:px-[6vw] md:pb-40">
      {/* A page edge rising at the bottom — the hero, bookended. */}
      <div aria-hidden="true" className="pointer-events-none absolute -bottom-[64vw] left-1/2 size-[90vw] -translate-x-1/2 rounded-full bg-[radial-gradient(circle_at_50%_30%,rgba(233,230,223,0.14),rgba(233,230,223,0.03)_55%,transparent_70%)]" />

      <div className="relative grid gap-12 border-t border-white/10 pt-20 md:grid-cols-2 md:gap-16 md:pt-28">
        <div data-reveal className="min-w-0">
          <p className="font-mono text-label text-mark uppercase">{install.eyebrow}</p>
          <h2 id="install-title" className="mt-4 font-display text-display text-white">
            <Head parts={install.heading} />
          </h2>
          <p className="mt-5 max-w-[30rem] text-body text-paper/70">{install.body}</p>

          <p className="mt-10 font-mono text-label text-paper/50 uppercase">Needs</p>
          <ul className="mt-3 flex flex-wrap gap-2">
            {install.needs.map((n) => (
              <li key={n} className="brackets px-3 py-2 text-[0.875rem] text-white/25">
                <span className="text-paper/85">{n}</span>
              </li>
            ))}
          </ul>

          <p className="mt-10 font-mono text-label text-paper/50 uppercase">Three ways to ask</p>
          <ol className="mt-3 space-y-4">
            {install.ways.map((w, i) => (
              <li key={w.name} className="flex gap-4">
                <span className="font-mono text-label text-mark">0{i + 1}</span>
                <span>
                  <span className="block font-display text-[1.125rem] text-white">{w.name}</span>
                  <span className="mt-1 block text-[0.9375rem] leading-relaxed text-paper/70">{w.body}</span>
                </span>
              </li>
            ))}
          </ol>
        </div>

        <div data-reveal className="min-w-0 self-start">
          <div className="overflow-hidden rounded-[8px] bg-ink-2 ring-1 ring-white/12">
            <div className="flex items-center justify-between border-b border-white/10 px-5 py-3">
              <span className="font-mono text-label text-paper/60 uppercase">Terminal</span>
              <button type="button" onClick={copy} className="rounded-[4px] px-3 py-1.5 font-mono text-label text-white uppercase ring-1 ring-white/20 transition-colors duration-200 hover:bg-paper hover:text-ink">
                {copied ? 'Copied' : 'Copy'}
              </button>
            </div>
            <pre className="overflow-x-auto px-5 py-5 font-mono text-[0.8125rem] leading-[1.9] text-paper/90">
              {install.commands.map((c) => (
                <span key={c} className="block">
                  <span className="text-paper/35 select-none">$ </span>
                  {c}
                </span>
              ))}
            </pre>
          </div>
          <p className="mt-4 text-[0.875rem] text-paper/60">{install.ingestNote}</p>
          <p role="status" className="sr-only">
            {copied ? 'Commands copied' : ''}
          </p>
          <a href={brand.repo} target="_blank" rel="noreferrer" className="mt-8 block rounded-[4px] bg-paper px-5 py-4 text-center font-mono text-label text-ink uppercase transition-colors duration-200 hover:bg-mark">
            Read the README on GitHub ↗
          </a>
        </div>
      </div>
    </section>
  );
}
