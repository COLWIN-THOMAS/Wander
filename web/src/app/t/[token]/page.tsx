import { connection } from 'next/server';
import { Suspense } from 'react';
import SharedTripPage from './SharedTrip';

// The link preview (layout's generateMetadata + opengraph-image) depends on the link's token,
// so this page is rendered per request; the marker tells Next that's intended.
async function PerRequest() {
  await connection();
  return null;
}

export default function Page() {
  return (
    <>
      <SharedTripPage />
      <Suspense><PerRequest /></Suspense>
    </>
  );
}
