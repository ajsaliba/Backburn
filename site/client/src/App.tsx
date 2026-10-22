import { Header, Logo, NAV } from "./components/Header";
import { CONTAINER } from "./components/ui";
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

/** The whole page: load the content from the API, then render the sections top to bottom (A to Z). */
export default function App() {
  const state = useContent();

  if (state.status !== "ready") {
    return (
      <main className="flex min-h-screen items-center justify-center px-5 text-center" aria-live="polite">
        {state.status === "loading" ? (
          <p className="text-muted">Loading…</p>
        ) : (
          <div>
            <p className="font-serif text-2xl">The page content could not be loaded.</p>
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
      <a
        href="#problem"
        className="sr-only focus:not-sr-only focus:fixed focus:top-3 focus:left-3 focus:z-50 focus:rounded-lg focus:bg-surface focus:px-4 focus:py-2"
      >
        Skip to content
      </a>
      <Header repo={c.project.repo} />
      <main>
        <Hero project={c.project} />
        <Problem problem={c.problem} summary={c.project.summary} />
        <Approach pipeline={c.pipeline} />
        <Simulator simulator={c.simulator} />
        <Learning learning={c.learning} />
        <Evaluation evaluation={c.evaluation} />
        <Roadmap roadmap={c.roadmap} limitations={c.limitations} updated={c.updated} />
        <Project content={c} />
        <Team credits={c.credits} repo={c.project.repo} />
      </main>

      <footer className="mt-10 border-t border-line-soft">
        <div className={`${CONTAINER} grid gap-10 py-14 md:grid-cols-[1.5fr_1fr_1fr]`}>
          <div>
            <Logo />
            <p className="mt-4 max-w-sm leading-relaxed text-muted">{c.project.tagline}</p>
          </div>
          <nav aria-label="Footer">
            <p className="text-sm font-medium text-faint">On this page</p>
            <ul className="mt-4 grid grid-cols-2 gap-x-6 gap-y-2.5 text-muted">
              {NAV.map((n) => (
                <li key={n.id}>
                  <a href={`#${n.id}`} className="hover:text-fg">
                    {n.label}
                  </a>
                </li>
              ))}
            </ul>
          </nav>
          <div>
            <p className="text-sm font-medium text-faint">Project</p>
            <ul className="mt-4 space-y-2.5 text-muted">
              <li>
                <a href={c.project.repo} className="hover:text-fg">
                  Source on GitHub
                </a>
              </li>
              <li>
                <a href="#evaluation" className="hover:text-fg">
                  Current results
                </a>
              </li>
              <li>
                <a href="#project" className="hover:text-fg">
                  Versions and stack
                </a>
              </li>
            </ul>
          </div>
        </div>
        <div className={`${CONTAINER} flex flex-col gap-2 border-t border-line-soft py-6 text-sm text-faint sm:flex-row sm:justify-between`}>
          <p>© 2026 {names}</p>
          <p>Last updated {c.updated}</p>
        </div>
      </footer>
    </>
  );
}
