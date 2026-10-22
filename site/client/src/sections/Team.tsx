import type { SiteContent } from "../../../shared/content";
import { CONTAINER, Eyebrow } from "../components/ui";

/** Credits: the two people who designed and built the project, each with a round profile picture, on a dark block. */
export function Team({ credits, repo }: { credits: SiteContent["credits"]; repo: string }) {
  return (
    <section id="team" aria-labelledby="team-title" className="py-10 sm:py-14">
      <div className={CONTAINER}>
        <div className="rounded-[28px] bg-inverse px-5 py-14 text-inverse-fg sm:rounded-[32px] sm:px-12 sm:py-20">
          <div className="[&_p]:text-inverse-muted">
            <Eyebrow>Team</Eyebrow>
          </div>
          <h2 id="team-title" className="mt-4 text-4xl leading-[1.1] sm:text-5xl">
            {credits.title}
          </h2>
          <p className="mt-5 max-w-2xl text-lg leading-relaxed text-inverse-muted">{credits.body}</p>

          <ul className="mt-12 grid gap-4 sm:grid-cols-2">
            {credits.people.map((p) => (
              <li key={p.name} className="flex items-center gap-5 rounded-2xl border border-white/10 bg-white/[0.04] p-5 sm:gap-6 sm:p-6">
                {/* The photo is a square crop centred on the face, so a circle frames it without distortion. */}
                <img
                  src={p.photo}
                  alt={`Portrait of ${p.name}`}
                  loading="lazy"
                  width={480}
                  height={480}
                  className="size-20 shrink-0 rounded-full object-cover ring-2 ring-white/15 sm:size-24"
                />
                <span className="font-serif text-2xl leading-tight sm:text-3xl">{p.name}</span>
              </li>
            ))}
          </ul>

          <a
            href={repo}
            className="mt-10 inline-flex h-11 items-center rounded-lg bg-inverse-fg px-5 text-[15px] font-medium text-inverse transition-opacity hover:opacity-85"
          >
            View the code on GitHub
          </a>
        </div>
      </div>
    </section>
  );
}
