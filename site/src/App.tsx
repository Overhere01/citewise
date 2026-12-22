import {useEffect} from 'react';
import {Answers} from './components/Answers';
import {Footer, Header} from './components/Chrome';
import {Install} from './components/Install';
import {Pipeline} from './components/Pipeline';
import {Results} from './components/Results';
import {Stack} from './components/Stack';
import {useReducedMotion} from './hooks/useReducedMotion';
import {startScroll} from './lib/scroll';

export default function App() {
  const reduced = useReducedMotion();
  useEffect(() => startScroll(reduced), [reduced]);

  return (
    <>
      <Header />
      <main>
        <Stack />
        <Answers />
        <Pipeline />
        <Results />
        <Install />
      </main>
      <Footer />
    </>
  );
}
