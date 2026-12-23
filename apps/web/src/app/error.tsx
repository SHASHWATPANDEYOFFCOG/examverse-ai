"use client";

export default function Error({ reset }: { error: Error & { digest?: string }; reset: () => void }) {
  return (
    <div className="mx-auto max-w-xl px-4 py-24 text-center">
      <h1 className="font-serif text-3xl font-semibold text-primary-deep">Something went wrong</h1>
      <p className="mt-3 text-muted">Your answers in a running mock are saved on the server. Try loading the page again.</p>
      <button onClick={reset} className="mt-6 rounded-md bg-primary px-4 py-2 font-medium text-white hover:bg-primary-deep">
        Try again
      </button>
    </div>
  );
}
