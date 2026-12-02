import { Link, useLocation } from "react-router-dom";
import { useEffect } from "react";
import { Logo } from "@/components/Logo";

const NotFound = () => {
  const location = useLocation();

  useEffect(() => {
    console.error("404 Error: User attempted to access non-existent route:", location.pathname);
  }, [location.pathname]);

  return (
    <div className="relative min-h-screen overflow-hidden bg-background text-foreground flex flex-col items-center justify-center p-8" style={{ fontFamily: "'Inter', sans-serif" }}>
      <div className="pointer-events-none absolute inset-0 grid-bg" />
      <div className="pointer-events-none absolute top-1/4 left-1/2 -translate-x-1/2 h-72 w-[700px] max-w-full glow-spot opacity-40" />

      <div className="relative mb-12">
        <Logo />
      </div>

      <div className="relative text-center max-w-[480px]">
        <p
          className="gradient-text font-bold mb-4"
          style={{ fontSize: "clamp(7rem, 20vw, 11rem)", lineHeight: 1, letterSpacing: "-0.05em" }}
        >
          404
        </p>
        <h1 className="font-bold tracking-tight mb-3" style={{ fontSize: "clamp(1.5rem, 4vw, 2rem)" }}>
          Page not found
        </h1>
        <p className="text-muted-foreground leading-relaxed mb-10">
          The page you are looking for does not exist or may have been moved.
          Check the URL or navigate back to safety.
        </p>
        <div className="flex flex-wrap justify-center gap-3">
          <Link
            to="/"
            className="btn-glow inline-flex h-10 items-center justify-center rounded-lg px-5 text-sm font-semibold text-white transition-transform hover:-translate-y-0.5"
          >
            Back to home
          </Link>
          <Link
            to="/dashboard"
            className="inline-flex h-10 items-center justify-center rounded-lg border border-border bg-card/60 px-5 text-sm font-semibold transition-colors hover:border-primary/40"
          >
            Go to dashboard
          </Link>
        </div>
      </div>
    </div>
  );
};

export default NotFound;
