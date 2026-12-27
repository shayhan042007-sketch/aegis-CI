import { Link, Navigate } from "react-router-dom";
import { useAuth } from "../auth/AuthContext";
import { Wordmark } from "../components/Wordmark";
import { site } from "../content/site";

/** Render an English string, with Tamil (Noto Sans Tamil) when available. */
function Translated({
  s,
  className,
}: {
  s: { en: string; ta?: string };
  className?: string;
}) {
  return (
    <span className={className ?? (s.ta ? "tamil" : undefined)}>
      {s.ta || s.en}
    </span>
  );
}

/** Hairline border using the design token. */
function Hairline({ children }: { children: React.ReactNode }) {
  return (
    <div className="border-[1px] border-[#DCE6E0] rounded-[var(--radius)] p-6">{children}</div>
  );
}

export function LandingPage() {
  const { user, loading } = useAuth();

  if (!loading && user) {
    if (user.role === "COMPLAINANT") return <Navigate to="/complainant" replace />;
    if (user.role === "IO") return <Navigate to="/police" replace />;
    if (user.role === "ADMIN") return <Navigate to="/admin" replace />;
  }

  return (
    <div className="min-h-screen flex flex-col bg-forest-50 text-ink-900">
      {/* Skip link (accessibility) */}
      <a
        href="#main-content"
        className="sr-only focus:not-sr-only focus:absolute focus:top-4 focus:left-4 focus:z-50 focus:px-4 focus:py-2 focus:bg-[var(--violet)] focus:text-[var(--ground)] focus:rounded"
      >
        Skip to main content
      </a>

      {/* Header */}
      <header className="sticky top-0 z-40 border-b-[1px] border-[#DCE6E0] bg-white/80 backdrop-blur-sm">
        <div className="mx-auto max-w-[var(--max-width)] px-6 py-4 flex flex-col md:flex-row md:items-center md:justify-between gap-4">
          <Link
            to="/"
            className="flex items-center gap-3.5 group"
            aria-label="AEGIS-CI home"
          >
            <div className="shrink-0 overflow-hidden rounded-xl border border-emerald-900/15 bg-white p-1.5 shadow-sm">
              <img
                src="/aegis-logo.jpg"
                alt="AEGIS-CI logo"
                className="block h-16 w-16 object-contain"
              />
            </div>
            <div className="hidden md:block">
              <div className="text-sm font-extrabold tracking-tight text-forest-950 group-hover:text-forest-700 transition-colors">
                AEGIS-CI
              </div>
              <div className="text-[10px] font-medium uppercase tracking-wider text-ink-500">
                Cybercrime Investigation
              </div>
            </div>
          </Link>
        </div>
      </header>

      <main id="main-content" className="flex-1">
        {/* Hero */}
        <section className="relative px-6 py-12 md:px-10 md:py-20">
          <div className="mx-auto max-w-[var(--max-width)]">
            <div className="grid gap-8 md:grid-cols-12">
              {/* Logo + wordmark column */}
              <div className="md:col-span-5 flex flex-col items-start justify-center gap-6">
                <div className="flex flex-col items-start gap-4">
                  <div className="shrink-0 overflow-hidden rounded-2xl border border-emerald-900/15 bg-white p-2 shadow-card">
                    <img
                      src="/aegis-logo.jpg"
                      alt="AEGIS-CI logo"
                      className="block h-64 w-64 sm:h-72 sm:w-72 md:h-80 md:w-80 object-contain"
                    />
                  </div>
                  <div className="flex flex-col">
                    <Wordmark size={52} className="block shrink-0" />
                    <span className="mt-1 text-xs font-semibold uppercase tracking-[0.15em] text-ink-700">
                      Tamil Nadu Police
                    </span>
                  </div>
                </div>

                <div className="flex items-center gap-2 mt-2">
                  <span className="px-2.5 py-1 rounded border-[1px] border-[#DCE6E0] text-[10px] font-medium text-ink-500">
                    Public
                  </span>
                  <span className="px-2.5 py-1 rounded border-[1px] border-[#DCE6E0] text-[10px] font-medium text-forest-700">
                    Local-first
                  </span>
                </div>
              </div>

              {/* Copy column */}
              <div className="md:col-span-7 flex flex-col justify-center">
                <Translated s={site.hero.eyebrow} className="mb-4 inline-flex items-center gap-2 rounded border-[1px] border-[#DCE6E0] bg-white px-3 py-1.5 text-[11px] font-medium text-ink-500" />

                <h1 className="mt-2 mb-6 text-4xl md:text-6xl font-bold tracking-tight leading-tight text-ink-900">
                  <Translated s={site.hero.headline} />
                </h1>

                <p className="mb-8 max-w-lg text-lg leading-relaxed text-ink-500">
                  <Translated s={site.hero.subhead} />
                </p>

                <div className="flex flex-wrap gap-4">
                  <Link
                    to="/complainant/login"
                    className="inline-flex items-center justify-center gap-2 rounded-xl bg-forest-700 px-6 py-3 text-sm font-semibold text-white hover:bg-forest-600 transition-colors"
                  >
                    {site.hero.ctaComplainant}
                  </Link>
                  <Link
                    to="/police/login"
                    className="inline-flex items-center justify-center gap-2 rounded-xl border-[1px] border-[#DCE6E0] bg-transparent px-6 py-3 text-sm font-semibold text-ink-900 hover:bg-forest-50 transition-colors"
                  >
                    {site.hero.ctaPolice}
                  </Link>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* Prototype honesty notice */}
        <section className="px-6 py-10 md:px-10" id="prototype-notice">
          <div className="mx-auto max-w-[var(--max-width)]">
            <Hairline>
              <div className="flex flex-col md:flex-row md:items-center justify-between gap-4">
                <div>
                  <h2 className="text-xs font-bold uppercase tracking-wider text-ink-500">
                    <Translated s={site.prototypeNotice.title} />
                  </h2>
                  <p className="mt-1.5 text-sm leading-relaxed text-ink-900">
                    <Translated s={site.prototypeNotice.body} />
                  </p>
                </div>
                <a
                  href="#prototype-notice"
                  className="text-[10px] font-medium uppercase tracking-wider text-forest-700 hover:text-ink-900 transition-colors"
                >
                  Read notice
                </a>
              </div>
            </Hairline>
          </div>
        </section>

        {/* Product */}
        <section className="px-6 py-16 md:px-10 md:py-24 border-y-[1px] border-[#DCE6E0]">
          <div className="mx-auto max-w-[var(--max-width)]">
            <div className="mb-12 text-center">
              <h2 className="text-3xl md:text-4xl font-bold tracking-tight text-ink-900">
                <Translated s={site.product.heading} />
              </h2>
              <p className="mt-4 max-w-2xl mx-auto text-lg leading-relaxed text-ink-500">
                <Translated s={site.product.body} />
              </p>
            </div>

            <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-4">
              {site.product.items.map((item, i) => (
                <div key={i} className="rounded-[var(--radius)] border-[1px] border-[#DCE6E0] bg-white p-6 hover:border-[#DCE6E0]/50 transition-colors">
                  <h3 className="mb-2 text-lg font-bold text-ink-900">
                    <Translated s={item.title} />
                  </h3>
                  <p className="text-sm leading-relaxed text-ink-500">
                    <Translated s={item.desc} />
                  </p>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* Questions */}
        <section className="px-6 py-16 md:px-10 md:py-24">
          <div className="mx-auto max-w-[var(--max-width)]">
            <div className="flex flex-col md:flex-row md:items-center justify-between gap-6 mb-12">
              <div>
                <h2 className="text-3xl md:text-4xl font-bold tracking-tight text-ink-900">
                  <Translated s={site.questions.heading} />
                </h2>
                <p className="mt-4 text-lg leading-relaxed text-ink-500">
                  <Translated s={site.questions.intro} />
                </p>
              </div>
            </div>

            <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
              {site.questions.items.map((item, i) => (
                <div key={i} className="rounded-[var(--radius)] border-[1px] border-[#DCE6E0] bg-white p-6">
                  <h3 className="mb-2 text-lg font-bold text-ink-900">
                    <Translated s={item.q} />
                  </h3>
                  <p className="text-sm leading-relaxed text-ink-500">
                    <Translated s={item.a} />
                  </p>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* Demo */}
        <section className="px-6 py-16 md:px-10 md:py-24 border-y-[1px] border-[#DCE6E0] bg-forest-50">
          <div className="mx-auto max-w-[var(--max-width)]">
            <div className="grid gap-10 md:grid-cols-2 items-center">
              <div>
                <h2 className="text-3xl md:text-4xl font-bold tracking-tight text-ink-900">
                  <Translated s={site.demo.heading} />
                </h2>
                <p className="mt-4 text-lg leading-relaxed text-ink-500">
                  <Translated s={site.demo.note} />
                </p>
                <button className="mt-6 inline-flex items-center gap-2 rounded-xl border-[1px] border-[#DCE6E0] bg-transparent px-6 py-3 text-sm font-semibold text-ink-900 hover:bg-forest-100 transition-colors">
                  <Translated s={site.demo.label} />
                </button>
              </div>
              <div className="flex items-end justify-center">
                <div className="relative w-full max-w-xs">
                  {/* Demo placeholder panel */}
                  <div className="rounded-[var(--radius)] border-[1px] border-[#DCE6E0] bg-white p-4 shadow-card">
                    <div className="flex items-center gap-2 mb-3">
                      <div className="w-2 h-2 rounded-full bg-forest-500" />
                      <span className="text-[10px] font-mono text-ink-500">sample.case</span>
                    </div>
                    <div className="grid gap-2">
                      {[1, 2, 3].map((row) => (
                        <div key={row} className="flex gap-2">
                          {[1, 2, 3, 4].map((col) => (
                            <div key={col} className="w-4 h-4 rounded border-[1px] border-[#DCE6E0] bg-white" />
                          ))}
                        </div>
                      ))}
                    </div>
                  </div>
                </div>
              </div>
            </div>
          </div>
        </section>

        {/* How it works */}
        <section className="px-6 py-16 md:px-10 md:py-24">
          <div className="mx-auto max-w-[var(--max-width)]">
            <div className="mb-12 text-center">
              <h2 className="text-3xl md:text-4xl font-bold tracking-tight text-ink-900">
                <Translated s={site.howItWorks.heading} />
              </h2>
            </div>

            <div className="grid gap-8 md:grid-cols-3">
              {site.howItWorks.steps.map((step) => (
                <div key={step.n} className="flex flex-col items-center gap-4 text-center">
                  <div className="w-10 h-10 rounded-full border-[1px] border-forest-700 bg-white flex items-center justify-center">
                    <span className="font-mono font-bold text-forest-700">{step.n}</span>
                  </div>
                  <h3 className="text-lg font-bold text-ink-900">
                    <Translated s={step.title} />
                  </h3>
                  <p className="max-w-xs text-sm leading-relaxed text-ink-500">
                    <Translated s={step.desc} />
                  </p>
                </div>
              ))}
            </div>
          </div>
        </section>

        {/* From the build */}
        <section className="px-6 py-16 md:px-10 md:py-24 border-y-[1px] border-[#DCE6E0]">
          <div className="mx-auto max-w-[var(--max-width)]">
            <div className="flex flex-col md:flex-row md:items-center justify-between gap-6 mb-10">
              <div>
                <h2 className="text-3xl md:text-4xl font-bold tracking-tight text-ink-900">
                  <Translated s={site.fromTheBuild.heading} />
                </h2>
                <p className="mt-4 text-lg leading-relaxed text-ink-500">
                  <Translated s={site.fromTheBuild.body} />
                </p>
              </div>
            </div>

            <div className="grid gap-6 md:grid-cols-2 lg:grid-cols-3">
              {site.fromTheBuild.card.map((card, i) => (
                <div key={i} className="rounded-[var(--radius)] border-[1px] border-[#DCE6E0] bg-white p-8">
                  <h3 className="mb-3 text-lg font-bold text-ink-900">
                    <Translated s={card.title} />
                  </h3>
                  <p className="text-sm leading-relaxed text-ink-500">
                    <Translated s={card.desc} />
                  </p>
                </div>
              ))}
            </div>
          </div>
        </section>
      </main>

      {/* Footer */}
      <footer className="border-t-[1px] border-[#DCE6E0] bg-white py-10 md:px-10">
        <div className="mx-auto max-w-[var(--max-width)] px-6">
          <div className="flex flex-col md:flex-row md:items-center justify-between gap-6 mb-8">
            <div className="flex items-center gap-3">
              <div className="shrink-0 overflow-hidden rounded-lg border border-emerald-900/15 bg-white p-1 shadow-sm">
                <img
                  src="/aegis-logo.jpg"
                  alt="AEGIS-CI logo"
                  className="block h-11 w-11 object-contain"
                />
              </div>
              <div className="text-sm font-extrabold tracking-tight text-forest-950">
                AEGIS-CI
              </div>
            </div>
            <p className="text-sm leading-relaxed text-ink-500">
              <Translated s={site.footer.tagline} />
            </p>
          </div>

          <div className="border-t-[1px] border-[#DCE6E0] pt-6 flex flex-col md:flex-row justify-between gap-4 text-xs">
            <p className="text-ink-500">
              <Translated s={site.footer.madeFor} />
            </p>
            <nav className="flex gap-6">
              {site.footer.links.map((link) => (
                <a
                  key={link.label}
                  href={link.href}
                  className="text-ink-900 hover:text-forest-700 transition-colors"
                >
                  {link.label}
                </a>
              ))}
            </nav>
            <p className="text-ink-500">{site.footer.rights}</p>
          </div>
        </div>
      </footer>
    </div>
  );
}
