"use client";

export default function PageError({ retry }: { retry: () => void }) {
  return <main id="main" className="frame account-page">
    <h1>Page unavailable</h1>
    <p>The page could not be loaded. Please try again.</p>
    <button className="primary-action" onClick={retry}>Try again</button>
  </main>;
}
