import Link from "next/link";

export default function NotFound() {
  return (
    <div className="mx-auto max-w-xl px-4 py-24 text-center">
      <p className="font-mono text-sm text-muted">404</p>
      <h1 className="mt-2 font-serif text-3xl font-semibold text-primary-deep">This page is not in the record</h1>
      <p className="mt-3 text-muted">The link may be old, or the content may have been withdrawn.</p>
      <div className="mt-6 flex justify-center gap-3">
        <Link href="/" className="rounded-md bg-primary px-4 py-2 font-medium text-white hover:bg-primary-deep">Home</Link>
        <Link href="/exams" className="rounded-md border border-line bg-content px-4 py-2 font-medium text-primary hover:border-primary">Exams</Link>
      </div>
    </div>
  );
}
