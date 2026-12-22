/**
 * Every word on the page. All facts come from the project itself:
 * README.md, src/query.py, and the Food Code eval run of 13 Dec 2026
 * (eval/runs-foodcode-questions/20261213-174017_qwen3_8b.json).
 * The answers below are Citewise's own, with the bracketed citation moved
 * into its own chip. Update the numbers here when a newer run replaces it.
 */

export const brand = {
  name: 'Citewise',
  repo: 'https://github.com/Overhere01/citewise',
};

export const nav = [
  {label: 'Answers', href: '#answers'},
  {label: 'How it finds the page', href: '#pipeline'},
  {label: 'Results', href: '#results'},
  {label: 'Install', href: '#install'},
];

export const hero = {
  title: 'Citewise',
  kicker: 'Answers from your own PDFs',
  veil: 'Scroll to find the page',
  sub: 'with the page they came from',
  corpus: 'FDA Food Code 2026',
  pages: 727,
  question: 'What temperature does poultry need to be cooked to?',
  answer: 'Poultry must be cooked to 74°C (165°F) or above for less than 1 second (instantaneous).',
  file: 'fda-food-code-2026.pdf',
  page: 91,
};

export const answers = {
  eyebrow: 'Answers',
  heading: ['Every answer brings its ', 'page', '.'] as const,
  body: 'Four answers Citewise gave in its latest 50-question eval, with the page each one cites. The Food Code doesn’t cover the fourth question, so Citewise says so instead of guessing.',
  items: [
    {
      question: 'Can a cook wear nail polish while working with exposed food?',
      answer: 'No, a *FOOD EMPLOYEE may not wear fingernail polish or artificial fingernails when working with exposed *FOOD.',
      cite: 'p. 70',
      seconds: 5.7,
      image: '/media/cards/a1-polish.webp',
      alt: 'Page 70 of the FDA Food Code, with the rule on fingernail polish marked.',
    },
    {
      question: 'How cold must refrigerated food that needs temperature control be kept?',
      answer: 'Refrigerated food that needs temperature control must be kept at 5°C (41°F) or less.',
      cite: 'p. 100',
      seconds: 6.0,
      image: '/media/cards/a2-cold.webp',
      alt: 'Page 100 of the FDA Food Code, with the 5°C (41°F) cold-holding line marked.',
    },
    {
      question: 'How long must shellfish tags be kept?',
      answer: 'Shellfish tags must be kept for 90 days.',
      cite: 'p. 80, 435',
      seconds: 6.2,
      image: '/media/cards/a3-shellfish.webp',
      alt: 'Page 80 of the FDA Food Code, with the 90-day shellfish tag rule marked.',
    },
    {
      question: 'What is the federal minimum wage for food service workers?',
      answer: 'The documents provided don’t cover this.',
      cite: 'No page',
      seconds: 5.1,
      image: '/media/cards/a4-refusal.webp',
      alt: 'Pages of the FDA Food Code, none of them marked.',
      refusal: true,
    },
  ],
};

/** The query pipeline, in drawing order (src/query.py). */
export const pipeline = {
  eyebrow: 'How it finds the page',
  heading: ['727 pages to one ', 'citation', '.'] as const,
  lesson: {label: 'Step through a real search', href: '/how-citewise-works.html#theme=dark'},
  legs: [
    {
      step: 'Search',
      title: 'Two searches, fused',
      body: 'Vector search finds paraphrases; keyword search (BM25) finds exact terms like “chlorine”. Each proposes 20 excerpts, and the two rankings are fused.',
      unit: 'excerpts',
    },
    {
      step: 'Re-rank',
      title: 'A second, closer read',
      body: 'A cross-encoder, bge-reranker-base, reads the question with each candidate and orders them by how well they answer it.',
      unit: 'pages',
    },
    {
      step: 'Whole pages',
      title: 'The best 8 pages, in full',
      body: 'Search runs on small chunks, but the model reads each match’s whole page, so a rule split across two chunks still arrives intact.',
      unit: 'pages',
    },
    {
      step: 'Answer',
      title: 'Answer and cite, or refuse',
      body: 'The answer model (qwen3:8b by default) answers from those pages only, citing file and page. If they don’t cover it: “The documents provided don’t cover this.”',
      unit: 'answer',
    },
  ],
};

export const results = {
  eyebrow: 'Results',
  heading: ['', 'Measured', ' on 50 questions.'] as const,
  note: 'Food Code eval · 13 Dec 2026 · qwen3:8b, thinking off · graded by gemma3:27b',
  items: [
    {
      name: 'Out of scope',
      value: '10/10',
      unit: 'refused',
      lines: [
        'Minimum wage, tip pooling, fire extinguishers and seven more questions the Food Code doesn’t cover',
        'Each one got “The documents provided don’t cover this.”',
        '1 of the 40 answerable questions was refused by mistake',
      ],
    },
    {
      name: 'Citations',
      value: '100%',
      unit: 'valid',
      featured: true,
      lines: [
        'Every page it cited was a page it had actually read',
        'The page holding the answer was retrieved for 38 of 40',
        'It cited that exact page in 27 of 40; the others cite a different page it had read',
      ],
    },
    {
      name: 'Speed',
      value: '6.4',
      unit: 'seconds, median',
      lines: ['90% of answers in 8.3 seconds or less', 'All 50 answered in 5 min 40 s', 'Turn thinking on for slower, more careful answers'],
    },
  ],
};

export const install = {
  eyebrow: 'Install',
  heading: ['Runs on your Mac. ', 'Nothing', ' leaves it.'] as const,
  body: 'Your PDFs, the index and the models stay on the machine, and it works offline once set up. Free and open source, MIT licensed.',
  needs: ['A Mac with Apple Silicon', 'Homebrew, with uv', 'Ollama', 'LM Studio (optional)'],
  ways: [
    {name: 'The app', body: 'Double-click Citewise.command. It opens at localhost:8501, with pages to ask, manage documents and run evals.'},
    {name: 'The command line', body: 'uv run python src/query.py "your question"'},
    {name: 'Claude, over MCP', body: 'Ask from Claude Desktop or Claude Code. The answer and short excerpts then go to Claude; the documents stay here.'},
  ],
  commands: [
    'git clone https://github.com/Overhere01/citewise.git',
    'cd citewise',
    'uv sync',
    'ollama pull qwen3:8b',
    'ollama pull nomic-embed-text',
    'cp .env.example .env',
    'uv run python src/ingest.py',
  ],
  ingestNote: 'Ingest takes about 4 minutes for the Food Code. Then: uv run streamlit run app.py',
};
