import {useState, type MouseEvent} from 'react';
import {brand, nav} from '../content';
import {scrollToHash} from '../lib/scroll';

function go(e: MouseEvent<HTMLAnchorElement>, then?: () => void) {
  const hash = e.currentTarget.getAttribute('href');
  if (!hash?.startsWith('#')) return;
  e.preventDefault();
  then?.();
  scrollToHash(hash);
}

/** A page with one marked line: the mark. */
export function Mark({className = ''}: {className?: string}) {
  return (
    <svg viewBox="0 0 24 24" aria-hidden="true" className={className}>
      <path d="M6 2.5h8.5L19 7v14.5H6Z" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinejoin="round" />
      <rect x="8.5" y="12" width="8" height="3.2" rx="0.6" fill="var(--color-mark)" />
    </svg>
  );
}

/** Splits a headline into its plain parts and the one italic serif word. */
export function Head({parts}: {parts: readonly [string, string, string]}) {
  return (
    <>
      {parts[0]}
      <em className="font-display italic">{parts[1]}</em>
      {parts[2]}
    </>
  );
}

export function Header() {
  const [open, setOpen] = useState(false);
  return (
    <header className="fixed inset-x-0 top-0 z-50 text-white">
      <div className="flex items-center justify-between px-4 pt-4 sm:px-6 sm:pt-5 md:px-[3vw]">
        {/* biome-ignore lint/a11y/useValidAnchor: a real in-page link; go() only smooths the scroll */}
        <a href="#top" onClick={(e) => go(e)} className="flex items-center gap-2" aria-label={`${brand.name} — back to top`}>
          <Mark className="size-6" />
          <span className="font-display text-[1.25rem] tracking-[-0.01em]">{brand.name}</span>
        </a>
        <nav aria-label="Primary" className="hidden items-center gap-7 md:flex">
          {nav.map((item) => (
            <a key={item.href} href={item.href} onClick={(e) => go(e)} className="font-mono text-label text-white/75 uppercase transition-colors duration-200 hover:text-white">
              {item.label}
            </a>
          ))}
          <a href={brand.repo} target="_blank" rel="noreferrer" className="rounded-[4px] bg-paper px-4 py-2.5 font-mono text-label text-ink uppercase transition-colors duration-200 hover:bg-mark">
            GitHub ↗
          </a>
        </nav>
        <button type="button" onClick={() => setOpen((v) => !v)} aria-expanded={open} aria-controls="menu" className="font-mono text-label uppercase md:hidden">
          {open ? 'Close' : 'Menu'}
        </button>
      </div>
      <div id="menu" inert={!open} className={`fixed inset-0 -z-10 flex flex-col justify-center gap-6 bg-ink/95 px-6 backdrop-blur-xl transition-opacity md:hidden ${open ? 'opacity-100' : 'pointer-events-none opacity-0'}`}>
        {nav.map((item, i) => (
          <a key={item.href} href={item.href} onClick={(e) => go(e, () => setOpen(false))} className="flex items-baseline gap-4 font-display text-[1.875rem] tracking-[-0.01em]">
            <span className="font-mono text-label text-mark">0{i + 1}</span>
            {item.label}
          </a>
        ))}
        <a href={brand.repo} target="_blank" rel="noreferrer" className="mt-4 flex items-baseline gap-4 font-display text-[1.875rem]">
          <span className="font-mono text-label text-mark">↗</span>
          GitHub
        </a>
      </div>
    </header>
  );
}

export function Footer() {
  return (
    <footer className="border-t border-white/10 bg-ink px-4 py-8 sm:px-6 md:px-[6vw]">
      <div className="flex flex-col gap-4 font-mono text-label text-paper/50 uppercase md:flex-row md:items-center md:justify-between">
        <span className="flex items-center gap-2 text-white/80">
          <Mark className="size-4" />
          {brand.name} · MIT
        </span>
        <span>Pages shown: FDA Food Code 2026, a US government work in the public domain</span>
        {/* biome-ignore lint/a11y/useValidAnchor: a real in-page link; go() only smooths the scroll */}
        <a href="#top" onClick={(e) => go(e)} className="hover:text-white">
          Back to the top ↑
        </a>
      </div>
    </footer>
  );
}
