import { Header, Logo, NAV } from "./components/Header";
import { ButtonLink, CONTAINER } from "./components/ui";
import { Approach } from "./sections/Approach";
import { Evaluation } from "./sections/Evaluation";
import { Hero } from "./sections/Hero";
import { Learning } from "./sections/Learning";
import { Problem } from "./sections/Problem";
import { Project } from "./sections/Project";
import { Roadmap } from "./sections/Roadmap";
import { Simulator } from "./sections/Simulator";
import { Team } from "./sections/Team";
import { useContent } from "./useContent";
import { useReveal } from "./useReveal";
import type { SiteContent } from "../../shared/content";

/**
 * The whole page: take the content (embedded in the built page, or loaded from the API in development), then render
 * the sections top to bottom (A to Z).
 */
export default function App({ initial }: { initial?: SiteContent }) {
  const state = useContent(initial);
  useReveal(state.status === "ready");

  if (state.status !== "ready") {
    return (
      <main className="flex min-h-screen items-center justify-center px-5 text-center" aria-live="polite">
        {state.status === "loading" ? (
          <p className="text-muted">Loading…</p>
        ) : (
          <div>
            <p className="text-xl font-medium">The page content could not be loaded.</p>
            <p className="mt-2 text-muted">{state.message}. Is the server running (`npm run dev` in site/)?</p>
          </div>
        )}
      </main>
    );
  }

  const c = state.content;
  const names = c.credits.people.map((p) => p.name).join(" and ");
  return (
    <>
      <a href="#problem" className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-50 focus:bg-surface focus:px-4 focus:py-2">
        Skip to content
      </a>
      <Header repo={c.project.repo} lookout={c.project.lookout} />
      <main>
        <Hero project={c.project} />
        <Problem problem={c.problem} summary={c.project.summary} stats={c.project.stats} />
        <Approach content={c} />
        <Simulator simulator={c.simulator} lookout={c.project.lookout} />
        <Learning learning={c.learning} />
        <Evaluation evaluation={c.evaluation} />
        <Roadmap roadmap={c.roadmap} limitations={c.limitations} updated={c.updated} />
        <Project content={c} />
        <Team credits={c.credits} />

        {/* The closing band: one sentence, one action. */}
        <section className="topo bg-panel">
          <div className={`${CONTAINER} py-24 text-center sm:py-32`}>
            <div data-reveal>
              <h2 className="display mx-auto max-w-4xl text-balance">Replay a fire on real Lebanese terrain</h2>
              <div className="mt-10 flex flex-col justify-center gap-3 sm:flex-row">
                <ButtonLink href="/simulator/">Launch simulator</ButtonLink>
                <ButtonLink href={c.project.lookout} variant="secondary">Open Lookout</ButtonLink>
                <ButtonLink href={c.project.repo} variant="secondary">
                  Open source on GitHub
                </ButtonLink>
              </div>
            </div>
          </div>
        </section>
      </main>

      <footer className="console-dark bg-bg">
        <div className={`${CONTAINER} grid gap-12 pt-20 pb-24 md:grid-cols-[2fr_1fr_1fr]`}>
          <div>
            <a href="#top" aria-label="Backburn, back to top" className="inline-block">
              <Logo />
            </a>
            <p className="mt-5 max-w-md text-lg leading-snug">{c.project.tagline}</p>
          </div>
          <nav aria-label="Footer">
            <p className="text-sm font-medium text-muted uppercase">On this page</p>
            <ul className="mt-4">
              {NAV.map((n) => (
                <li key={n.id}>
                  <a href={`#${n.id}`} className="inline-block py-1.5 transition-colors hover:text-accent-ink">
                    {n.label}
                  </a>
                </li>
              ))}
            </ul>
          </nav>
          <div>
            <p className="text-sm font-medium text-muted uppercase">Project</p>
            <ul className="mt-4">
              <li>
                <a href="/simulator/" className="inline-block py-1.5 transition-colors hover:text-accent-ink">
                  Launch simulator
                </a>
              </li>
              <li>
                <a href={c.project.lookout} className="inline-block py-1.5 transition-colors hover:text-accent-ink">
                  Open Lookout
                </a>
              </li>
              <li>
                <a href={c.project.repo} className="inline-block py-1.5 transition-colors hover:text-accent-ink">
                  Open source on GitHub (AGPL-3.0)
                </a>
              </li>
              <li>
                <a href="#evaluation" className="inline-block py-1.5 transition-colors hover:text-accent-ink">
                  Current results
                </a>
              </li>
              <li>
                <a href="#project" className="inline-block py-1.5 transition-colors hover:text-accent-ink">
                  Versions and stack
                </a>
              </li>
            </ul>
          </div>
        </div>
        <div className={`${CONTAINER} flex flex-col gap-1 py-6 text-sm sm:flex-row sm:justify-between`}>
          <p>© 2026 {names}</p>
          <p>Last updated {c.updated}</p>
        </div>
      </footer>
    </>
  );
}
