export function Logo({ className = "size-8" }: { className?: string }) {
  return (
    <svg viewBox="0 0 64 64" className={className} aria-hidden>
      <rect width="64" height="64" rx="12" fill="#17365D" />
      <path d="M18 16h28v6H25v7h18v6H25v7h21v6H18z" fill="#F5F3ED" />
      <rect x="40" y="27" width="6" height="10" rx="1" fill="#D99A36" />
    </svg>
  );
}
